<script setup lang="ts">
// One meeting in four parts: preparation (agenda, motions, invitation), check-in (made for a phone), votes and
// elections, minutes. The secretary sees check-in, votes and minutes.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { modules } from "../../modules";
import { can } from "../../session";
import AgendaPanel from "./AgendaPanel.vue";
import CheckinPanel from "./CheckinPanel.vue";
import InvitePanel from "./InvitePanel.vue";
import MeetingForm, { type MeetingInput } from "./MeetingForm.vue";
import MinutesPanel from "./MinutesPanel.vue";
import VotingPanel from "./VotingPanel.vue";
import type { Body, Checkin, Meeting } from "./types";

const props = defineProps<{ id: number; bodies: Body[] }>();
const emit = defineEmits<{ back: [] }>();
const { t, d, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const meeting = ref<Meeting | null>(null);
const editing = ref(false);
const cancelling = ref(false);
const reason = ref("");
const early = ref(false);

const parts = computed(() => (can("assembly") ? ["prepare", "checkin", "votes", "minutes"] : ["checkin", "votes", "minutes"]) as string[]);
const part = computed(() => {
  const p = route.query.part;
  return typeof p === "string" && parts.value.includes(p) ? p : (meeting.value && ["open", "closed"].includes(meeting.value.status) ? "checkin" : parts.value[0]!);
});
const choose = (p: string) => router.replace({ query: { ...route.query, part: p } });

let version = 0; // counts what is shown: a reading that a change has overtaken is dropped
const load = () =>
  run(async () => {
    const mine = ++version;
    const got = await api.get<Meeting>(`/assembly/meetings/${props.id}`);
    if (mine === version) meeting.value = got;
  });
onMounted(load);
watch(() => props.id, load);
watch(part, load); // what was recorded on another device meanwhile
function set(m: Meeting): void {
  version += 1;
  meeting.value = m;
}
/** A tap on the check-in list changes the counts (and takes signatures back); its answer has them. */
function counted(c: Checkin): void {
  if (!meeting.value) return;
  const { entitled, present_votes, quorum_needed, quorum_met } = c;
  set({ ...meeting.value, entitled_count: entitled, present_votes, quorum_needed, quorum_met, recorded: true, chair_signed: null, taker_signed: null });
}
const act = async (path: string, body: unknown = {}) => {
  const got = await run(() => api.post<Meeting>(`/assembly/meetings/${props.id}/${path}`, body));
  if (got) set(got);
};
/** Opening ends the invitations: before the meeting's day it is asked for once more. */
function open(): void {
  const m = meeting.value;
  if (m && m.status !== "closed" && m.day > todayIso() && !early.value) {
    early.value = true;
    return;
  }
  early.value = false;
  void act("open");
}
async function save(input: MeetingInput): Promise<void> {
  const got = await run(() => api.post<Meeting>("/assembly/meetings", { ...input, id: props.id }));
  if (got) {
    set(got);
    editing.value = false;
  }
}
async function remove(): Promise<void> {
  if ((await run(() => api.del(`/assembly/meetings/${props.id}`))) !== undefined) emit("back");
}
async function cancelMeeting(): Promise<void> {
  await act("cancel", { reason: reason.value });
  if (!error.value) cancelling.value = false;
}
async function tell(): Promise<void> {
  const got = await run(() => api.post<{ meeting: Meeting }>(`/assembly/meetings/${props.id}/tell`, {}));
  if (got) set(got.meeting);
}
const cancelLetters = () => run(() => download(`/assembly/meetings/${props.id}/letters`, { cancelled: true }));
const input = (m: Meeting): MeetingInput => ({
  body_id: m.body_id, title: m.title, kind: m.kind, day: m.day, start_time: m.start_time, end_time: m.end_time, place: m.place,
  online_url: m.online_url, invite_note: m.invite_note,
});
const when = computed(() => {
  const m = meeting.value;
  if (!m) return "";
  return `${formatDay(m.day, locale.value)}${m.start_time ? `, ${m.start_time}${m.end_time ? `–${m.end_time}` : ""}` : ""}`;
});
</script>

<template>
  <div class="stack">
    <div class="actions"><button type="button" @click="emit('back')">← {{ t("assembly.allMeetings") }}</button></div>
    <ErrorNote :error="error" />
    <template v-if="meeting">
      <header class="card stack head">
        <h2>{{ meeting.title }}</h2>
        <p class="muted">{{ [when, meeting.body_name, meeting.place, meeting.online_url].filter(Boolean).join(" · ") }}</p>
        <p class="tags">
          <span class="state" :class="meeting.status">{{ t(`assembly.status.${meeting.status}`) }}</span>
          <span v-if="meeting.kind === 'extraordinary'" class="state">{{ t("assembly.kinds.extraordinary") }}</span>
          <span v-if="meeting.locked" class="state paid">{{ t("assembly.signed") }}</span>
        </p>
        <p v-if="meeting.cancel_reason" class="note warn">{{ t("assembly.cancelledBecause", [meeting.cancel_reason]) }}</p>
        <template v-if="can('assembly') && meeting.to_tell.email + meeting.to_tell.post > 0">
          <p v-if="!meeting.told_at || meeting.to_tell.post" class="muted">{{ t("assembly.tellHint") }}</p>
          <div class="actions">
            <button v-if="meeting.to_tell.email && !meeting.told_at" type="button" :disabled="busy || !modules.messages || !can('messages')" @click="tell">{{ t("assembly.tell", [meeting.to_tell.email]) }}</button>
            <button v-if="meeting.to_tell.post" type="button" :disabled="busy" @click="cancelLetters">{{ t("assembly.cancelLetters", [meeting.to_tell.post]) }}</button>
          </div>
          <p v-if="meeting.told_at" class="note ok" role="status">{{ t("assembly.told", [d(new Date(meeting.told_at), 'datetime')]) }}</p>
        </template>
        <p v-if="meeting.late" class="note warn" role="status">
          {{ meeting.invited_on ? t("assembly.invitedLate", [formatDay(meeting.invited_on, locale), formatDay(meeting.latest_invite_day, locale)]) : t("assembly.lateNow", [formatDay(meeting.latest_invite_day, locale)]) }}
        </p>
        <div v-if="!meeting.locked && meeting.status !== 'cancelled'" class="actions">
          <button v-if="can('assembly') && ['planned', 'invited'].includes(meeting.status)" type="button" @click="editing = !editing">{{ t("common.change") }}</button>
          <button v-if="['planned', 'invited', 'closed'].includes(meeting.status)" type="button" :class="{ primary: meeting.status !== 'closed' && meeting.day <= todayIso() }" :disabled="busy" @click="open">
            {{ meeting.status === "closed" ? t("assembly.reopen") : early ? t("assembly.openAnyway") : t("assembly.openMeeting") }}
          </button>
          <button v-if="meeting.status === 'open' && !meeting.recorded" type="button" :disabled="busy" @click="act('unopen')">{{ t("assembly.unopen") }}</button>
          <button v-if="meeting.status === 'open'" type="button" :disabled="busy" @click="act('close')">{{ t("assembly.closeMeeting") }}</button>
          <span class="spacer" />
          <button v-if="can('assembly') && ['planned', 'invited'].includes(meeting.status)" type="button" class="danger" @click="cancelling = !cancelling">{{ t("assembly.cancelMeeting") }}</button>
          <DeleteButton v-if="can('assembly') && meeting.status === 'planned' && !meeting.invited_on" :label="t('common.delete')" :question="t('assembly.sure.meeting')" :busy="busy" @confirm="remove" />
        </div>
        <p v-if="early" class="note warn" role="status">{{ t("assembly.openEarly", [formatDay(meeting.day, locale)]) }}</p>
        <form v-if="cancelling" class="inline-box stack" @submit.prevent="cancelMeeting">
          <label class="field"><span>{{ t("assembly.cancelReason") }}</span><input v-model="reason" required maxlength="500" /></label>
          <div class="actions"><button type="submit" class="danger">{{ t("assembly.cancelMeeting") }}</button></div>
        </form>
      </header>
      <MeetingForm v-if="editing" :bodies="bodies" :value="input(meeting)" :invited="meeting.status === 'invited'" @save="save" @cancel="editing = false" />
      <nav class="parts" :aria-label="t('assembly.parts')">
        <button v-for="p in parts" :key="p" type="button" :class="{ active: part === p }" :aria-pressed="part === p" @click="choose(p)">{{ t(`assembly.part.${p}`) }}</button>
      </nav>
      <template v-if="part === 'prepare'">
        <AgendaPanel :meeting="meeting" :bodies="bodies" @update="set" />
        <InvitePanel :meeting="meeting" @update="set" />
      </template>
      <CheckinPanel v-else-if="part === 'checkin'" :meeting="meeting" @update="counted" />
      <VotingPanel v-else-if="part === 'votes'" :meeting="meeting" @update="set" />
      <!-- kept while another part is shown: what is typed and not saved yet stays -->
      <KeepAlive><MinutesPanel v-if="part === 'minutes'" :key="meeting.id" :meeting="meeting" @update="set" /></KeepAlive>
    </template>
  </div>
</template>

<style scoped>
.head h2 {
  margin: 0;
  overflow-wrap: anywhere;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
}
.parts {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}
.parts button.active {
  border-color: var(--accent);
  color: var(--fg);
  background: var(--accent-soft);
}
</style>
