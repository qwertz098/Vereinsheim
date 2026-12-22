<script setup lang="ts">
// Donations of a year with the receipt that certifies each; donors with donations still without a receipt (a
// collective receipt over the year, or one per donation); a new donation, also from a row of a bank statement
// (`?entry=<row>` from the payments' import).
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { money } from "../../money";
import ConfirmBox from "../../components/ConfirmBox.vue";
import DonationForm from "./DonationForm.vue";
import NoticeState from "./NoticeState.vue";
import type { BankRow, Donation, DonationList, OpenDonor, Settings } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const thisYear = new Date().getFullYear();
const year = ref<number>(thisYear);
const list = ref<DonationList | null>(null);
const open = ref<OpenDonor[]>([]);
const settings = ref<Settings | null>(null);
const editing = ref<Donation | null | "new">(null);
const bankRow = ref<BankRow | null>(null);
const asking = ref(""); // the step asked about in the list: "issue <donation>", "delete <donation>" or "year <donor>"
const issued = ref("");
const bankProblem = ref("");
const years = computed(() => [...new Set([thisYear, thisYear - 1, ...(list.value?.years ?? [])])].toSorted((a, b) => b - a));

const load = () =>
  run(async () => {
    const [l, o, s] = await Promise.all([
      api.get<DonationList>("/donations", { year: year.value }),
      api.get<{ items: OpenDonor[] }>("/donations/open", { year: year.value }),
      api.get<Settings>("/donations/settings"),
    ]);
    list.value = l;
    open.value = o.items;
    settings.value = s;
  });

async function fromEntry(): Promise<void> {
  const entry = Number(route.query.entry);
  if (!entry) return;
  const row = await run(() => api.get<BankRow>(`/donations/bank-rows/${entry}`));
  if (!row) return;
  if (!row.bookable) {
    bankProblem.value = row.problem;
    return;
  }
  bankRow.value = row;
  editing.value = "new";
}
onMounted(async () => {
  await load();
  await fromEntry();
});
watch(year, () => {
  asking.value = "";
  void load();
});

async function done(): Promise<void> {
  const back = route.query.back;
  editing.value = null;
  bankRow.value = null;
  if (route.query.entry) await router.replace({ query: {} });
  if (typeof back === "string" && back.startsWith("/admin/")) {
    await router.push(back);
    return;
  }
  await load();
}
async function issueOne(d: Donation): Promise<void> {
  asking.value = "";
  const r = await run(() => api.post<{ number: string }>("/donations/receipts", { donation_id: d.id }));
  if (r) {
    issued.value = r.number;
    await load();
  }
}
async function issueYear(o: OpenDonor): Promise<void> {
  asking.value = "";
  const r = await run(() => api.post<{ number: string }>("/donations/receipts", { donor_id: o.donor_id, year: year.value }));
  if (r) {
    issued.value = r.number;
    await load();
  }
}
async function remove(d: Donation): Promise<void> {
  asking.value = "";
  if ((await run(() => api.del(`/donations/${d.id}`))) !== undefined) {
    editing.value = null;
    await load();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <NoticeState v-if="settings" :settings="settings" />
    <p v-if="bankProblem" class="note warn">{{ t(`donations.bank.${bankProblem}`) }}</p>
    <p v-if="issued" class="note ok">
      {{ t("donations.issued", [issued]) }}
      <RouterLink :to="{ name: 'donations', params: { tab: 'receipts' } }">{{ t("donations.toReceipts") }}</RouterLink>
    </p>
    <DonationForm v-if="editing" :key="editing === 'new' ? 'new' : editing.id" :donation="editing === 'new' ? null : editing" :bank-row="bankRow" @saved="done" @cancel="done" />
    <template v-else>
      <div class="actions top">
        <label class="field narrow">
          <span>{{ t("donations.year") }}</span>
          <select v-model.number="year">
            <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
        <button type="button" class="primary" @click="editing = 'new'">{{ t("donations.add") }}</button>
      </div>
      <section v-if="open.length" class="card stack">
        <h2>{{ t("donations.open.title", [year]) }}</h2>
        <p class="muted small">{{ t("donations.open.intro") }}</p>
        <ul class="list">
          <li v-for="o in open" :key="o.donor_id" class="item">
            <div class="head">
              <strong class="name">{{ o.name }}</strong>
              <span class="num">{{ money(o.count ? o.total : o.in_kind_total, locale) }}</span>
            </div>
            <div class="muted small">
              {{ [o.count ? t("donations.open.count", [o.count], o.count) : "", o.in_kind ? t("donations.open.inKind", [o.in_kind, money(o.in_kind_total, locale)], o.in_kind) : "", o.address_ok ? "" : t("donations.open.noAddress")].filter(Boolean).join(" · ") }}
            </div>
            <ConfirmBox v-if="asking === `year ${o.donor_id}`" :text="t('donations.confirmIssue', [o.name, money(o.total, locale)])" :yes="t('donations.issueNow')" :busy="busy" @yes="issueYear(o)" @no="asking = ''" />
            <div v-else-if="o.count" class="actions">
              <button type="button" :disabled="busy || !settings?.can_issue" @click="asking = `year ${o.donor_id}`">{{ t("donations.open.collective") }}</button>
            </div>
          </li>
        </ul>
      </section>
      <p v-if="list && !list.items.length" class="muted">{{ t("donations.none") }}</p>
      <section v-if="list?.items.length" class="card">
        <ul class="list">
          <li v-for="d in list.items" :key="d.id" class="item">
            <div class="head">
              <span class="day">{{ formatDay(d.received_on, locale) }}</span>
              <strong class="name">{{ d.donor_name }}</strong>
              <span class="num">{{ money(d.amount, locale, d.currency) }}</span>
            </div>
            <div class="muted small">
              {{
                [
                  t(`donations.kinds.${d.kind}`),
                  d.kind === "money" && d.way ? t(`donations.ways.${d.way}`) : "",
                  d.from_bank ? t("donations.fromBank") : "",
                  d.small && !d.receipt_id ? t("donations.small") : "",
                  d.description,
                  d.note,
                ]
                  .filter(Boolean)
                  .join(" · ")
              }}
            </div>
            <ConfirmBox v-if="asking === `issue ${d.id}`" :text="t('donations.confirmIssue', [d.donor_name, money(d.amount, locale, d.currency)])" :yes="t('donations.issueNow')" :busy="busy" @yes="issueOne(d)" @no="asking = ''" />
            <ConfirmBox v-else-if="asking === `delete ${d.id}`" :text="t('donations.confirmDelete', [d.donor_name, money(d.amount, locale, d.currency)])" :yes="t('donations.deleteNow')" danger :busy="busy" @yes="remove(d)" @no="asking = ''" />
            <div v-else class="actions">
              <span v-if="d.receipt_id" class="state paid">{{ t("donations.certified", [d.receipt_number]) }}</span>
              <template v-else>
                <button type="button" :disabled="busy || !settings?.can_issue" @click="asking = `issue ${d.id}`">{{ t("donations.issueOne") }}</button>
                <button type="button" @click="editing = d">{{ t("common.edit") }}</button>
                <span class="spacer" />
                <button type="button" class="danger" :disabled="busy" @click="asking = `delete ${d.id}`">{{ t("common.delete") }}</button>
              </template>
            </div>
          </li>
        </ul>
      </section>
      <p v-if="list && list.items.length" class="muted">{{ t("donations.total", [money(list.total, locale, list.currency)]) }}</p>
    </template>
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
  overflow-wrap: anywhere;
}
.top {
  align-items: end;
}
</style>
