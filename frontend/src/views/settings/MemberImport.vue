<script setup lang="ts">
// Member list import: template download, file → column mapping → preview → import in batches with progress. The file
// stays in the browser and goes with every request (the server keeps nothing between the steps). One import has one
// batch id: the server tags the members with it and the file line, so a batch sent again (after a lost answer) makes
// nobody twice, and "Continue" goes on from the batch that failed.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, useLatest } from "../../composables";
import { currentLocale } from "../../i18n";

interface Column {
  index: number;
  header: string;
  field: string;
  samples: string[];
}
interface Row {
  line: number;
  name: string;
  status: "problem" | "duplicate" | "warning" | "ok";
  texts: string[];
  duplicate_of: number | null;
  duplicate_row: number | null;
  exact: boolean;
}
interface Family {
  name: string;
  members: string[];
  payer: string;
  made: boolean;
  texts: string[];
}
interface Preview {
  kind: string;
  encoding: string;
  separator: string;
  columns: Column[];
  fields: string[];
  total: number;
  counts: { ok: number; warning: number; duplicate: number; problem: number };
  rows: Row[];
  rows_more: number;
  samples: { line: number; name: string; values: Record<string, string> }[];
  families: Family[];
  families_total: number;
  unknown_departments: Record<string, number>;
  unknown_groups: Record<string, number>;
  notices: string[];
  names_missing: boolean;
  one_column: boolean;
}
interface Result {
  total: number;
  done: number;
  next: number | null;
  imported: number;
  skipped_problems: number;
  skipped_duplicates: number;
  errors: { line: number; name: string; text: string }[];
  families_created: number;
  families_unchanged: number;
  family_errors: { name: string; text: string }[];
}

const BATCH = 250;
const MAX_BYTES = 5 * 1024 * 1024;
const SAMPLE_FIELDS = ["birth_date", "joined_on", "departments", "groups", "family", "iban", "phone", "email"];
const { t, te } = useI18n();
const router = useRouter();
const lang = computed(() => (currentLocale() === "de" ? "de" : "en"));
const file = ref(""); // base64
const fileName = ref("");
const preview = ref<Preview | null>(null);
const mapping = ref<Record<string, string>>({});
const joinedDefault = ref("");
const withDuplicates = ref(false);
const ignoreUnknown = ref(false);
const importing = ref(false);
const progress = ref<{ done: number; total: number } | null>(null);
// the import under way or ended: its batch id, where to go on, and the sums so far
const job = ref<{ batch: string; next: number | null; sums: Result } | null>(null);
const { busy, error, run } = useAction();
const createAction = useAction();

const fieldLabel = (f: string) => (te(`setup.fields.${f}`) ? t(`setup.fields.${f}`) : f);
const memberHref = (id: number) => router.resolve({ name: "member", params: { id } }).href;

function body(): Record<string, unknown> {
  return {
    file: file.value,
    mapping: Object.keys(mapping.value).length ? mapping.value : undefined,
    joined_default: joinedDefault.value || undefined,
    duplicates: withDuplicates.value ? "import" : "skip",
    ignore_unknown: ignoreUnknown.value,
  };
}

// The newest preview wins: answers to earlier mappings that arrive late are dropped.
const checker = useLatest(
  () => api.post<Preview>("/members/import/preview", body()),
  (p) => {
    preview.value = p;
    mapping.value = Object.fromEntries(p.columns.map((c) => [String(c.index), c.field]));
  },
  0,
);

function pick(event: Event): void {
  const input = event.target as HTMLInputElement;
  const chosen = input.files?.[0];
  input.value = ""; // choosing the same file again (after fixing it) reads it again
  if (!chosen) return;
  error.value = null;
  job.value = null;
  preview.value = null;
  if (chosen.size > MAX_BYTES) {
    error.value = { code: "import_too_large", message: t("setup.import.tooLarge") };
    return;
  }
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    const url = String(reader.result);
    file.value = url.slice(url.indexOf(",") + 1);
    fileName.value = chosen.name;
    mapping.value = {};
    void checker.now();
  });
  reader.readAsDataURL(chosen);
}

function setField(index: number, value: string): void {
  // a field belongs to one column: the column that had it gives it up
  for (const [k, v] of Object.entries(mapping.value)) if (v === value && value) mapping.value[k] = "";
  mapping.value[String(index)] = value;
  void checker.now();
}

const importable = computed(() => {
  const p = preview.value;
  if (!p || p.names_missing) return 0;
  return p.counts.ok + p.counts.warning + (withDuplicates.value ? p.counts.duplicate : 0);
});
const unknownDepartments = computed(() => Object.entries(preview.value?.unknown_departments ?? {}));
const unknownGroups = computed(() => Object.entries(preview.value?.unknown_groups ?? {}));
const incomplete = computed(() => !!job.value && job.value.next !== null && !importing.value);

function newBatch(): string {
  const stamp = new Date().toISOString().replace(/[^0-9]/g, "").slice(0, 14);
  return `${stamp}-${Math.random().toString(36).slice(2, 6)}`;
}

async function importFrom(start: number): Promise<void> {
  if (!preview.value || !job.value) return;
  importing.value = true;
  const sums = job.value.sums;
  progress.value = { done: start, total: preview.value.total };
  await run(async () => {
    let next: number | null = start;
    while (next !== null && job.value) {
      const r: Result = await api.post<Result>("/members/import", { ...body(), start: next, count: BATCH, batch: job.value.batch });
      sums.imported += r.imported;
      sums.skipped_problems += r.skipped_problems;
      sums.skipped_duplicates += r.skipped_duplicates;
      sums.errors.push(...r.errors);
      sums.families_created += r.families_created;
      sums.families_unchanged += r.families_unchanged;
      sums.family_errors.push(...r.family_errors);
      progress.value = { done: r.done, total: r.total };
      next = r.next;
      job.value.next = next; // a failed call leaves `next` at its own start: "Continue" sends it again
    }
  });
  importing.value = false;
  if (job.value?.next === null) {
    progress.value = null;
    preview.value = null;
  }
}

async function importRows(): Promise<void> {
  if (!preview.value) return;
  job.value = {
    batch: newBatch(),
    next: 0,
    sums: {
      total: preview.value.total, done: 0, next: 0, imported: 0, skipped_problems: 0, skipped_duplicates: 0, errors: [],
      families_created: 0, families_unchanged: 0, family_errors: [],
    },
  };
  await importFrom(0);
}

async function createUnknown(): Promise<void> {
  await createAction.run(async () => {
    for (const [name] of unknownDepartments.value) await api.post("/departments", { name });
    for (const [name] of unknownGroups.value) await api.post("/groups", { name });
  });
  await checker.now();
}
</script>

<template>
  <section class="card stack" aria-labelledby="setup-members">
    <h2 id="setup-members">{{ t("setup.import.title") }}</h2>
    <p>{{ t("setup.import.intro") }}</p>
    <p class="note">{{ t("setup.import.privacy") }}</p>
    <div class="line">
      <a class="button long" :href="`/api/v1/members/import/template?format=xlsx&lang=${lang}`">{{ t("setup.import.templateXlsx") }}</a>
      <a class="button" :href="`/api/v1/members/import/template?format=csv&lang=${lang}`">{{ t("setup.import.templateCsv") }}</a>
    </div>
    <p class="muted">{{ t("setup.import.templateHint") }}</p>
    <div class="line">
      <label class="button primary" :class="{ disabled: importing }">
        {{ t("setup.import.choose") }}
        <input
          type="file"
          accept=".csv,.txt,.tsv,.xlsx,.xls,.ods,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          hidden
          :disabled="importing"
          @change="pick"
        />
      </label>
      <span v-if="fileName" class="muted">{{ fileName }}</span>
    </div>
    <ErrorNote :error="error || checker.error.value" />

    <template v-if="preview">
      <p class="muted">
        {{ preview.kind === "xlsx" ? "Excel" : t("setup.import.csvInfo", [preview.encoding, preview.separator === "\t" ? "Tab" : preview.separator]) }}
      </p>
      <ul v-if="preview.notices.length" class="notices">
        <li v-for="(n, i) in preview.notices" :key="i">{{ n }}</li>
      </ul>
      <h3>{{ t("setup.import.columns") }}</h3>
      <div class="columns">
        <label v-for="c in preview.columns" :key="c.index" class="field column">
          <span>
            <strong>{{ c.header || t("setup.import.noHeader", [c.index + 1]) }}</strong>
            <em v-if="c.samples.some((s) => s)" class="samples">{{ c.samples.filter((s) => s).join(" · ") }}</em>
          </span>
          <select :value="mapping[String(c.index)] ?? ''" :disabled="importing" @change="setField(c.index, ($event.target as HTMLSelectElement).value)">
            <option value="">{{ t("setup.import.skip") }}</option>
            <option v-for="f in preview.fields" :key="f" :value="f">{{ fieldLabel(f) }}</option>
          </select>
        </label>
      </div>
      <label class="field joined">
        <span>{{ t("setup.import.joinedDefault") }}</span>
        <input v-model="joinedDefault" type="date" :disabled="importing" @change="checker.now()" />
      </label>
      <p v-if="preview.names_missing" class="note error">{{ t("setup.import.namesMissing") }}</p>
      <template v-else>
        <p class="note" role="status">
          {{ t("setup.import.counts", [preview.total, preview.counts.ok, preview.counts.warning, preview.counts.duplicate, preview.counts.problem]) }}
        </p>

        <div v-if="preview.samples.length" class="stack">
          <h3>{{ t("setup.import.samples") }}</h3>
          <table class="list">
            <thead>
              <tr>
                <th>{{ t("setup.import.line") }}</th>
                <th>{{ t("setup.import.name") }}</th>
                <th>{{ t("setup.import.values") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in preview.samples" :key="s.line">
                <td :data-label="t('setup.import.line')" class="nowrap">{{ s.line }}</td>
                <td :data-label="t('setup.import.name')">{{ s.name }}</td>
                <td :data-label="t('setup.import.values')">
                  <span v-for="f in SAMPLE_FIELDS.filter((x) => s.values[x])" :key="f" class="value">
                    <span class="muted">{{ fieldLabel(f) }}:</span> {{ s.values[f] }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="unknownDepartments.length || unknownGroups.length" class="note warn stack">
          <p v-if="unknownDepartments.length">
            {{ t("setup.import.unknownDepartments") }}
            <span v-for="[name, n] in unknownDepartments" :key="name" class="chip">{{ t("setup.import.nameRows", [name, n]) }}</span>
          </p>
          <p v-if="unknownGroups.length">
            {{ t("setup.import.unknownGroups") }}
            <span v-for="[name, n] in unknownGroups" :key="name" class="chip">{{ t("setup.import.nameRows", [name, n]) }}</span>
          </p>
          <div class="line">
            <button type="button" :disabled="importing || createAction.busy.value" @click="createUnknown">{{ t("setup.import.createUnknown") }}</button>
            <label class="check">
              <input v-model="ignoreUnknown" type="checkbox" :disabled="importing" @change="checker.now()" />
              {{ t("setup.import.ignoreUnknown") }}
            </label>
          </div>
          <ErrorNote :error="createAction.error.value" />
        </div>

        <table v-if="preview.rows.length" class="list">
          <thead>
            <tr>
              <th>{{ t("setup.import.line") }}</th>
              <th>{{ t("setup.import.name") }}</th>
              <th>{{ t("setup.import.status") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in preview.rows" :key="r.line" :class="`is-${r.status}`">
              <td :data-label="t('setup.import.line')" class="nowrap">{{ r.line }}</td>
              <td :data-label="t('setup.import.name')">{{ r.name || "–" }}</td>
              <td :data-label="t('setup.import.status')">
                <strong>{{ r.exact ? t("setup.import.state.exact") : t(`setup.import.state.${r.status}`) }}</strong>
                <span v-if="r.duplicate_row" class="after">{{ t("setup.import.sameAsLine", [r.duplicate_row]) }}</span>
                <a v-if="r.duplicate_of" class="after" :href="memberHref(r.duplicate_of)" target="_blank" rel="noopener">{{ t("setup.import.existing") }}</a>
                <div v-for="(x, i) in r.texts" :key="i">{{ x }}</div>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="preview.rows_more" class="muted">{{ t("setup.import.more", [preview.rows_more]) }}</p>

        <details v-if="preview.families.length" class="families">
          <summary>{{ t("setup.import.familiesTitle", [preview.families_total]) }}</summary>
          <ul>
            <li v-for="f in preview.families" :key="f.name" :class="{ muted: !f.made }">
              <strong>{{ f.name }}</strong>: {{ f.members.join(", ") }}
              <span v-if="f.made && f.payer" class="after">· {{ t("setup.import.pays", [f.payer]) }}</span>
              <div v-for="(x, i) in f.texts" :key="i" class="why">{{ x }}</div>
            </li>
          </ul>
        </details>

        <label v-if="preview.counts.duplicate" class="check">
          <input v-model="withDuplicates" type="checkbox" :disabled="importing" @change="checker.now()" />
          {{ t("setup.import.withDuplicates") }}
        </label>
        <p class="muted">{{ t("setup.import.noUndo") }}</p>
        <div class="line">
          <button class="primary" type="button" :disabled="busy || importing || checker.error.value !== null || !importable || incomplete" @click="importRows">
            {{ t("setup.import.import", [importable]) }}
          </button>
        </div>
      </template>
    </template>

    <div v-if="progress" class="progress" role="progressbar" :aria-valuenow="progress.done" :aria-valuemax="progress.total" aria-valuemin="0">
      <div class="bar" :style="{ width: `${progress.total ? (100 * progress.done) / progress.total : 100}%` }"></div>
      <span>{{ t("setup.import.progress", [progress.done, progress.total]) }}</span>
    </div>
    <div v-if="incomplete && job" class="note error stack" role="alert">
      <p>{{ t("setup.import.stopped", [job.next ?? 0, preview?.total ?? 0, job.sums.imported]) }}</p>
      <div class="line">
        <button class="primary" type="button" :disabled="busy" @click="importFrom(job.next ?? 0)">{{ t("setup.import.continue") }}</button>
      </div>
    </div>
    <div v-if="job && job.next === null" class="note ok" role="status">
      {{ t("setup.import.done", [job.sums.imported, job.sums.skipped_problems, job.sums.skipped_duplicates]) }}
      <span v-if="job.sums.families_created || job.sums.families_unchanged" class="after">
        {{ t("setup.import.familiesDone", [job.sums.families_created, job.sums.families_unchanged]) }}
      </span>
      <RouterLink class="after" :to="{ name: 'members', query: { import_batch: job.batch, status: 'all' } }">{{ t("setup.import.toMembers") }}</RouterLink>
    </div>
    <ul v-if="job?.sums.errors.length || job?.sums.family_errors.length" class="errors">
      <li v-for="e in job.sums.errors" :key="e.line">{{ t("setup.import.line") }} {{ e.line }} ({{ e.name }}): {{ e.text }}</li>
      <li v-for="e in job.sums.family_errors" :key="e.name">{{ t("setup.import.familyFailed", [e.name]) }} {{ e.text }}</li>
    </ul>
  </section>
</template>

<style scoped>
.button.long {
  white-space: normal;
  text-align: center;
  padding-block: 6px;
}
.line {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.columns {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}
.column span {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.samples {
  font-style: normal;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.joined {
  max-width: 260px;
}
.value {
  display: inline-block;
  margin-right: 10px;
  overflow-wrap: anywhere;
}
.chip {
  display: inline-block;
  margin: 2px 4px;
  padding: 0 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  white-space: nowrap;
}
.notices {
  margin: 0;
  padding-left: 20px;
  color: var(--warn);
}
.families ul {
  margin: 6px 0;
  padding-left: 20px;
}
.why {
  color: var(--warn);
}
tr.is-problem strong {
  color: var(--danger);
}
tr.is-duplicate strong,
tr.warning strong {
  color: var(--warn);
}
label.disabled {
  opacity: 0.5;
  pointer-events: none;
}
.progress {
  position: relative;
  height: 28px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--panel2);
}
.progress .bar {
  height: 100%;
  background: var(--accent-soft);
  transition: width 0.2s;
}
.progress span {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.85rem;
}
.after {
  margin-left: 0.3em;
}
.errors {
  color: var(--danger);
}
</style>
