<script setup lang="ts">
// Member list export: filters like the member list (and more), a choice of columns with saved presets, CSV or Excel.
// The server builds the file in the background; the page follows the job, then "Save file" fetches it (once: the
// server deletes it) and keeps it in the tab for another save. Exports not fetched yet are listed after a reload.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api, fetchFile, type FetchedFile, saveFile } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import SearchSelect from "../../components/SearchSelect.vue";
import { useAction, useLatest } from "../../composables";
import { can } from "../../session";
import { departmentOptions, groupOptions } from "../../structure";
import type { Structure } from "../../types";
import type { Job } from "../messages/types";
import type { ExportOptions, Preset } from "./types";

const { t, d } = useI18n();
const route = useRoute();
const { error, busy, run } = useAction();
const options = ref<ExportOptions | null>(null);
const structure = ref<Structure | null>(null);
const departments = departmentOptions(structure);
const groups = groupOptions(structure);
const num = (v: unknown) => (v ? Number(v) : null);

// filters; the member list's "Export" button hands over its own (search, status, department, group)
const filter = reactive({
  q: String(route.query.q ?? ""),
  status: String(route.query.status ?? "current"),
  import_batch: String(route.query.import_batch ?? ""),
  sort: String(route.query.sort ?? "name"),
  department_id: num(route.query.department_id),
  group_id: num(route.query.group_id),
  category_id: null as number | null,
  gender: "",
  age_from: "" as number | "",
  age_to: "" as number | "",
  on: "",
  joined_from: "",
  joined_to: "",
  left_from: "",
  left_to: "",
  consent_topic: "",
  consent: "agreed",
});
const form = reactive({
  format: "xlsx" as "xlsx" | "csv",
  encoding: "utf-8",
  delimiter: ";",
  full_iban: false,
});
const columns = ref<string[]>([]);
const preset = ref("");
const presetName = ref("");
const total = ref<number | null>(null);
const job = ref<Job | null>(null);
const exportId = ref<number | null>(null);
const file = ref<FetchedFile | null>(null);
interface Mine {
  id: number;
  job: Job;
  format: string;
  ready: boolean;
  created_at: string;
}
const waiting = ref<Mine[]>([]);
let timer: ReturnType<typeof setTimeout> | undefined;
onBeforeUnmount(() => clearTimeout(timer));

const filterQuery = () => Object.fromEntries(Object.entries(filter).filter(([, v]) => v !== null && v !== ""));
const counting = useLatest(
  () => api.get<{ total: number }>("/exports/count", filterQuery()),
  (r) => (total.value = r.total),
);
watch(filter, () => counting.soon(), { deep: true });

onMounted(() =>
  run(async () => {
    [options.value, structure.value] = await Promise.all([
      api.get<ExportOptions>("/exports/options"),
      api.get<Structure>("/departments"),
    ]);
    const first = options.value.presets[0];
    if (first) usePreset(first);
    await counting.now();
    waiting.value = (await api.get<{ items: Mine[] }>("/exports/mine")).items;
  }),
);

const allowed = computed(() => options.value?.columns.filter((c) => c.allowed) ?? []);
const ibanChosen = computed(() => columns.value.includes("iban"));
const ordered = computed(() => allowed.value.map((c) => c.key).filter((k) => columns.value.includes(k)));
const presetKey = (p: Preset) => p.key || `name:${p.name}`;

function usePreset(p: Preset): void {
  preset.value = presetKey(p);
  const ok = new Set(allowed.value.map((c) => c.key));
  columns.value = p.columns.filter((c) => ok.has(c));
}
watch(preset, (key) => {
  const p = options.value?.presets.find((x) => presetKey(x) === key);
  if (p) usePreset(p);
});

async function storePresets(items: Preset[]): Promise<void> {
  const r = await run(() =>
    api.put<{ items: Preset[] }>("/exports/presets", { items: items.map((p) => ({ key: p.key, name: p.name, columns: p.columns })) }),
  );
  if (r && options.value) options.value.presets = r.items;
}
async function savePreset(): Promise<void> {
  const name = presetName.value.trim();
  if (!name || !options.value || !ordered.value.length) return;
  // a name that is taken is refused by the server (no silent overwrite, not even of a built-in preset)
  await storePresets([...options.value.presets, { key: "", name, label: name, columns: ordered.value }]);
  if (error.value) return;
  presetName.value = "";
  preset.value = `name:${name}`;
}
const chosenPreset = computed(() => options.value?.presets.find((x) => presetKey(x) === preset.value));
async function deletePreset(): Promise<void> {
  const p = chosenPreset.value;
  if (!options.value || !p) return;
  await storePresets(options.value.presets.filter((x) => x !== p));
  preset.value = "";
}

function follow(id: number): void {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      job.value = await api.get<Job>(`/jobs/${id}`);
    } catch (err) {
      error.value = err;
      return;
    }
    if (job.value.status === "queued" || job.value.status === "running") follow(id);
  }, 600);
}

const start = () =>
  run(async () => {
    const body = {
      ...filterQuery(),
      ...form,
      full_iban: form.full_iban && ibanChosen.value,
      columns: ordered.value,
    };
    file.value = null;
    const started = await api.post<Job & { target_id: number }>("/exports", body);
    job.value = started;
    exportId.value = started.target_id;
    follow(started.id);
  });

/** Fetch the prepared file (the server deletes it then) and save it; it stays in this tab for another save. */
const saveExport = (id: number) =>
  run(async () => {
    const fetched = await fetchFile(`/exports/${id}/file`);
    saveFile(fetched);
    if (id === exportId.value) file.value = fetched;
    waiting.value = waiting.value.filter((w) => w.id !== id);
  });
const working = computed(() => job.value?.status === "queued" || job.value?.status === "running");
const percent = computed(() => (job.value && job.value.total ? Math.round((job.value.done / job.value.total) * 100) : 0));
</script>

<template>
  <ErrorNote :error="error || counting.error.value" />
  <section v-if="waiting.some((w) => w.ready)" class="card waiting">
    <h2>{{ t("reports.export.waiting") }}</h2>
    <ul>
      <li v-for="w in waiting.filter((x) => x.ready)" :key="w.id">
        {{ t("reports.export.waitingItem", [d(new Date(w.created_at), "datetime"), w.format.toUpperCase(), w.job.total]) }}
        <button type="button" :disabled="busy" @click="saveExport(w.id)">{{ t("reports.export.save") }}</button>
      </li>
    </ul>
  </section>
  <form v-if="options" class="export" @submit.prevent="start">
    <section class="card">
      <h2>{{ t("reports.export.filters") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("common.search") }}</span>
          <input v-model="filter.q" type="search" :placeholder="t('members.searchPlaceholder')" />
        </label>
        <label class="field">
          <span>{{ t("members.status") }}</span>
          <select v-model="filter.status">
            <option value="current">{{ t("members.statusCurrent") }}</option>
            <option value="active">{{ t("members.statusActive") }}</option>
            <option value="leaving">{{ t("members.statusLeaving") }}</option>
            <option value="paused">{{ t("members.statusPaused") }}</option>
            <option value="upcoming">{{ t("members.statusUpcoming") }}</option>
            <option value="left">{{ t("members.statusLeft") }}</option>
            <option value="withdrawn">{{ t("members.statusWithdrawn") }}</option>
            <option value="all">{{ t("members.statusAll") }}</option>
            <option v-if="can('members')" value="archived">{{ t("archive.statusArchived") }}</option>
          </select>
        </label>
        <div v-if="departments.length" class="field">
          <span>{{ t("structure.department") }}</span>
          <SearchSelect
            v-model="filter.department_id"
            :options="departments"
            :label="t('structure.department')"
            :placeholder="t('members.allDepartments')"
            :clear-text="t('members.allDepartments')"
          />
        </div>
        <div v-if="groups.length" class="field">
          <span>{{ t("structure.group") }}</span>
          <SearchSelect
            v-model="filter.group_id"
            :options="groups"
            :label="t('structure.group')"
            :placeholder="t('members.allGroups')"
            :clear-text="t('members.allGroups')"
          />
        </div>
        <label v-if="options.categories.length" class="field">
          <span>{{ t("reports.export.category") }}</span>
          <select v-model="filter.category_id">
            <option :value="null">{{ t("reports.export.any") }}</option>
            <option v-for="c in options.categories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("reports.export.gender") }}</span>
          <select v-model="filter.gender">
            <option value="">{{ t("reports.export.any") }}</option>
            <option value="f">{{ t("reports.gender.f") }}</option>
            <option value="m">{{ t("reports.gender.m") }}</option>
            <option value="d">{{ t("reports.gender.d") }}</option>
            <option value="unknown">{{ t("reports.gender.unknown") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("reports.export.ageFrom") }}</span>
          <input v-model.number="filter.age_from" type="number" min="0" max="120" inputmode="numeric" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.ageTo") }}</span>
          <input v-model.number="filter.age_to" type="number" min="0" max="120" inputmode="numeric" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.ageOn") }}</span>
          <input v-model="filter.on" type="date" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.joinedFrom") }}</span>
          <input v-model="filter.joined_from" type="date" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.joinedTo") }}</span>
          <input v-model="filter.joined_to" type="date" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.leftFrom") }}</span>
          <input v-model="filter.left_from" type="date" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.leftTo") }}</span>
          <input v-model="filter.left_to" type="date" />
        </label>
        <label class="field">
          <span>{{ t("reports.export.sort") }}</span>
          <select v-model="filter.sort">
            <option value="name">{{ t("reports.export.sortName") }}</option>
            <option value="member_no">{{ t("reports.export.sortNo") }}</option>
            <option value="joined_on">{{ t("reports.export.sortJoined") }}</option>
            <option value="birth_date">{{ t("reports.export.sortBirth") }}</option>
          </select>
        </label>
        <label v-if="options.consent_topics.length" class="field">
          <span>{{ t("reports.export.consent") }}</span>
          <select v-model="filter.consent_topic">
            <option value="">{{ t("reports.export.any") }}</option>
            <option v-for="c in options.consent_topics" :key="c.topic" :value="c.topic">{{ c.title }}</option>
          </select>
        </label>
        <label v-if="filter.consent_topic" class="field">
          <span>{{ t("reports.export.consentState") }}</span>
          <select v-model="filter.consent">
            <option value="agreed">{{ t("reports.export.agreed") }}</option>
            <option value="not_agreed">{{ t("reports.export.notAgreed") }}</option>
          </select>
        </label>
      </div>
      <p class="muted small">{{ t("reports.export.ageOnHint") }}</p>
      <p v-if="filter.import_batch" class="note">
        {{ t("members.importBatch", [filter.import_batch]) }}
        <button type="button" @click="filter.import_batch = ''">{{ t("members.importBatchClear") }}</button>
      </p>
      <p class="count" role="status">{{ total === null ? "" : t("reports.export.count", [total]) }}</p>
    </section>

    <section class="card">
      <h2>{{ t("reports.export.columns") }}</h2>
      <div class="presets">
        <label class="field wide">
          <span>{{ t("reports.export.preset") }}</span>
          <select v-model="preset">
            <option value="">{{ t("reports.export.ownChoice") }}</option>
            <option v-for="p in options.presets" :key="presetKey(p)" :value="presetKey(p)">{{ p.label }}</option>
          </select>
        </label>
        <DeleteButton :key="preset" v-if="chosenPreset" :label="t('reports.export.presetDelete')" :question="t('reports.export.presetDeleteConfirm', [chosenPreset.label])" tone="link" :busy="busy" @confirm="deletePreset" />
      </div>
      <fieldset class="cols">
        <legend class="sr">{{ t("reports.export.columns") }}</legend>
        <label v-for="c in options.columns" :key="c.key" class="check" :class="{ off: !c.allowed }">
          <input v-model="columns" type="checkbox" :value="c.key" :disabled="!c.allowed" @change="preset = ''" />
          {{ c.label }}
        </label>
      </fieldset>
      <p v-if="options.columns.some((c) => !c.allowed)" class="muted small">{{ t("reports.export.bankNeedsRight") }}</p>
      <label v-if="ibanChosen && options.full_iban_allowed" class="check iban">
        <input v-model="form.full_iban" type="checkbox" />
        <span>{{ t("reports.export.fullIban") }}</span>
      </label>
      <p v-else-if="ibanChosen" class="muted small">{{ t("reports.export.ibanMasked") }}</p>
      <div class="save-preset">
        <input v-model="presetName" :placeholder="t('reports.export.presetName')" :aria-label="t('reports.export.presetName')" maxlength="80" />
        <button type="button" :disabled="!presetName.trim() || !ordered.length || busy" @click="savePreset">
          {{ t("reports.export.presetSave") }}
        </button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("reports.export.file") }}</h2>
      <div class="fields">
        <fieldset class="formats">
          <legend class="sr">{{ t("reports.export.file") }}</legend>
          <label class="check"><input v-model="form.format" type="radio" value="xlsx" /> {{ t("reports.export.xlsx") }}</label>
          <label class="check"><input v-model="form.format" type="radio" value="csv" /> {{ t("reports.export.csv") }}</label>
        </fieldset>
        <template v-if="form.format === 'csv'">
          <label class="field">
            <span>{{ t("reports.export.encoding") }}</span>
            <select v-model="form.encoding">
              <option value="utf-8">{{ t("reports.export.utf8") }}</option>
              <option value="windows-1252">{{ t("reports.export.cp1252") }}</option>
            </select>
          </label>
          <label class="field">
            <span>{{ t("reports.export.delimiter") }}</span>
            <select v-model="form.delimiter">
              <option value=";">{{ t("reports.export.semicolon") }}</option>
              <option value=",">{{ t("reports.export.comma") }}</option>
              <option value="tab">{{ t("reports.export.tab") }}</option>
            </select>
          </label>
        </template>
      </div>
      <p class="muted small">{{ t("reports.export.defused") }}</p>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy || working || !ordered.length || total === 0">
          {{ t("reports.export.start") }}
        </button>
        <span v-if="working" class="progress" role="status">
          <progress :value="percent" max="100" />
          {{ t("reports.export.working", [job?.done ?? 0, job?.total ?? 0]) }}
        </span>
        <template v-else-if="job?.status === 'done' && exportId">
          <button v-if="!file" type="button" class="primary" :disabled="busy" @click="saveExport(exportId)">
            {{ t("reports.export.save") }}
          </button>
          <button v-else type="button" @click="saveFile(file)">{{ t("reports.export.saveAgain") }}</button>
          <span class="muted" role="status">{{ file ? t("reports.export.saved") : t("reports.export.ready") }}</span>
        </template>
        <span v-else-if="job && job.status !== 'queued'" class="note warn" role="status">{{ job.error || t("reports.export.failed") }}</span>
      </div>
    </section>
  </form>
</template>

<style scoped>
section.card {
  padding: 12px 16px;
  margin-bottom: 12px;
}
.waiting ul {
  margin: 0;
  padding-left: 18px;
}
.waiting li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 4px 0;
}
h2 {
  font-size: 1rem;
  margin: 0 0 8px;
}
.fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
}
.field > span {
  display: block;
  font-size: 0.85rem;
  color: var(--muted);
  margin-bottom: 4px;
}
.count {
  margin: 10px 0 0;
  font-weight: 600;
}
.presets {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  margin-bottom: 8px;
}
.presets .field {
  flex: 1 1 260px;
  max-width: 600px;
}
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
}
.cols {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 2px 12px;
  margin: 8px 0;
}
label.check {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
}
label.check.off {
  color: var(--muted);
}
.iban {
  margin: 6px 0;
}
.save-preset {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.save-preset input {
  flex: 1 1 200px;
  max-width: 320px;
}
.formats {
  display: flex;
  flex-direction: column;
}
.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 10px;
}
.progress {
  display: inline-flex;
  align-items: center;
  gap: 8px;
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
</style>
