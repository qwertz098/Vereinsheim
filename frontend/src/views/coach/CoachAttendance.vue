<script setup lang="ts">
// Attendance on the coach's phone: the sessions of the own groups (today and a few days back editable, the coming
// week to cancel ahead), one tap per person for present / excused / absent. Without network (or while the server is
// busy or asks for the PIN again) an entry waits on the phone (coachQueue.ts) and is sent as soon as it can be; only
// what the server refuses for good is dropped, and the coach is told.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { flushWith, loadQueue, merge, refusedFor, storeQueue, type QueuedSave } from "../../coachQueue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import CoachConsent from "./CoachConsent.vue";
import type { CoachAuth, CoachSession, CoachStart, PersonRow, SessionDetail, Status } from "./types";

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const sessions = ref<CoachSession[]>([]);
const open = ref<(SessionDetail & { editable: boolean }) | null>(null);
const marks = reactive(new Map<number, Status | null>());
const note = ref("");
const waiting = ref(0);
const info = ref("");
const asking = ref<number | null>(null); // whose missing consents are open in the list
const adding = ref<{ group_id: number; start_time: string; end_time: string; place: string } | null>(null);
const { error, busy, run } = useAction();
const STATUSES: Status[] = ["present", "excused", "absent"];

// today and the days back (newest first), then the coming week
const recent = computed(() => sessions.value.filter((s) => s.day <= props.start.today).toReversed());
const coming = computed(() => sessions.value.filter((s) => s.day > props.start.today));
const statusOf = (err: unknown) => (err instanceof ApiError ? err.status : null);
// kept on the phone: anything but a refusal for good (no network, PIN asked again, locked link, busy server)
const keep = (err: unknown) => err instanceof ApiError && !refusedFor(err.status);
const AHEAD_DAYS = 7; // the server's coach.AHEAD_DAYS: cancelling ahead within the coming week
const aheadLimit = computed(() => {
  const d = new Date(`${props.start.today}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + AHEAD_DAYS);
  return d.toISOString().slice(0, 10);
});
const mayCancel = (s: { day: string }) => s.day > props.start.today && s.day <= aheadLimit.value;

const load = () =>
  run(async () => {
    sessions.value = (await api.post<{ items: CoachSession[] }>("/public/coach/sessions", { ...props.auth })).items;
  });

async function flush(): Promise<void> {
  const queue = await loadQueue();
  waiting.value = queue.length;
  if (!queue.length) return;
  const result = await flushWith(queue, async (item) => {
    await api.post("/public/coach/session/save", { ...props.auth, ...item });
  }, statusOf);
  await storeQueue(result.left);
  waiting.value = result.left.length;
  if (result.sent) info.value = t("coachApp.queueSent", [result.sent], result.sent);
  if (result.refused.length) info.value = t("coachApp.queueRefused", [result.refused.length]);
  if (result.stopped && statusOf(result.stopped) !== 0) error.value = result.stopped; // say why it still waits
  if (result.sent) await load();
}

function show(detail: SessionDetail & { editable: boolean }): void {
  if (open.value?.session.key !== detail.session.key) asking.value = null;
  open.value = detail;
  marks.clear();
  for (const p of detail.people) if (p.member_id !== null) marks.set(p.member_id, p.status);
  note.value = detail.session.note;
}

const choose = (s: CoachSession) =>
  run(async () => {
    info.value = "";
    adding.value = null;
    const detail = await api.post<SessionDetail & { editable: boolean }>("/public/coach/session", {
      ...props.auth, group_id: s.group_id, day: s.day, session_id: s.session_id, schedule_id: s.schedule_id,
    });
    show(detail);
  });

function refOf(d: SessionDetail): Omit<QueuedSave, "entries"> {
  const s = d.session;
  return { group_id: s.group_id, day: s.day, session_id: s.session_id, schedule_id: s.session_id ? null : s.schedule_id };
}

const changedEntries = computed(() => {
  const d = open.value;
  if (!d) return [];
  return d.people
    .filter((p): p is PersonRow & { member_id: number } => p.member_id !== null && marks.get(p.member_id) !== p.status)
    .map((p) => ({ member_id: p.member_id, status: marks.get(p.member_id) ?? null }));
});

// ticks and the note are sent with "Save": while something waits for it, the page must not still say "Saved."
const dirty = computed(() => changedEntries.value.length > 0 || (!!open.value && note.value !== open.value.session.note));
watch(dirty, (now) => {
  if (now) info.value = "";
});

function allPresent(): void {
  // whose membership rests is not expected and only marked by hand; who said ahead that they will not come is excused
  for (const p of open.value?.people ?? [])
    if (p.member_id !== null && !p.resting && !marks.get(p.member_id)) marks.set(p.member_id, p.told ? "excused" : "present");
}

/** What waits on the phone is no longer "not saved": the open session shows it as entered. */
function kept(item: QueuedSave): void {
  const d = open.value;
  if (!d || d.session.group_id !== item.group_id || d.session.day !== item.day || (item.session_id ?? null) !== (d.session.session_id ?? null)) return;
  for (const p of d.people) {
    const entry = item.entries.find((e) => e.member_id === p.member_id);
    if (entry) p.status = entry.status;
  }
  if (item.note !== undefined) d.session.note = item.note;
}

async function send(item: QueuedSave): Promise<void> {
  try {
    const detail = await api.post<SessionDetail & { editable: boolean }>("/public/coach/session/save", { ...props.auth, ...item });
    show(detail);
    info.value = t("coachApp.saved");
    await load();
  } catch (err) {
    if (!keep(err)) throw err;
    const queue = merge(await loadQueue(), item);
    await storeQueue(queue);
    waiting.value = queue.length;
    kept(item);
    info.value = t("coachApp.queued");
    if (statusOf(err) !== 0) throw err; // kept, and the coach sees why (PIN, busy server)
  }
}

const save = () =>
  run(async () => {
    const d = open.value;
    if (!d) return;
    await send({ ...refOf(d), entries: changedEntries.value, ...(note.value !== d.session.note ? { note: note.value } : {}) } as QueuedSave);
  });

/** Nothing left to answer: the mark goes, what is ticked but not saved in the list stays. */
function answered(memberId: number): void {
  if (open.value) open.value.consents_missing = open.value.consents_missing?.filter((id) => id !== memberId);
  asking.value = null;
}

const setCancelled = (cancelled: boolean) =>
  run(async () => {
    const d = open.value;
    if (!d) return;
    await send({ ...refOf(d), cancelled, entries: [] });
  });

function newSession(): void {
  open.value = null;
  adding.value = { group_id: props.start.groups[0]?.id ?? 0, start_time: "17:00", end_time: "18:00", place: "" };
}

const addSession = () =>
  run(async () => {
    const a = adding.value;
    if (!a) return;
    const key = typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    await send({ ...a, day: props.start.today, client_key: key.replaceAll(".", ""), entries: [] });
    adding.value = null;
  });

function when(s: { day: string; start_time: string; end_time: string }): string {
  const day = s.day === props.start.today ? t("coachApp.today") : formatDay(s.day, locale.value);
  return `${day}, ${s.start_time}–${s.end_time}`;
}

const online = () => void flush();
onMounted(async () => {
  await flush();
  await load();
  window.addEventListener("online", online);
});
onBeforeUnmount(() => window.removeEventListener("online", online));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="info" class="note ok" role="status">{{ info }}</p>
    <p v-if="waiting" class="note warn">{{ t("coachApp.waiting", [waiting], waiting) }} <button type="button" @click="flush">{{ t("common.retry") }}</button></p>

    <section v-if="open" class="card stack">
      <h2>{{ open.group_name }}</h2>
      <p class="muted">{{ when(open.session) }}<template v-if="open.session.place"> · {{ open.session.place }}</template></p>
      <p v-if="open.session.cancelled" class="note warn">{{ open.session.break_label ? t("coachApp.inBreak", [open.session.break_label]) : open.session.board_cancelled ? t("coachApp.boardCancelled") : t("coachApp.cancelled") }}</p>
      <p v-if="open.session.added_by_coach" class="muted">{{ t("coachApp.addedByCoach") }}</p>
      <p v-if="!open.editable" class="note">{{ open.session.day > start.today ? t("coachApp.ahead") : t("coachApp.tooOld", [start.back_days]) }}</p>
      <template v-if="!open.session.cancelled">
        <div v-if="open.editable" class="actions"><button type="button" @click="allPresent">{{ t("coachApp.allPresent") }}</button></div>
        <ul class="people">
          <li v-for="p in open.people" :key="p.member_id ?? p.name">
            <span class="who">{{ p.name }} <small v-if="p.role !== 'participant'" class="muted">{{ t(`members.roles.${p.role}`) }}</small> <span v-if="p.resting" class="pill">{{ t("coachApp.resting") }}</span> <span v-if="p.told" class="state open">{{ t("coachApp.told") }}</span>
              <button v-if="p.member_id !== null && open.consents_missing?.includes(p.member_id)" type="button" class="missing" :aria-expanded="asking === p.member_id" :aria-label="`${t('coachApp.consent.missing')}: ${p.name}`" @click="asking = asking === p.member_id ? null : p.member_id">{{ t("coachApp.consent.missing") }}</button>
            </span>
            <span v-if="p.member_id !== null" class="marks" role="group" :aria-label="p.name">
              <button
                v-for="st in STATUSES"
                :key="st"
                type="button"
                :class="['mark', st, { on: marks.get(p.member_id) === st }]"
                :aria-pressed="marks.get(p.member_id) === st"
                :disabled="!open.editable"
                :title="t(`coachApp.status.${st}`)"
                @click="marks.set(p.member_id, marks.get(p.member_id) === st ? null : st)"
              >{{ t(`coachApp.short.${st}`) }}</button>
            </span>
            <span v-else class="muted">{{ p.status ? t(`coachApp.status.${p.status}`) : "" }}</span>
            <CoachConsent v-if="p.member_id !== null && asking === p.member_id" class="asked" :auth="auth" :group-id="open.session.group_id" :member-id="p.member_id" @done="answered(p.member_id)" @close="asking = null" />
          </li>
        </ul>
        <label v-if="open.editable" class="field"><span>{{ t("coachApp.note") }}</span><input v-model="note" maxlength="1000" /></label>
      </template>
      <p v-if="dirty && open.editable" class="note warn" role="status">{{ t("common.unsaved") }}</p>
      <div class="actions">
        <button v-if="open.editable && !open.session.cancelled" class="primary" type="button" :disabled="busy" @click="save">{{ t("common.save") }}</button>
        <template v-if="open.editable || mayCancel(open.session)">
          <button v-if="open.session.cancelled && !open.session.board_cancelled" type="button" :disabled="busy" @click="setCancelled(false)">{{ t("coachApp.held") }}</button>
          <DeleteButton v-else-if="!open.session.cancelled" :key="`${open.session.day} ${open.session.start_time} ${open.session.group_id}`" :label="t('coachApp.cancel')" :question="t('coachApp.confirmCancel')" :no="t('common.close')" tone="" :busy="busy" @confirm="setCancelled(true)" />
        </template>
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
    </section>

    <form v-else-if="adding" class="card stack" @submit.prevent="addSession">
      <h2>{{ t("coachApp.addTitle") }}</h2>
      <p class="muted">{{ t("coachApp.addIntro") }}</p>
      <label class="field">
        <span>{{ t("coachApp.group") }}</span>
        <select v-model.number="adding.group_id">
          <option v-for="g in start.groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
      </label>
      <div class="fields">
        <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="adding.start_time" type="time" required /></label>
        <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="adding.end_time" type="time" required /></label>
      </div>
      <label class="field"><span>{{ t("coachApp.place") }}</span><input v-model="adding.place" maxlength="200" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("coachApp.add") }}</button>
        <button type="button" @click="adding = null">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <section v-else class="stack">
      <p v-if="!sessions.length" class="muted">{{ t("coachApp.noSessions") }}</p>
      <template v-for="part in [recent, coming]" :key="part === recent ? 'recent' : 'coming'">
        <h2 v-if="part.length" class="part">{{ part === recent ? t("coachApp.recent") : t("coachApp.coming") }}</h2>
        <button v-for="s in part" :key="s.key" type="button" class="session" :class="{ cancelled: s.cancelled }" @click="choose(s)">
          <strong>{{ s.group_name }}</strong>
          <span>{{ when(s) }}</span>
          <span class="muted">
            <template v-if="s.cancelled">{{ s.break_label || t("coachApp.cancelled") }}</template>
            <template v-else-if="s.added_by_coach && !s.recorded">{{ t("coachApp.addedByCoach") }}</template>
            <template v-else-if="s.recorded">{{ t("coachApp.presentCount", [s.present, s.recorded]) }}</template>
            <template v-else-if="s.editable">{{ t("coachApp.open") }}</template>
            <template v-if="s.told && !s.cancelled"> {{ t("coachApp.toldCount", s.told) }}</template>
          </span>
        </button>
      </template>
      <div v-if="start.own_sessions" class="actions"><button type="button" @click="newSession">{{ t("coachApp.addTitle") }}</button></div>
    </section>
  </div>
</template>

<style scoped>
h2,
p,
.session {
  overflow-wrap: anywhere;
}
.session > * {
  min-width: 0;
}
.part {
  font-size: 1rem;
  margin: 8px 0 0;
}
.session {
  display: grid;
  justify-content: start; /* the general button centres its content */
  justify-items: start;
  gap: 2px;
  width: 100%;
  text-align: left;
  white-space: normal;
  padding: 10px 12px;
}
.session.cancelled strong {
  text-decoration: line-through;
}
.people {
  list-style: none;
  margin: 0;
  padding: 0;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.who {
  overflow-wrap: anywhere;
  min-width: 0;
}
.missing {
  min-height: 32px;
  padding: 2px 10px;
  font-size: 0.8rem;
  background: color-mix(in srgb, var(--warn) 18%, transparent);
}
.asked {
  flex-basis: 100%;
  min-width: 0;
}
.marks {
  display: flex;
  gap: 4px;
}
.mark {
  min-width: 44px;
  padding: 6px 8px;
}
.mark.on.present {
  background: #1b7f3b;
  border-color: #1b7f3b;
  color: #fff;
}
.mark.on.excused {
  background: #a86b00;
  border-color: #a86b00;
  color: #fff;
}
.mark.on.absent {
  background: #b3261e;
  border-color: #b3261e;
  color: #fff;
}
</style>
