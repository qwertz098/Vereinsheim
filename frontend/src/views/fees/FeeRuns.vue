<script setup lang="ts">
// Fee runs: a draft for a period, checked here, then made final with the SEPA file for online banking.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { euros } from "../../money";

interface Line {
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
  payer_name: string;
  amount_cents: number;
  problem: string;
  lines: Line[];
}
interface Run {
  id: number;
  period_start: string;
  period_end: string;
  status: "draft" | "final";
  collection_date: string | null;
  total_cents: number;
  collectable_cents: number;
  payers: number;
  problems: number;
  has_file: boolean;
}

const { t, locale } = useI18n();
const runs = ref<Run[]>([]);
const open = ref<(Run & { items: Item[] }) | null>(null);
const periodMonths = ref(6);
const { error, busy, run } = useAction();
const addDays = (iso: string, days: number) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};
// Fees are collected after the period (plan): suggest a day in the period that just ended.
const lastPeriodDay = computed(() => {
  const [y, m] = todayIso().split("-").map(Number) as [number, number];
  const d = new Date(Date.UTC(y, m - 1 - periodMonths.value, 1));
  return d.toISOString().slice(0, 10);
});
const newPeriod = ref("");
const collection = ref(addDays(todayIso(), 7));
const label = (r: Run) => `${formatDay(r.period_start, locale.value)} – ${formatDay(r.period_end, locale.value)}`;

async function load(): Promise<void> {
  const [list, settings] = await Promise.all([
    api.get<{ items: Run[] }>("/fees/runs"),
    api.get<{ period_months: number }>("/fees/settings"),
  ]);
  runs.value = list.items;
  periodMonths.value = settings.period_months;
  if (!newPeriod.value) newPeriod.value = lastPeriodDay.value;
}

const show = (id: number) =>
  run(async () => {
    open.value = await api.get(`/fees/runs/${id}`);
  });

const create = () =>
  run(async () => {
    open.value = await api.post("/fees/runs", { period_start: newPeriod.value });
    await load();
  });

const recalculate = () =>
  run(async () => {
    if (open.value) open.value = await api.post(`/fees/runs/${open.value.id}/recalculate`);
    await load();
  });

const finalize = () =>
  run(async () => {
    if (!open.value || !confirm(t("fees.runs.confirmFinalize", [formatDay(collection.value, locale.value)]))) return;
    open.value = await api.post(`/fees/runs/${open.value.id}/finalize`, { collection_date: collection.value });
    await load();
  });

const remove = () =>
  run(async () => {
    const r = open.value;
    if (!r || !confirm(t(r.status === "final" ? "fees.runs.confirmDeleteFinal" : "fees.runs.confirmDelete"))) return;
    await api.del(`/fees/runs/${r.id}`);
    open.value = null;
    await load();
  });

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
      <button class="primary" type="submit" :disabled="busy">{{ t("fees.runs.create") }}</button>
      <p class="muted hint">{{ t("fees.runs.createHint") }}</p>
    </form>

    <section v-if="open" class="card stack">
      <div class="title">
        <h2>{{ label(open) }}</h2>
        <span class="tag" :class="open.status">{{ t(`fees.runs.status.${open.status}`) }}</span>
        <span class="spacer" />
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
      <p>
        {{ t("fees.runs.summary", [euros(open.collectable_cents, locale), open.payers - open.problems, euros(open.total_cents, locale)]) }}
        <strong v-if="open.problems" class="warn">{{ t("fees.runs.problems", [open.problems]) }}</strong>
      </p>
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
              <div v-if="item.problem" class="warn small">{{ t(`fees.runs.problem.${item.problem}`) }}</div>
            </td>
            <td :data-label="t('fees.runs.for')">
              <div v-for="(line, i) in item.lines" :key="i" class="small">
                {{ line.name }} · {{ line.department || t("fees.rates.base") }}
                <span v-if="line.kind === 'family'" class="muted">({{ t("fees.rates.kinds.family") }})</span>
                <span v-if="line.months" class="muted"> · {{ t("fees.runs.months", [line.months]) }}</span>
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
      <div v-else class="actions">
        <a v-if="open.has_file" class="button primary" :href="`/api/v1/fees/runs/${open.id}/file`">{{ t("fees.runs.download") }}</a>
        <span class="muted">{{ t("fees.runs.collectedOn", [formatDay(open.collection_date, locale)]) }}</span>
      </div>
      <p v-if="open.status === 'final'" class="muted">{{ t("fees.runs.uploadHint") }}</p>
      <div class="actions"><button type="button" class="danger" @click="remove">{{ t("fees.runs.delete") }}</button></div>
    </section>

    <section class="card">
      <h2>{{ t("fees.runs.title") }}</h2>
      <p v-if="!runs.length" class="muted">{{ t("fees.runs.none") }}</p>
      <table v-else class="list">
        <tbody>
          <tr v-for="r in runs" :key="r.id">
            <td><a href="#" @click.prevent="show(r.id)">{{ label(r) }}</a></td>
            <td><span class="tag" :class="r.status">{{ t(`fees.runs.status.${r.status}`) }}</span></td>
            <td class="num">{{ euros(r.total_cents, locale) }}</td>
            <td><span v-if="r.problems" class="warn">{{ t("fees.runs.problems", [r.problems]) }}</span></td>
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
tr.problem td {
  background: color-mix(in srgb, var(--warn) 8%, transparent);
}
.finish {
  align-items: flex-end;
}
</style>
