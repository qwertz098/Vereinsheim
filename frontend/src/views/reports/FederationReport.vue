<script setup lang="ts">
import { onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, useLatest } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { can } from "../../session";
import { parseBands, type Report, type StatsSettings } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const report = ref<Report | null>(null);
// the federations count members on 1 January
const query = reactive({ as_of: `${todayIso().slice(0, 4)}-01-01` });
const settings = ref<StatsSettings | null>(null);
const form = reactive({ bands: "", basis: "year" as "year" | "day", paused: true });
const bandsWrong = ref(false);
const saved = ref(false);

const latest = useLatest(
  () => api.get<Report>("/statistics/report", { ...query }),
  (v) => (report.value = v),
);
const load = () => latest.now();
watch(query, () => query.as_of && latest.soon());
onMounted(async () => {
  await load();
  if (can("exports")) {
    settings.value = await api.get<StatsSettings>("/statistics/settings");
    form.bands = settings.value.report_bands.join(", ");
    form.basis = settings.value.report_age_basis;
    form.paused = settings.value.report_paused;
  }
});

const fetchFile = (format: "xlsx" | "csv") => run(() => download("/statistics/report/file", { ...query, format }));

async function save(): Promise<void> {
  const bands = parseBands(form.bands);
  bandsWrong.value = !bands || bands[0] !== 0;
  saved.value = false;
  if (bandsWrong.value || !bands) return;
  const r = await run(() =>
    api.patch<StatsSettings>("/statistics/settings", { report_bands: bands, report_age_basis: form.basis, report_paused: form.paused }),
  );
  if (!r) return;
  settings.value = r;
  saved.value = true;
  await load();
}
</script>

<template>
  <p class="muted intro">{{ t("reports.report.intro") }}</p>
  <div class="controls card">
    <label class="field">
      <span>{{ t("reports.asOf") }}</span>
      <input v-model="query.as_of" type="date" required />
    </label>
    <span class="spacer" />
    <span class="files">
      <button type="button" :disabled="busy" @click="fetchFile('xlsx')">{{ t("reports.downloadXlsx") }}</button>
      <button type="button" :disabled="busy" @click="fetchFile('csv')">{{ t("reports.downloadCsv") }}</button>
    </span>
  </div>
  <ErrorNote :error="error || latest.error.value" />
  <template v-if="report">
    <p class="muted small">
      {{ t("reports.report.basis", [formatDay(report.as_of, locale), t(`reports.report.basis_${report.age_basis}`)]) }}
    </p>
    <section v-for="sec in report.sections" :key="sec.key" class="card">
      <div class="scroll">
        <table class="plain">
          <caption>{{ sec.label }}</caption>
          <thead>
            <tr>
              <th scope="col">{{ t("reports.report.age") }}</th>
              <th scope="col" class="num"><span class="long">{{ t("reports.gender.f") }}</span><abbr class="short" :title="t('reports.gender.f')">{{ t("reports.genderShort.f") }}</abbr></th>
              <th scope="col" class="num"><span class="long">{{ t("reports.gender.m") }}</span><abbr class="short" :title="t('reports.gender.m')">{{ t("reports.genderShort.m") }}</abbr></th>
              <th scope="col" class="num"><span class="long">{{ t("reports.gender.d") }}</span><abbr class="short" :title="t('reports.gender.d')">{{ t("reports.genderShort.d") }}</abbr></th>
              <th scope="col" class="num"><span class="long">{{ t("reports.gender.unknown") }}</span><abbr class="short" :title="t('reports.gender.unknown')">{{ t("reports.genderShort.unknown") }}</abbr></th>
              <th scope="col" class="num">{{ t("reports.total") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in sec.rows" :key="row.band">
              <th scope="row">{{ row.band }}</th>
              <td class="num">{{ row.f }}</td>
              <td class="num">{{ row.m }}</td>
              <td class="num">{{ row.d }}</td>
              <td class="num">{{ row.unknown }}</td>
              <td class="num">{{ row.total }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">{{ t("reports.total") }}</th>
              <td class="num">{{ sec.total.f }}</td>
              <td class="num">{{ sec.total.m }}</td>
              <td class="num">{{ sec.total.d }}</td>
              <td class="num">{{ sec.total.unknown }}</td>
              <td class="num">{{ sec.total.total }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>

    <details v-if="settings" class="card settings">
      <summary>{{ t("reports.report.settings") }}</summary>
      <form @submit.prevent="save">
        <label class="field">
          <span>{{ t("reports.bands") }}</span>
          <input v-model="form.bands" :aria-invalid="bandsWrong" inputmode="numeric" />
        </label>
        <p class="muted small">{{ t("reports.bandsHint") }}</p>
        <p v-if="bandsWrong" class="note warn">{{ t("reports.bandsWrong") }}</p>
        <fieldset>
          <legend>{{ t("reports.report.basisTitle") }}</legend>
          <label class="check"><input v-model="form.basis" type="radio" value="year" /> {{ t("reports.report.basis_year") }}</label>
          <label class="check"><input v-model="form.basis" type="radio" value="day" /> {{ t("reports.report.basis_day") }}</label>
        </fieldset>
        <label class="check"><input v-model="form.paused" type="checkbox" /> {{ t("reports.report.paused") }}</label>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
          <span v-if="saved" class="muted">{{ t("reports.saved") }}</span>
        </div>
      </form>
    </details>
  </template>
</template>

<style scoped>
.intro {
  margin-top: 0;
}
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
section.card,
details.card {
  padding: 12px 16px;
  margin-bottom: 12px;
}
.scroll {
  overflow-x: auto;
}
caption {
  text-align: left;
  font-weight: 600;
  padding-bottom: 6px;
}
tbody th,
tfoot th {
  font-weight: 400;
}
tfoot th,
tfoot td {
  font-weight: 600;
  border-bottom: 0;
}
.small {
  font-size: 0.85rem;
}
.short {
  display: none;
  text-decoration: none;
}
@media (max-width: 520px) {
  .long {
    display: none;
  }
  .short {
    display: inline;
  }
}
summary {
  cursor: pointer;
  margin: 6px 0;
}
.settings form {
  max-width: 460px;
}
fieldset {
  border: 0;
  padding: 0;
  margin: 8px 0;
}
label.check {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 4px 0;
}
</style>
