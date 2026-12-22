<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ColumnChart from "../../components/ColumnChart.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import HBarTable from "../../components/HBarTable.vue";
import { useAction, useLatest } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { can } from "../../session";
import { parseBands, type Stats, type StatsSettings } from "./types";

const { t, n, locale } = useI18n();
const { error, busy, run } = useAction();
const stats = ref<Stats | null>(null);
const query = reactive({ as_of: todayIso(), years: 10 });
const settings = ref<StatsSettings | null>(null);
const bandsText = ref("");
const bandsWrong = ref(false);
const saved = ref(false);

// one request per pause while the day is typed; a late older answer is dropped
const latest = useLatest(
  () => api.get<Stats>("/statistics", { ...query }),
  (v) => (stats.value = v),
);
const load = () => latest.now();
watch(query, () => query.as_of && latest.soon());
onMounted(async () => {
  await load();
  if (can("exports")) {
    settings.value = await api.get<StatsSettings>("/statistics/settings");
    bandsText.value = settings.value.age_bands.join(", ");
  }
});

const yearLabels = computed(() => stats.value?.years.map((y) => String(y.year)) ?? []);
const yearSeries = computed(() => [
  { name: t("reports.joined"), color: "var(--series-1)", values: stats.value?.years.map((y) => y.joined) ?? [] },
  { name: t("reports.left"), color: "var(--series-2)", values: stats.value?.years.map((y) => y.left) ?? [] },
]);
const ageSeries = computed(() => [
  {
    name: t("reports.count"),
    color: "var(--accent)",
    values: stats.value?.age_distribution.filter((c) => c.key !== "unknown").map((c) => c.count) ?? [],
  },
]);
const ageLabels = computed(() => stats.value?.age_distribution.filter((c) => c.key !== "unknown").map((c) => c.label) ?? []);
const withoutBirthday = computed(() => stats.value?.age_distribution.find((c) => c.key === "unknown")?.count ?? 0);
const yearsNewestFirst = computed(() => (stats.value?.years ?? []).toReversed());

const fetchFile = (format: "xlsx" | "csv") => run(() => download("/statistics/file", { ...query, format }));

async function saveBands(): Promise<void> {
  const bands = parseBands(bandsText.value);
  bandsWrong.value = !bands || bands[0] !== 0;
  saved.value = false;
  if (bandsWrong.value || !bands) return;
  const r = await run(() => api.patch<StatsSettings>("/statistics/settings", { age_bands: bands }));
  if (!r) return;
  settings.value = r;
  saved.value = true;
  await load();
}
</script>

<template>
  <div class="controls card">
    <label class="field">
      <span>{{ t("reports.asOf") }}</span>
      <input v-model="query.as_of" type="date" required />
    </label>
    <label class="field">
      <span>{{ t("reports.years") }}</span>
      <select v-model.number="query.years">
        <option v-for="y in [5, 10, 20, 30, 50]" :key="y" :value="y">{{ t("reports.lastYears", [y]) }}</option>
      </select>
    </label>
    <span class="spacer" />
    <span class="files">
      <button type="button" :disabled="busy" @click="fetchFile('xlsx')">{{ t("reports.downloadXlsx") }}</button>
      <button type="button" :disabled="busy" @click="fetchFile('csv')">{{ t("reports.downloadCsv") }}</button>
    </span>
  </div>
  <ErrorNote :error="error || latest.error.value" />
  <template v-if="stats">
    <div class="tiles">
      <div class="tile card">
        <span class="muted">{{ t("reports.membersOn", [formatDay(stats.as_of, locale)]) }}</span>
        <strong>{{ stats.total }}</strong>
        <span v-if="stats.paused" class="muted">{{ t("reports.pausedOf", [stats.paused]) }}</span>
      </div>
      <div class="tile card">
        <span class="muted">{{ t("reports.averageAge") }}</span>
        <strong>{{ stats.average_age === null ? "–" : n(stats.average_age) }}</strong>
      </div>
      <div class="tile card">
        <span class="muted">{{ t("reports.averageYears") }}</span>
        <strong>{{ stats.average_years === null ? "–" : n(stats.average_years) }}</strong>
      </div>
      <div class="tile card">
        <span class="muted">{{ t("reports.averageYearsCurrent") }}</span>
        <strong>{{ stats.average_years_current === null ? "–" : n(stats.average_years_current) }}</strong>
      </div>
    </div>

    <section class="card">
      <h2>{{ t("reports.joinsLeaves") }}</h2>
      <ColumnChart v-if="stats.years.length" :labels="yearLabels" :series="yearSeries" :label="t('reports.joinsLeaves')" />
      <p v-else class="muted">{{ t("reports.noData") }}</p>
      <div v-if="stats.years.length" class="scroll">
        <table class="plain years">
          <caption class="sr">{{ t("reports.joinsLeaves") }}</caption>
          <thead>
            <tr>
              <th scope="col">{{ t("reports.year") }}</th>
              <th scope="col" class="num">{{ t("reports.joined") }}</th>
              <th scope="col" class="num">{{ t("reports.left") }}</th>
              <th scope="col" class="num">{{ t("reports.onJanuary1") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="y in yearsNewestFirst" :key="y.year">
              <th scope="row">{{ y.year }}</th>
              <td class="num">{{ y.joined }}</td>
              <td class="num">{{ y.left }}</td>
              <td class="num">{{ y.on_january_1 }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="grid">
      <section class="card"><HBarTable :items="stats.by_department" :caption="t('reports.byDepartment')" :total="stats.total" /></section>
      <section v-if="stats.by_group.length" class="card"><HBarTable :items="stats.by_group" :caption="t('reports.byGroup')" /></section>
      <section class="card"><HBarTable :items="stats.by_gender" :caption="t('reports.byGender')" :total="stats.total" /></section>
      <section v-if="stats.by_category.length" class="card">
        <HBarTable :items="stats.by_category" :caption="t('reports.byCategory')" :total="stats.total" />
      </section>
      <section class="card"><HBarTable :items="stats.by_age_band" :caption="t('reports.byAgeBand')" :total="stats.total" /></section>
      <section class="card"><HBarTable :items="stats.by_duration" :caption="t('reports.byDuration')" :total="stats.total" /></section>
      <section class="card">
        <HBarTable :items="stats.by_duration_current" :caption="t('reports.byDurationCurrent')" :total="stats.total" />
      </section>
    </div>

    <section class="card">
      <h2>{{ t("reports.ageDistribution") }}</h2>
      <ColumnChart :labels="ageLabels" :series="ageSeries" :label="t('reports.ageDistribution')" />
      <p v-if="withoutBirthday" class="muted small">{{ t("reports.withoutBirthday", [withoutBirthday]) }}</p>
      <details>
        <summary>{{ t("reports.asTable") }}</summary>
        <HBarTable :items="stats.age_distribution" :caption="t('reports.ageDistribution')" :total="stats.total" />
      </details>
    </section>

    <details v-if="settings" class="card settings">
      <summary>{{ t("reports.bandsTitle") }}</summary>
      <form @submit.prevent="saveBands">
        <label class="field">
          <span>{{ t("reports.bands") }}</span>
          <input v-model="bandsText" :aria-invalid="bandsWrong" inputmode="numeric" />
        </label>
        <p class="muted small">{{ t("reports.bandsHint") }}</p>
        <p v-if="bandsWrong" class="note warn">{{ t("reports.bandsWrong") }}</p>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
          <span v-if="saved" class="muted">{{ t("reports.saved") }}</span>
        </div>
      </form>
    </details>
  </template>
</template>

<style scoped>
.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  padding: 12px;
  margin-bottom: 12px;
}
.controls .field {
  flex: 0 1 180px;
}
.spacer {
  flex: 1;
}
.files {
  display: flex;
  gap: 8px;
}
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}
.tile {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 16px;
}
.tile strong {
  font-size: 1.8rem;
  font-variant-numeric: tabular-nums;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 12px;
  margin: 12px 0;
}
section.card,
details.card {
  padding: 12px 16px;
  margin-bottom: 12px;
}
.grid section.card {
  margin: 0;
}
h2 {
  font-size: 1rem;
  margin: 0 0 8px;
}
.scroll {
  overflow-x: auto;
  margin-top: 8px;
}
.years th[scope="row"] {
  font-weight: 400;
}
.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.small {
  font-size: 0.85rem;
}
.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
summary {
  cursor: pointer;
  margin: 6px 0;
}
.settings form {
  max-width: 420px;
}
</style>
