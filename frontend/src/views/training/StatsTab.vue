<script setup lang="ts">
// Statistics of a period: minutes per category, tag and phase (planned and done), planned against done, the feedback
// of coaches and participants per month, attendance with and without a plan and its correlation with the coach's
// rating per group, and per coach.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { todayIso } from "../../dates";
import { monthTitle } from "../../site/dates";
import { loadGroups, type GroupChoice } from "../attendance/groups";
import { addDays, categoryLabel, phaseLabel } from "./labels";
import type { MinutesRow, Statistics } from "./types";

const { t, n, locale } = useI18n();
const { error, run } = useAction();
const groups = ref<GroupChoice[]>([]);
const query = ref({ first: addDays(todayIso(), -90), last: todayIso(), group_id: null as number | null, coach_member_id: null as number | null });
const stats = ref<Statistics | null>(null);
const coaches = ref<{ member_id: number | null; name: string }[]>([]);
const load = () =>
  run(async () => {
    const q = query.value;
    stats.value = await api.get<Statistics>("/training/statistics", { first: q.first, last: q.last, group_id: q.group_id ?? undefined, coach_member_id: q.coach_member_id ?? undefined });
    if (q.coach_member_id === null) coaches.value = stats.value.coaches.filter((c) => c.member_id !== null);
  });
onMounted(() => run(async () => {
  groups.value = await loadGroups();
  await load();
}));
const avg = (v: number | null) => (v === null ? "–" : n(v, { maximumFractionDigits: 2 }));
const share = (done: number, planned: number) => (planned ? n(done / planned, "percent") : "–");
const tables = (s: Statistics): { key: string; rows: MinutesRow[]; label: (k: string) => string }[] => [
  { key: "category", rows: s.categories, label: (k) => categoryLabel(t, k) },
  { key: "tag", rows: s.tags, label: (k) => k || t("training.other") },
  { key: "phase", rows: s.phases, label: (k) => phaseLabel(t, k) },
];
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <form class="fields" @submit.prevent="load">
      <label class="field"><span>{{ t("training.from") }}</span><input v-model="query.first" type="date" required @change="load" /></label>
      <label class="field"><span>{{ t("training.to") }}</span><input v-model="query.last" type="date" required @change="load" /></label>
      <label class="field">
        <span>{{ t("training.group") }}</span>
        <select v-model="query.group_id" @change="load">
          <option :value="null">{{ t("training.allGroups") }}</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("training.coach") }}</span>
        <select v-model="query.coach_member_id" @change="load">
          <option :value="null">{{ t("training.allCoaches") }}</option>
          <option v-for="c in coaches" :key="c.member_id ?? 0" :value="c.member_id">{{ c.name }}</option>
        </select>
      </label>
    </form>
    <template v-if="stats">
      <section class="card stack">
        <p>{{ t("training.plansHeld", stats.plans) }} {{ t("training.statsRest", [stats.reported, stats.not_held]) }}</p>
        <p>{{ t("training.plannedDone", [stats.planned, stats.planned_reported, stats.done, share(stats.done, stats.planned_reported)]) }}</p>
      </section>
      <section v-for="tb in tables(stats)" :key="tb.key" class="card">
        <h3>{{ t(`training.by.${tb.key}`) }}</h3>
        <div class="scroll"><table class="plain">
          <thead><tr><th>{{ t(`training.by.${tb.key}`) }}</th><th class="num">{{ t("training.planned") }}</th><th class="num">{{ t("training.done") }}</th></tr></thead>
          <tbody>
            <tr v-for="r in tb.rows" :key="r.key"><td>{{ tb.label(r.key) }}</td><td class="num">{{ r.planned }}</td><td class="num">{{ r.done }}</td></tr>
          </tbody>
        </table></div>
        <p v-if="!tb.rows.length" class="muted">{{ t("training.nothingYet") }}</p>
      </section>
      <section class="card">
        <h3>{{ t("training.byMonth") }}</h3>
        <div class="scroll"><table class="plain">
          <thead><tr><th>{{ t("training.month") }}</th><th class="num">{{ t("training.plansHead") }}</th><th class="num">{{ t("training.planned") }}</th><th class="num">{{ t("training.done") }}</th><th class="num">{{ t("training.coachRating") }}</th><th class="num">{{ t("training.participantRating") }}</th></tr></thead>
          <tbody>
            <tr v-for="m in stats.months" :key="m.month">
              <td>{{ monthTitle(Number(m.month.slice(0, 4)), Number(m.month.slice(5)), locale) }}</td><td class="num">{{ m.plans }}</td><td class="num">{{ m.planned }}</td><td class="num">{{ m.done }}</td>
              <td class="num">{{ avg(m.rating) }} <span class="muted">({{ m.ratings }})</span></td>
              <td class="num">{{ avg(m.participants) }} <span class="muted">({{ m.answers }})</span></td>
            </tr>
          </tbody>
        </table></div>
      </section>
      <section class="card">
        <h3>{{ t("training.byGroup") }}</h3>
        <p v-if="!stats.attendance" class="muted">{{ t("training.noAttendance") }}</p>
        <div class="scroll"><table class="plain">
          <thead><tr><th>{{ t("training.group") }}</th><th class="num">{{ t("training.plansHead") }}</th><th class="num">{{ t("training.sessionsWithAttendance") }}</th><th class="num">{{ t("training.presentWith") }}</th><th class="num">{{ t("training.presentWithout") }}</th><th class="num">{{ t("training.correlation") }}</th></tr></thead>
          <tbody>
            <tr v-for="g in stats.groups" :key="g.group_id">
              <td>{{ g.name }}</td><td class="num">{{ g.plans }}</td><td class="num">{{ g.sessions }}</td>
              <td class="num">{{ avg(g.present_with_plan) }}</td><td class="num">{{ avg(g.present_without_plan) }}</td>
              <td class="num">{{ avg(g.correlation) }} <span class="muted">({{ g.pairs }})</span></td>
            </tr>
          </tbody>
        </table></div>
        <p class="muted small">{{ t("training.correlationHint") }}</p>
      </section>
      <section class="card">
        <h3>{{ t("training.byCoach") }}</h3>
        <div class="scroll"><table class="plain">
          <thead><tr><th>{{ t("training.coach") }}</th><th class="num">{{ t("training.plansHead") }}</th><th class="num">{{ t("training.reportedHead") }}</th><th class="num">{{ t("training.planned") }}</th><th class="num">{{ t("training.done") }}</th><th class="num">{{ t("training.coachRating") }}</th></tr></thead>
          <tbody>
            <tr v-for="c in stats.coaches" :key="`${c.member_id}-${c.name}`">
              <td>{{ c.name || t("training.noCoach") }}</td><td class="num">{{ c.plans }}</td><td class="num">{{ c.reported }}</td><td class="num">{{ c.planned }}</td><td class="num">{{ c.done }}</td><td class="num">{{ avg(c.rating) }}</td>
            </tr>
          </tbody>
        </table></div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.scroll {
  overflow-x: auto;
}
.plain td:first-child {
  overflow-wrap: anywhere;
  min-width: 8em;
}
.small {
  font-size: 0.85rem;
}
</style>
