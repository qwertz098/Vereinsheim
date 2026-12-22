<script setup lang="ts">
// The check-in list, made for a phone at the door: votes present against the quorum at the top, a search, one line
// per person entitled with one tap for "present"; proxies (to a present member, up to the body's limit), a guardian
// voting for a minor, leaving early, guests.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { fold } from "../../names";
import type { Checkin, CheckinRow, Meeting } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [c: Checkin] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();
const list = ref<Checkin | null>(null);
const q = ref("");
const onlyAbsent = ref(false);
const proxyFor = ref<CheckinRow | null>(null);
const holder = ref<number | null>(null);
const guardianFor = ref<CheckinRow | null>(null);
const guardianName = ref("");
const guest = ref("");

const load = () => run(async () => (list.value = await api.get<Checkin>(`/assembly/meetings/${props.meeting.id}/checkin`)));
onMounted(load);
watch(() => props.meeting.status, load); // opened: those entitled are counted now
const running = computed(() => ["open", "closed"].includes(props.meeting.status) && !props.meeting.locked);
const shown = computed(() => {
  const words = fold(q.value).split(/\s+/).filter(Boolean);
  return (list.value?.people ?? []).filter((p) => (!onlyAbsent.value || p.state === "absent") && words.every((w) => fold(p.name).includes(w)));
});
const holders = computed(() => (list.value?.people ?? []).filter((p) => p.state === "present" && p.member_id !== proxyFor.value?.member_id && p.carries < (list.value?.proxy_limit ?? 0)));

function take(got: Checkin): void {
  list.value = got;
  emit("update", got);
}
async function set(p: { member_id: number }, state: string, extra: Record<string, unknown> = {}): Promise<void> {
  const got = await run(() => api.post<Checkin>(`/assembly/meetings/${props.meeting.id}/checkin`, { member_id: p.member_id, state, ...extra }));
  if (got) {
    take(got);
    proxyFor.value = guardianFor.value = null;
  }
}
function startGuardian(p: CheckinRow): void {
  guardianFor.value = p;
  guardianName.value = p.guardians[0] ?? "";
}
async function addGuest(): Promise<void> {
  const got = await run(() => api.post<Checkin>(`/assembly/meetings/${props.meeting.id}/guests`, { name: guest.value }));
  if (got) {
    take(got);
    guest.value = "";
  }
}
const guestLeft = (id: number, left: boolean, remove = false) =>
  run(async () => take(await api.post<Checkin>(`/assembly/meetings/${props.meeting.id}/guests`, { attendee_id: id, left, remove })));
</script>

<template>
  <section class="stack">
    <ErrorNote :error="error" />
    <p v-if="!running && !meeting.locked" class="note warn">{{ t("assembly.openFirst") }}</p>
    <div v-if="list" class="card counts" aria-live="polite">
      <div><strong class="num big">{{ list.present_votes }}</strong><span class="muted">{{ t("assembly.votesPresent") }}</span></div>
      <div><strong class="num big">{{ list.entitled }}</strong><span class="muted">{{ t("assembly.entitled") }}</span></div>
      <div v-if="list.quorum_needed">
        <strong class="num big" :class="list.quorum_met ? 'ok' : 'warn'">{{ list.quorum_needed }}</strong>
        <span class="muted">{{ list.quorum_met ? t("assembly.quorumMet") : t("assembly.quorumMissing") }}</span>
      </div>
    </div>
    <div class="fields search">
      <label class="field"><span>{{ t("common.search") }}</span><input v-model="q" type="search" autocomplete="off" /></label>
      <label class="check"><input v-model="onlyAbsent" type="checkbox" /> {{ t("assembly.onlyAbsent") }}</label>
    </div>
    <ul v-if="list" class="people">
      <li v-for="p in shown" :key="p.member_id" :class="p.state">
        <div class="who">
          <strong>{{ p.name }}</strong>
          <span class="muted small">
            {{ t(`assembly.checkState.${p.state}`) }}<template v-if="p.holder_name"> · {{ p.holder_name }}</template><template v-if="p.carries"> · {{ t("assembly.carries", [p.carries]) }}</template><template v-if="p.right === 'guardian'"> · {{ t("assembly.minorVotesThrough") }}</template>
          </span>
        </div>
        <div v-if="running" class="acts">
          <button v-if="p.right === 'vote' && p.state !== 'present'" type="button" class="primary" :disabled="busy" @click="set(p, 'present')">{{ t("assembly.here") }}</button>
          <button v-if="p.right === 'guardian' && p.state === 'absent'" type="button" class="primary" :disabled="busy" @click="startGuardian(p)">{{ t("assembly.guardianHere") }}</button>
          <button v-if="p.state === 'present' || p.state === 'guardian'" type="button" :disabled="busy" @click="set(p, 'left')">{{ t("assembly.leaves") }}</button>
          <button v-if="list.proxies && p.right === 'vote' && p.state === 'absent'" type="button" :disabled="busy" @click="proxyFor = p; holder = null">{{ t("assembly.proxy") }}</button>
          <button v-if="p.state !== 'absent'" type="button" class="quiet" :disabled="busy" @click="set(p, 'absent')">{{ t("assembly.undo") }}</button>
        </div>
        <form v-if="proxyFor?.member_id === p.member_id" class="inline-box stack" @submit.prevent="set(p, 'proxy', { holder_member_id: holder })">
          <label class="field">
            <span>{{ t("assembly.proxyTo", [list.proxy_limit]) }}</span>
            <select v-model.number="holder" required>
              <option v-for="h in holders" :key="h.member_id" :value="h.member_id">{{ h.name }}</option>
            </select>
          </label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy || holder === null">{{ t("common.save") }}</button>
            <button type="button" @click="proxyFor = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
        <form v-if="guardianFor?.member_id === p.member_id" class="inline-box stack" @submit.prevent="set(p, 'guardian', { guardian_name: guardianName })">
          <label class="field">
            <span>{{ t("assembly.guardianName") }}</span>
            <input v-model="guardianName" required maxlength="200" list="asm-guardians" />
            <datalist id="asm-guardians"><option v-for="g in p.guardians" :key="g" :value="g" /></datalist>
          </label>
          <div class="actions">
            <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
            <button type="button" @click="guardianFor = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
      </li>
    </ul>
    <p v-if="list && !shown.length" class="muted">{{ t("common.noHits") }}</p>
    <section v-if="list?.others.length" class="card stack">
      <h3>{{ t("assembly.others") }}</h3>
      <p class="muted">{{ t("assembly.othersHint") }}</p>
      <ul class="plain">
        <li v-for="o in list.others" :key="o.attendee_id">
          {{ o.name }} <span v-if="o.left" class="muted">({{ t("assembly.checkState.left") }})</span>
          <template v-if="running && o.member_id !== null">
            <button v-if="!o.left && o.role !== 'proxy'" type="button" class="quiet" :disabled="busy" @click="set({ member_id: o.member_id }, 'left')">{{ t("assembly.leaves") }}</button>
            <button type="button" class="quiet" :disabled="busy" @click="set({ member_id: o.member_id }, 'absent')">{{ t("common.remove") }}</button>
          </template>
        </li>
      </ul>
    </section>
    <section v-if="list" class="card stack">
      <h3>{{ t("assembly.guests") }}</h3>
      <ul class="plain">
        <li v-for="g in list.guests" :key="g.attendee_id">
          {{ g.name }} <span v-if="g.left" class="muted">({{ t("assembly.checkState.left") }})</span>
          <template v-if="running">
            <button type="button" class="quiet" @click="guestLeft(g.attendee_id, !g.left)">{{ g.left ? t("assembly.back") : t("assembly.leaves") }}</button>
            <button type="button" class="quiet" @click="guestLeft(g.attendee_id, false, true)">{{ t("common.remove") }}</button>
          </template>
        </li>
      </ul>
      <form v-if="running" class="actions guest" @submit.prevent="addGuest">
        <label class="field"><span>{{ t("assembly.guestName") }}</span><input v-model="guest" required maxlength="200" /></label>
        <button type="submit" :disabled="busy">{{ t("common.add") }}</button>
      </form>
    </section>
  </section>
</template>

<style scoped>
.counts {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  position: sticky;
  top: 0;
  z-index: 2;
}
.counts div {
  display: flex;
  flex-direction: column;
}
.big {
  font-size: 1.6rem;
}
.ok {
  color: var(--ok);
}
.warn {
  color: var(--warn);
}
.search {
  align-items: end;
}
.people,
.plain {
  list-style: none;
  margin: 0;
  padding: 0;
}
.people {
  margin-top: 8px;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--line);
  padding: 8px 6px;
}
.people li.present,
.people li.guardian {
  background: color-mix(in srgb, var(--ok) 8%, transparent);
}
.people li.proxy {
  background: var(--accent-soft);
}
.who {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1 1 160px;
}
.who strong {
  overflow-wrap: anywhere;
}
.acts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.acts button {
  min-height: 40px;
}
.inline-box {
  flex-basis: 100%;
}
.small {
  font-size: 0.85rem;
}
.quiet {
  background: none;
}
.guest {
  align-items: end;
}
</style>
