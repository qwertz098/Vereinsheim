<script setup lang="ts">
// Meetings of all bodies: coming ones first, then the past; a new meeting; one meeting (?meeting=<id>) in detail.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { can } from "../../session";
import MeetingDetail from "./MeetingDetail.vue";
import MeetingForm, { type MeetingInput } from "./MeetingForm.vue";
import type { Body, Meeting, MeetingRow } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, run } = useAction();
const rows = ref<MeetingRow[]>([]);
const bodies = ref<Body[]>([]);
const adding = ref(false);

const meetingId = computed(() => (typeof route.query.meeting === "string" ? Number(route.query.meeting) : null));
const usable = computed(() => bodies.value.some((b) => b.active));
const today = todayIso();
const coming = computed(() => rows.value.filter((m) => m.day >= today).toReversed());
const past = computed(() => rows.value.filter((m) => m.day < today));

const load = () =>
  run(async () => {
    const [m, b] = await Promise.all([api.get<{ items: MeetingRow[] }>("/assembly/meetings"), api.get<{ items: Body[] }>("/assembly/bodies")]);
    rows.value = m.items;
    bodies.value = b.items;
  });
onMounted(load);
watch(meetingId, (id) => id === null && load());

const open = (id: number | null) => router.push({ query: id === null ? {} : { meeting: String(id) } });

async function create(input: MeetingInput): Promise<void> {
  const made = await run(() => api.post<Meeting>("/assembly/meetings", input));
  if (!made) return;
  adding.value = false;
  await open(made.id);
}
const when = (m: MeetingRow) => `${formatDay(m.day, locale.value)}${m.start_time ? `, ${m.start_time}` : ""}`;
</script>

<template>
  <MeetingDetail v-if="meetingId !== null" :id="meetingId" :bodies="bodies" @back="open(null)" />
  <div v-else class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("assembly.meetingsIntro") }}</p>
    <div v-if="can('assembly') && !adding" class="actions">
      <button type="button" class="primary" :disabled="!usable" @click="adding = true">{{ t("assembly.newMeeting") }}</button>
      <span v-if="!usable" class="muted">{{ t("assembly.needBody") }}</span>
    </div>
    <MeetingForm v-if="adding" :bodies="bodies" @save="create" @cancel="adding = false" />
    <section v-for="[title, list] in [[t('assembly.coming'), coming], [t('assembly.past'), past]] as const" :key="title" class="stack">
      <h2>{{ title }}</h2>
      <p v-if="!list.length" class="muted">{{ t("assembly.noMeetings") }}</p>
      <div v-if="list.length" class="card">
        <ul class="list">
          <li v-for="m in list" :key="m.id">
            <button type="button" class="row" @click="open(m.id)">
              <strong>{{ m.title }}</strong>
              <span class="muted">{{ [when(m), m.body_name, m.place].filter(Boolean).join(" · ") }}</span>
              <span class="tags">
                <span class="state" :class="m.status">{{ t(`assembly.status.${m.status}`) }}</span>
                <span v-if="m.locked" class="state paid">{{ t("assembly.signed") }}</span>
                <span v-if="m.late" class="state returned">{{ t("assembly.late") }}</span>
                <span v-else-if="m.status === 'planned' && m.latest_invite_day" class="muted small">{{ t("assembly.inviteBy", [formatDay(m.latest_invite_day, locale)]) }}</span>
              </span>
            </button>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>

<style scoped>
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  width: 100%;
  white-space: normal;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
  padding: 8px 2px;
}
.row strong {
  overflow-wrap: anywhere;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.small {
  font-size: 0.85rem;
}
</style>
