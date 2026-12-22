<script setup lang="ts">
// Issued receipts by year: the stored copy, a duplicate for a donor who lost the original (marked "DUPLIKAT"),
// cancelling with a reason (the receipt keeps its number; its donations can be certified again).
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { money } from "../../money";
import ConfirmBox from "../../components/ConfirmBox.vue";
import type { Receipt } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const items = ref<Receipt[]>([]);
const years = ref<number[]>([]);
const year = ref<number | "">("");
const cancelling = ref<number | null>(null);
const reason = ref("");
const duplicating = ref<number | null>(null); // the receipt whose duplicate is asked about

const load = () =>
  run(async () => {
    const page = await api.get<{ items: Receipt[]; years: number[] }>("/donations/receipts", year.value ? { year: year.value } : undefined);
    items.value = page.items;
    years.value = page.years;
  });
onMounted(load);

const file = (r: Receipt) => run(() => download(`/donations/receipts/${r.id}/file`));
async function duplicate(r: Receipt): Promise<void> {
  duplicating.value = null;
  await run(async () => {
    await download(`/donations/receipts/${r.id}/duplicate`);
    await load();
  });
}
/** Open the cancel box of one receipt (null: close it), always with an empty reason. */
function askCancel(id: number | null): void {
  cancelling.value = id;
  reason.value = "";
}
async function cancel(r: Receipt): Promise<void> {
  if ((await run(() => api.post(`/donations/receipts/${r.id}/cancel`, { reason: reason.value }))) !== undefined) {
    askCancel(null);
    await load();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="actions">
      <label class="field narrow">
        <span>{{ t("donations.year") }}</span>
        <select v-model="year" @change="load">
          <option value="">{{ t("donations.allYears") }}</option>
          <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
    </div>
    <p v-if="!items.length" class="muted">{{ t("donations.receipts.none") }}</p>
    <section v-if="items.length" class="card">
      <ul class="list">
        <li v-for="r in items" :key="r.id" class="item" :class="{ cancelled: r.status === 'cancelled' }">
          <div class="head">
            <strong>{{ r.number }}</strong>
            <span class="name">{{ r.donor_name || t("donations.donors.anonymised") }}</span>
            <span class="num">{{ money(r.total, locale, r.currency) }}</span>
          </div>
          <div class="muted small">
            {{
              [
                t(`donations.receipts.kinds.${r.kind}`),
                r.kind === "collective" ? t("donations.receipts.lines", [r.lines.length, r.period_start.slice(0, 4)]) : formatDay(r.period_start, locale),
                t("donations.receipts.issued", [formatDay(r.issued_on, locale)]),
                r.machine ? t("donations.receipts.machine") : "",
                r.duplicates ? t("donations.receipts.duplicates", [r.duplicates, formatDay(r.last_duplicate_on, locale)], r.duplicates) : "",
              ]
                .filter(Boolean)
                .join(" · ")
            }}
          </div>
          <div v-if="r.status === 'cancelled'" class="warn small">{{ t("donations.receipts.cancelledOn", [formatDay(r.cancelled_on, locale), r.cancel_reason]) }}</div>
          <div v-if="cancelling === r.id" class="stack">
            <label class="field"><span>{{ t("donations.receipts.reason") }}</span><input v-model="reason" maxlength="500" required /></label>
            <p class="muted small">{{ t("donations.receipts.cancelHint") }}</p>
            <div class="actions">
              <button type="button" class="danger" :disabled="busy || !reason.trim()" @click="cancel(r)">{{ t("donations.receipts.cancel") }}</button>
              <button type="button" @click="askCancel(null)">{{ t("common.close") }}</button>
            </div>
          </div>
          <ConfirmBox v-else-if="duplicating === r.id" :text="t('donations.receipts.confirmDuplicate', [r.number, r.donor_name])" :yes="t('donations.receipts.duplicateNow')" :busy="busy" @yes="duplicate(r)" @no="duplicating = null" />
          <div v-else class="actions">
            <button v-if="r.has_file" type="button" :disabled="busy" @click="file(r)">{{ t("donations.receipts.file") }}</button>
            <button v-if="r.has_file && r.status === 'issued'" type="button" :disabled="busy" @click="duplicating = r.id">{{ t("donations.receipts.duplicate") }}</button>
            <button v-if="r.status === 'issued'" type="button" class="danger" @click="askCancel(r.id)">{{ t("donations.receipts.cancel") }}</button>
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.item {
  border-bottom: 1px solid var(--line);
  padding: 8px 2px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.item:last-child {
  border-bottom: 0;
}
.item.cancelled .head {
  text-decoration: line-through;
  color: var(--muted);
}
.head {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: baseline;
}
.name {
  flex: 1;
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
