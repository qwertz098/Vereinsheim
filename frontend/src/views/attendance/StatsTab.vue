<script setup lang="ts">
// The board's statistics of a year: hours of coaches and helpers per month (the base of later coach payments) and
// attendance per group and member.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { todayIso } from "../../dates";
import GroupCounts from "../coach/GroupCounts.vue";
import { hoursText, type GroupCount, type Hours } from "../coach/types";

interface Stats {
  year: number;
  groups: GroupCount[];
  leaders: { member_id: number; name: string; hours: Hours }[];
}

const { t, locale } = useI18n();
const thisYear = Number(todayIso().slice(0, 4));
const year = ref(thisYear);
const data = ref<Stats | null>(null);
const { error, run } = useAction();
const load = () =>
  run(async () => {
    data.value = await api.get<Stats>("/attendance/statistics", { year: year.value });
  });
const monthName = (i: number) =>
  new Intl.DateTimeFormat(locale.value, { month: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, i, 1)));

watch(year, load);
onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <label class="field year">
      <span>{{ t("coachApp.year") }}</span>
      <select v-model.number="year"><option v-for="y in [thisYear, thisYear - 1, thisYear - 2]" :key="y" :value="y">{{ y }}</option></select>
    </label>
    <section v-if="data" class="card stack">
      <h2>{{ t("attendance.leaderHours") }}</h2>
      <p v-if="!data.leaders.length" class="muted">{{ t("attendance.noHours") }}</p>
      <div v-else class="scroll">
        <table class="plain">
          <thead>
            <tr>
              <th>{{ t("coachApp.name") }}</th>
              <th class="num">{{ t("attendance.total") }}</th>
              <th v-for="i in 12" :key="i" class="num">{{ monthName(i - 1) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="l in data.leaders" :key="l.member_id">
              <td class="name">{{ l.name }}</td>
              <td class="num nowrap"><strong>{{ hoursText(l.hours.minutes) }}</strong> ({{ l.hours.sessions }})</td>
              <td v-for="m in l.hours.months" :key="m.month" class="num">{{ m.minutes ? hoursText(m.minutes) : "" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <GroupCounts v-for="g in data?.groups ?? []" :key="g.group_id" :group="g" />
  </div>
</template>

<style scoped>
.year {
  max-width: 160px;
}
.scroll {
  overflow-x: auto;
}
.name,
.nowrap {
  white-space: nowrap;
}
</style>
