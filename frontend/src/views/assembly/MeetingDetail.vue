<script setup lang="ts">
// One meeting in four parts: preparation (agenda, motions, invitation), check-in (made for a phone), votes and
// elections, minutes. The secretary sees check-in, votes and minutes.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { can } from "../../session";
import AgendaPanel from "./AgendaPanel.vue";
import CheckinPanel from "./CheckinPanel.vue";
import InvitePanel from "./InvitePanel.vue";
import MeetingForm, { type MeetingInput } from "./MeetingForm.vue";
import MinutesPanel from "./MinutesPanel.vue";
import VotingPanel from "./VotingPanel.vue";
import type { Body, Meeting } from "./types";

const props = defineProps<{ id: number; bodies: Body[] }>();
const emit = defineEmits<{ back: [] }>();
const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const meeting = ref<Meeting | null>(null);
const editing = ref(false);
const cancelling = ref(false);
const reason = ref("");

const parts = computed(() => (can("assembly") ? ["prepare", "checkin", "votes", "minutes"] : ["checkin", "votes", "minutes"]) as string[]);
const part = computed(() => {
  const p = route.query.part;
  return typeof p === "string" && parts.value.includes(p) ? p : (meeting.value && ["open", "closed"].includes(meeting.value.status) ? "checkin" : parts.value[0]!);
});
const choose = (p: string) => router.replace({ query: { ...route.query, part: p } });

const load = () => run(async () => (meeting.value = await api.get<Meeting>(`/assembly/meetings/${props.id}`)));
onMounted(load);
watch(() => props.id, load);
const set = (m: Meeting) => (meeting.value = m);
const act = async (path: string, body: unknown = {}) => {
  const got = await run(() => api.post<Meeting>(`/assembly/meetings/${props.id}/${path}`, body));
  if (got) set(got);
};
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
        <p v-if="meeting.late" class="note warn" role="status">
          {{ meeting.invited_on ? t("assembly.invitedLate", [formatDay(meeting.invited_on, locale), formatDay(meeting.latest_invite_day, locale)]) : t("assembly.lateNow", [formatDay(meeting.latest_invite_day, locale)]) }}
        </p>
        <div v-if="!meeting.locked && meeting.status !== 'cancelled'" class="actions">
          <button v-if="can('assembly') && ['planned', 'invited'].includes(meeting.status)" type="button" @click="editing = !editing">{{ t("common.change") }}</button>
          <button v-if="['planned', 'invited', 'closed'].includes(meeting.status)" type="button" :class="{ primary: meeting.status !== 'closed' }" :disabled="busy" @click="act('open')">
            {{ meeting.status === "closed" ? t("assembly.reopen") : t("assembly.openMeeting") }}
          </button>
          <button v-if="meeting.status === 'open'" type="button" :disabled="busy" @click="act('close')">{{ t("assembly.closeMeeting") }}</button>
          <button v-if="can('assembly') && ['planned', 'invited'].includes(meeting.status)" type="button" class="danger" @click="cancelling = !cancelling">{{ t("assembly.cancelMeeting") }}</button>
          <button v-if="can('assembly') && meeting.status === 'planned' && !meeting.invited_on" type="button" class="danger" :disabled="busy" @click="remove">{{ t("common.delete") }}</button>
        </div>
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
      <CheckinPanel v-else-if="part === 'checkin'" :meeting="meeting" @update="load" />
      <VotingPanel v-else-if="part === 'votes'" :meeting="meeting" @update="set" />
      <MinutesPanel v-else :meeting="meeting" @update="set" />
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
