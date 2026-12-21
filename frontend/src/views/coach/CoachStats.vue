<script setup lang="ts">
// The coach's statistics for a year: own sessions and hours per month, attendance per member of the own groups.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import GroupCounts from "./GroupCounts.vue";
import { hoursText, type CoachAuth, type CoachStart, type GroupCount, type Hours } from "./types";

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const thisYear = Number(props.start.today.slice(0, 4));
const year = ref(thisYear);
const data = ref<{ hours: Hours; groups: GroupCount[] } | null>(null);
const { error, run } = useAction();

const load = () =>
  run(async () => {
    data.value = await api.post("/public/coach/statistics", { ...props.auth, year: year.value });
  });

const monthName = (m: string) =>
  new Intl.DateTimeFormat(locale.value, { month: "short", timeZone: "UTC" }).format(new Date(`${m}-01T00:00:00Z`));

watch(year, load);
onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <label class="field year">
      <span>{{ t("coachApp.year") }}</span>
      <select v-model.number="year">
        <option v-for="y in [thisYear, thisYear - 1, thisYear - 2]" :key="y" :value="y">{{ y }}</option>
      </select>
    </label>
    <section v-if="data" class="card stack">
      <h2>{{ t("coachApp.myHours") }}</h2>
      <p>{{ t("coachApp.hoursTotal", [data.hours.sessions, hoursText(data.hours.minutes)]) }}</p>
      <div class="scroll">
        <table class="plain">
          <thead>
            <tr><th>{{ t("coachApp.month") }}</th><th class="num">{{ t("coachApp.sessions") }}</th><th class="num">{{ t("coachApp.hours") }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="m in data.hours.months.filter((x) => x.sessions)" :key="m.month">
              <td>{{ monthName(m.month) }}</td><td class="num">{{ m.sessions }}</td><td class="num">{{ hoursText(m.minutes) }}</td>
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
</style>
