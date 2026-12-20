<script setup lang="ts">
// Fee runs: a draft for a period, checked here, then made final with the SEPA file for online banking. A final run is
// never deleted, only cancelled (for instance when the bank refused the file); who joins after the main run of a period
// is collected by a supplementary run.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { ApiError, api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { euros } from "../../money";

interface Line {
  key: string;
  member_id: number;
  name: string;
  department: string;
  kind: "person" | "family";
  months: number;
  amount_cents: number;
}
interface Item {
  id: number;
  payer_member_id: number | null;
  family_id: number | null;
  payer_name: string;
  amount_cents: number;
  problem: string;
  lines: Line[];
  end_to_end_id: string;
  iban_hint: string;
}
interface Run {
  id: number;
  period_start: string;
  period_end: string;
  kind: "main" | "supplement";
  status: "draft" | "final" | "cancelled";
  collection_date: string | null;
  total_cents: number;
  collectable_cents: number;
  payers: number;
  problems: number;
  has_file: boolean;
  file_cents: number;
  file_count: number;
  downloaded_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
}

const { t, locale } = useI18n();
const runs = ref<Run[]>([]);
const open = ref<(Run & { items: Item[] }) | null>(null);
const period = ref({ period_months: 6, year_start_month: 1 });
const { error, busy, run } = useAction();
const addDays = (iso: string, days: number) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};
// Fees are collected after the period (plan): suggest the first day of the period that ended last.
const lastPeriodDay = computed(() => {
  const [y, m] = todayIso().split("-").map(Number) as [number, number];
  const { period_months: months, year_start_month: first } = period.value;
  const index = y * 12 + m - 1;
  const start = index - ((((index - (first - 1)) % months) + months) % months) - months;
  return `${Math.floor(start / 12)}-${String((start % 12) + 1).padStart(2, "0")}-01`;
});
const newPeriod = ref("");
const newKind = ref<"main" | "supplement">("main");
const collection = ref(addDays(todayIso(), 5));
const label = (r: Run) => `${formatDay(r.period_start, locale.value)} – ${formatDay(r.period_end, locale.value)}`;
// The run list tells the board which runs still matter: a final run with a file not yet downloaded is the next step.
const nextStep = (r: Run) =>
  r.status === "draft" ? t("fees.runs.next.check") : r.status === "final" && !r.downloaded_at ? t("fees.runs.next.download") : "";

async function load(): Promise<void> {
  const [list, settings] = await Promise.all([
    api.get<{ items: Run[] }>("/fees/runs"),
    api.get<{ period_months: number; year_start_month: number }>("/fees/settings"),
  ]);
  runs.value = list.items;
  period.value = settings;
  if (!newPeriod.value) newPeriod.value = lastPeriodDay.value;
}

const show = (id: number) =>
  run(async () => {
    open.value = await api.get(`/fees/runs/${id}`);
  });

async function create(): Promise<void> {
  const body = { period_start: newPeriod.value, kind: newKind.value, unfinished_ok: false };
  await run(async () => {
    try {
      open.value = await api.post("/fees/runs", body);
    } catch (err) {
      // a period that has not ended: the board decides (who joins later goes into a supplementary run)
      if (!(err instanceof ApiError && err.code === "period_not_ended")) throw err;
      if (!confirm(t("fees.runs.confirmUnfinished", [formatDay(err.args[0] ?? "", locale.value)]))) return;
      open.value = await api.post("/fees/runs", { ...body, unfinished_ok: true });
    }
    await load();
  });
}

const recalculate = () =>
  run(async () => {
    if (open.value) open.value = await api.post(`/fees/runs/${open.value.id}/recalculate`);
    await load();
  });

async function finalize(): Promise<void> {
  const r = open.value;
  if (!r || !confirm(t("fees.runs.confirmFinalize", [formatDay(collection.value, locale.value), euros(r.collectable_cents, locale.value)]))) return;
  await run(async () => {
    open.value = await api.post(`/fees/runs/${r.id}/finalize`, { collection_date: collection.value });
    await load();
  });
  // the server names the first possible day: take it, so the next try works
  const err = error.value;
  if (err instanceof ApiError && ["collection_date_too_early", "collection_date_not_business_day"].includes(err.code) && err.args[0]) {
    collection.value = err.args[0];
  }
}

const remove = () =>
  run(async () => {
    const r = open.value;
    if (!r || !confirm(t("fees.runs.confirmDelete"))) return;
    await api.del(`/fees/runs/${r.id}`);
    open.value = null;
    await load();
  });

const cancel = () =>
  run(async () => {
    const r = open.value;
    if (!r) return;
    const reason = prompt(t("fees.runs.cancelReason"))?.trim();
    if (!reason) return;
    open.value = await api.post(`/fees/runs/${r.id}/cancel`, { reason });
    await load();
  });

function downloaded(): void {
  // the server records the first download; show it without waiting for a reload
  setTimeout(() => {
    if (open.value) void show(open.value.id);
    void run(load);
  }, 800);
}

onMounted(() => run(load));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <form class="card actions new" @submit.prevent="create">
      <label class="field">
        <span>{{ t("fees.runs.dayInPeriod") }}</span>
        <input v-model="newPeriod" type="date" required />
      </label>
      <label class="field">
        <span>{{ t("fees.runs.kind") }}</span>
        <select v-model="newKind">
          <option value="main">{{ t("fees.runs.kinds.main") }}</option>
          <option value="supplement">{{ t("fees.runs.kinds.supplement") }}</option>
        </select>
      </label>
      <button class="primary" type="submit" :disabled="busy">{{ t("fees.runs.create") }}</button>
      <p class="muted hint">{{ t(newKind === "main" ? "fees.runs.createHint" : "fees.runs.supplementHint") }}</p>
    </form>

    <section v-if="open" class="card stack">
      <div class="title">
        <h2>{{ label(open) }}</h2>
        <span v-if="open.kind === 'supplement'" class="tag">{{ t("fees.runs.kinds.supplement") }}</span>
        <span class="tag" :class="open.status">{{ t(`fees.runs.status.${open.status}`) }}</span>
        <span class="spacer" />
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
      <p v-if="open.status === 'draft'">
        {{ t("fees.runs.summary", [euros(open.collectable_cents, locale), open.payers - open.problems, euros(open.total_cents, locale)]) }}
        <strong v-if="open.problems" class="warn">{{ t("fees.runs.problems", [open.problems]) }}</strong>
      </p>
      <p v-else>
        {{ t("fees.runs.fileSummary", [euros(open.file_cents, locale), open.file_count, formatDay(open.collection_date, locale)]) }}
        <strong v-if="open.problems" class="warn">{{ t("fees.runs.problemsOutside", [open.problems]) }}</strong>
      </p>
      <p v-if="open.status === 'cancelled'" class="note">{{ t("fees.runs.cancelledBecause", [open.cancel_reason]) }}</p>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("fees.runs.payer") }}</th>
            <th>{{ t("fees.runs.for") }}</th>
            <th>{{ t("fees.rates.amount") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in open.items" :key="item.id" :class="{ problem: item.problem }">
            <td>
              <RouterLink v-if="item.payer_member_id" :to="{ name: 'member', params: { id: item.payer_member_id } }">{{ item.payer_name }}</RouterLink>
              <span v-else>{{ item.payer_name }}</span>
              <span v-if="item.family_id" class="muted small"> · {{ t("fees.runs.familyPayer") }}</span>
              <div v-if="item.iban_hint" class="muted small">{{ item.iban_hint }}</div>
              <div v-if="item.problem" class="warn small">{{ t(`fees.runs.problem.${item.problem}`) }}</div>
            </td>
            <td :data-label="t('fees.runs.for')">
              <div v-for="(line, i) in item.lines" :key="i" class="small line">
                <span>
                  {{ line.name }} · {{ line.department || t("fees.rates.base") }}
                  <span v-if="line.kind === 'family'" class="muted">({{ t("fees.rates.kinds.family") }})</span>
                  <span class="muted"> · {{ t("fees.runs.months", [line.months]) }}</span>
                </span>
                <span v-if="line.amount_cents" class="num muted">{{ euros(line.amount_cents, locale) }}</span>
              </div>
            </td>
            <td :data-label="t('fees.rates.amount')" class="num">{{ euros(item.amount_cents, locale) }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="open.status === 'draft'" class="actions finish">
        <button type="button" :disabled="busy" @click="recalculate">{{ t("fees.runs.recalculate") }}</button>
        <label class="field">
          <span>{{ t("fees.runs.collectionDate") }}</span>
          <input v-model="collection" type="date" :min="addDays(todayIso(), 1)" required />
        </label>
        <button class="primary" type="button" :disabled="busy" @click="finalize">{{ t("fees.runs.finalize") }}</button>
      </div>
      <p v-if="open.status === 'draft'" class="muted small">{{ t("fees.runs.collectionHint") }}</p>
      <div v-else class="actions">
        <a v-if="open.has_file" class="button" :class="{ primary: open.status === 'final' }" :href="`/api/v1/fees/runs/${open.id}/file`" @click="downloaded">{{ t("fees.runs.download") }}</a>
        <span v-if="open.downloaded_at" class="muted">{{ t("fees.runs.downloadedAt", [formatDay(open.downloaded_at.slice(0, 10), locale)]) }}</span>
      </div>
      <p v-if="open.status === 'final'" class="muted">{{ t("fees.runs.uploadHint") }}</p>
      <div class="actions">
        <button v-if="open.status === 'draft'" type="button" class="danger" :disabled="busy" @click="remove">{{ t("fees.runs.delete") }}</button>
        <button v-if="open.status === 'final'" type="button" class="danger" :disabled="busy" @click="cancel">{{ t("fees.runs.cancel") }}</button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("fees.runs.title") }}</h2>
      <p v-if="!runs.length" class="muted">{{ t("fees.runs.none") }}</p>
      <table v-else class="list">
        <tbody>
          <tr v-for="r in runs" :key="r.id" :class="{ muted: r.status === 'cancelled' }">
            <td>
              <a href="#" @click.prevent="show(r.id)">{{ label(r) }}</a>
              <span v-if="r.kind === 'supplement'" class="muted small"> · {{ t("fees.runs.kinds.supplement") }}</span>
            </td>
            <td><span class="tag" :class="r.status">{{ t(`fees.runs.status.${r.status}`) }}</span></td>
            <td class="num">{{ euros(r.status === "draft" ? r.total_cents : r.file_cents, locale) }}</td>
            <td>
              <span v-if="r.problems" class="warn">{{ t("fees.runs.problems", [r.problems]) }}</span>
              <span v-if="nextStep(r)" class="muted small next">{{ nextStep(r) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.new {
  align-items: flex-end;
  margin-top: 0;
}
.new .hint {
  flex-basis: 100%;
  margin: 0;
}
.title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.title h2 {
  margin: 0;
}
.spacer {
  flex: 1;
}
.tag {
  font-size: 0.75rem;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--panel2);
}
.tag.final {
  background: var(--accent-soft);
}
.warn {
  color: var(--warn);
}
.small {
  font-size: 0.9rem;
}
.next {
  margin-left: 8px;
}
.line {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
tr.problem td {
  background: color-mix(in srgb, var(--warn) 8%, transparent);
}
.finish {
  align-items: flex-end;
}
</style>
