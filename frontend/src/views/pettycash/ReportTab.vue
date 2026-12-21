<script setup lang="ts">
// Reports of the petty cash for the board and the treasurer: a month or a year per box and category, and the files
// for the books: cash book as Excel or CSV, as PDF per box, and the receipts as ZIP.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { money as shownMoney } from "../../money";
import FileButton from "./FileButton.vue";
import type { Box, BoxList } from "./types";

interface Line {
  kind: "category" | "transfer" | "bank" | "difference" | "none";
  label: string;
  income: number;
  expense: number;
}
interface BoxReport {
  box_id: number;
  name: string;
  department: string;
  closed_on: string | null;
  opening: number;
  income: number;
  expense: number;
  closing: number;
  entries: number;
  without_receipt: number;
  transfer_in: number;
  transfer_out: number;
  lines: Line[];
}
interface Report {
  year: number;
  month: number | null;
  start: string;
  end: string;
  period: string;
  currency: string;
  boxes: BoxReport[];
  opening: number;
  income: number;
  expense: number;
  transfer_in: number;
  transfer_out: number;
  closing: number;
}

const { t, locale } = useI18n();
const { error, run } = useAction();
const now = todayIso();
const year = ref(Number(now.slice(0, 4)));
const month = ref(Number(now.slice(5, 7)));
const boxId = ref<number | null>(null);
const boxes = ref<Box[]>([]);
const report = ref<Report | null>(null);
const years = computed(() => {
  const first = Math.min(Number(now.slice(0, 4)), ...boxes.value.map((b) => Number(b.opening_on.slice(0, 4))));
  return Array.from({ length: Number(now.slice(0, 4)) - first + 1 }, (_, i) => Number(now.slice(0, 4)) - i);
});
const monthName = (m: number) => new Intl.DateTimeFormat(locale.value, { month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2000, m - 1, 1)));
const money = (minor: number) => shownMoney(minor, locale.value);
const query = computed(() => ({ year: year.value, month: month.value || undefined, box_id: boxId.value ?? undefined }));

async function load(): Promise<void> {
  report.value = await api.get<Report>("/pettycash/report", query.value);
}
onMounted(() =>
  run(async () => {
    boxes.value = (await api.get<BoxList>("/pettycash/boxes", { closed: true })).items;
    await load();
  }),
);
watch(query, () => void run(load));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section class="card stack">
      <div class="period">
        <label class="field">
          <span>{{ t("pettycash.month") }}</span>
          <select v-model="month">
            <option :value="0">{{ t("pettycash.wholeYear") }}</option>
            <option v-for="m in 12" :key="m" :value="m">{{ monthName(m) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("pettycash.year") }}</span>
          <select v-model="year">
            <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("pettycash.box") }}</span>
          <select v-model="boxId">
            <option :value="null">{{ t("pettycash.report.allBoxes") }}</option>
            <option v-for="b in boxes" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select>
        </label>
      </div>
      <div class="actions">
        <FileButton :key="`x${JSON.stringify(query)}`" path="/pettycash/export" :body="{ ...query, format: 'xlsx' }" :label="t('pettycash.report.excel')" @error="error = $event" />
        <FileButton :key="`c${JSON.stringify(query)}`" path="/pettycash/export" :body="{ ...query, format: 'csv' }" :label="t('pettycash.report.csv')" @error="error = $event" />
        <FileButton :key="`z${JSON.stringify(query)}`" path="/pettycash/receipts-zip" :body="query" :label="t('pettycash.report.zip')" @error="error = $event" />
      </div>
    </section>

    <template v-if="report">
      <p v-if="!report.boxes.length" class="muted">{{ t("pettycash.report.none") }}</p>
      <section v-for="b in report.boxes" :key="b.box_id" class="card stack">
        <div class="title">
          <h2>{{ b.name }}</h2>
          <span v-if="b.department" class="muted">{{ b.department }}</span>
          <span class="spacer" />
          <FileButton :key="`p${b.box_id}${JSON.stringify(query)}`" path="/pettycash/book-pdf" :body="{ ...query, box_id: b.box_id }" :label="t('pettycash.report.pdf')" @error="error = $event" />
        </div>
        <p class="muted small">{{ report.period }} · {{ formatDay(report.start, locale) }} – {{ formatDay(report.end, locale) }}</p>
        <table class="plain">
          <thead>
            <tr>
              <th>{{ t("pettycash.category") }}</th>
              <th class="num">{{ t("pettycash.income") }}</th>
              <th class="num">{{ t("pettycash.expense") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{{ t("pettycash.opening") }}</td>
              <td class="num" colspan="2">{{ money(b.opening) }}</td>
            </tr>
            <tr v-for="l in b.lines" :key="`${l.kind}-${l.label}`">
              <td :class="{ muted: l.kind !== 'category' }">{{ l.label }}</td>
              <td class="num">{{ l.income ? money(l.income) : "" }}</td>
              <td class="num">{{ l.expense ? money(l.expense) : "" }}</td>
            </tr>
            <tr class="sum">
              <td>{{ t("pettycash.report.total") }}</td>
              <td class="num">{{ money(b.income) }}</td>
              <td class="num">{{ money(b.expense) }}</td>
            </tr>
            <tr class="sum">
              <td>{{ t("pettycash.closing") }}</td>
              <td class="num" colspan="2">{{ money(b.closing) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="b.without_receipt" class="note warn">{{ t("pettycash.report.withoutReceipt", b.without_receipt) }}</p>
      </section>
      <section v-if="report.boxes.length > 1" class="card">
        <h2>{{ t("pettycash.report.allBoxes") }}</h2>
        <dl class="sums">
          <div><dt>{{ t("pettycash.opening") }}</dt><dd class="num">{{ money(report.opening) }}</dd></div>
          <div><dt>{{ t("pettycash.income") }}</dt><dd class="num">{{ money(report.income) }}</dd></div>
          <div><dt>{{ t("pettycash.expense") }}</dt><dd class="num">{{ money(report.expense) }}</dd></div>
          <div><dt>{{ t("pettycash.closing") }}</dt><dd class="num">{{ money(report.closing) }}</dd></div>
        </dl>
        <p v-if="report.transfer_in || report.transfer_out" class="small" data-testid="transfers">
          {{ t("pettycash.report.transfers", [money(report.transfer_in), money(report.transfer_out)]) }}
        </p>
        <p class="muted small">{{ t("pettycash.report.transfersNet") }}</p>
      </section>
      <p class="muted small">{{ t("pettycash.retention") }}</p>
    </template>
  </div>
</template>

<style scoped>
.period {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.period .field {
  flex: 1 1 140px;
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
.small {
  font-size: 0.88rem;
}
tr.sum td {
  font-weight: 600;
}
.sums {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 8px;
  margin: 0;
}
.sums div {
  background: var(--panel2);
  border-radius: var(--radius);
  padding: 6px 10px;
}
.sums dt {
  font-size: 0.8rem;
  color: var(--muted);
}
.sums dd {
  margin: 0;
  font-weight: 600;
}
</style>
