<script setup lang="ts">
// Bank statement import: choose a CAMT (or MT940) file from online banking, it is read in the background, then each
// booking shows the claim it seems to belong to. Sure matches (reference, end-to-end id, the collection of a run) are
// ticked; everything else is a suggestion or left for a choice. Nothing is booked before "Book"; a booking is never
// booked twice, also when the same statement is read again.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { demo } from "../../demo";
import { modules } from "../../modules";
import { money, toMinor } from "../../money";
import { can } from "../../session";
import ClaimSearch from "./ClaimSearch.vue";
import type { Claim } from "./payments";

interface Import {
  id: number;
  file_name: string;
  format: string;
  status: "reading" | "ready" | "booked" | "failed";
  error: string;
  account: string;
  entries: number;
  booked: number;
  created_at: string;
  job_id: number | null;
}
interface Row {
  id: number;
  booked_on: string;
  amount_cents: number;
  currency: string;
  kind: "credit" | "return" | "collection" | "debit";
  reason: string;
  charges_cents: number;
  charges_high: boolean;
  counterparty: string;
  remittance: string;
  reference: string;
  match_item_id: number | null;
  match_run_id: number | null;
  match_how: string;
  match_label: string;
  match_open_cents: number | null;
  match_payer_id: number | null;
  difference_cents: number;
  suggested: boolean;
  problem: string;
  payment_id: number | null;
}
interface Detail extends Import {
  rows: Row[];
  results?: { entry_id: number; ok: boolean; error: string }[];
}

const { t, locale } = useI18n();
const route = useRoute();
// an incoming transfer that is no fee payment can be booked as a donation instead (module "donations")
const donatable = (r: Row) => modules.donations && can("donations") && r.kind === "credit" && !r.payment_id && !r.problem;
const imports = ref<Import[]>([]);
const open = ref<Detail | null>(null);
interface Pick {
  book: boolean;
  item: number | null;
  payer: number | null;
  split: { item: number | null; amount: string }[] | null; // a credit over several claims of one payer
}
const pick = ref<Record<number, Pick>>({});
const job = ref<{ status: string; done: number; total: number } | null>(null);
const { error, busy, run } = useAction();
const fileInput = ref<HTMLInputElement | null>(null);

async function loadList(): Promise<void> {
  imports.value = (await api.get<{ items: Import[] }>("/payments/imports")).items;
}
onMounted(() => run(loadList));

function adopt(d: Detail): void {
  open.value = d;
  const next: Record<number, Pick> = {};
  for (const r of d.rows) next[r.id] = { book: r.suggested, item: r.match_item_id, payer: r.match_payer_id, split: null };
  pick.value = next;
}

const show = (id: number) => run(async () => adopt(await api.get<Detail>(`/payments/imports/${id}`)));

// a row is booked only with somewhere to go: a claim, the parts of a split, or a run's collection
function chooseClaim(r: Row, c: Claim | null): void {
  const p = pick.value[r.id];
  if (!p) return;
  p.payer = c?.payer_member_id ?? null;
  p.book = !!c;
}
function startSplit(r: Row): void {
  const p = pick.value[r.id];
  if (!p) return;
  p.split = [
    { item: p.item, amount: "" },
    { item: null, amount: "" },
  ];
}
const ready = (r: Row) => {
  const p = pick.value[r.id];
  if (!p?.book || r.payment_id) return false;
  if (r.kind === "collection") return true;
  if (p.split) return p.split.every((x) => x.item && toMinor(x.amount) !== null) && splitSum(r) === r.amount_cents;
  return !!p.item;
};
const splitSum = (r: Row) => (pick.value[r.id]?.split ?? []).reduce((sum, x) => sum + (toMinor(x.amount) ?? 0), 0);

function base64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(String(reader.result).split(",", 2)[1] ?? ""));
    reader.addEventListener("error", () => reject(reader.error));
    reader.readAsDataURL(file);
  });
}

let timer: ReturnType<typeof setTimeout> | undefined;
function follow(importId: number, jobId: number): void {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      job.value = await api.get(`/jobs/${jobId}`);
    } catch (err) {
      error.value = err;
      return;
    }
    if (job.value && ["queued", "running"].includes(job.value.status)) follow(importId, jobId);
    else {
      job.value = null;
      await loadList();
      await show(importId);
    }
  }, 500);
}

async function upload(): Promise<void> {
  const file = fileInput.value?.files?.[0];
  if (!file) return;
  await run(async () => {
    const made = await api.post<Import>("/payments/imports", { file_name: file.name, data: await base64(file) });
    if (fileInput.value) fileInput.value.value = "";
    job.value = { status: "queued", done: 0, total: 0 };
    if (made.job_id) follow(made.id, made.job_id);
  });
}

const chosen = computed(() => open.value?.rows.filter(ready) ?? []);
const book = () =>
  run(async () => {
    const d = open.value;
    if (!d || !chosen.value.length) return;
    const rows = chosen.value.map((r) => {
      const p = pick.value[r.id];
      if (p?.split) return { id: r.id, parts: p.split.map((x) => ({ item_id: x.item, amount_cents: toMinor(x.amount) })) };
      return { id: r.id, item_id: p?.item ?? null, run_id: r.kind === "collection" ? r.match_run_id : null };
    });
    adopt(await api.post<Detail>(`/payments/imports/${d.id}/book`, { rows }));
    await loadList();
  });
const remove = (id: number) =>
  run(async () => {
    await api.del(`/payments/imports/${id}`);
    if (open.value?.id === id) open.value = null;
    await loadList();
  });
const failed = (id: number) => open.value?.results?.find((x) => x.entry_id === id && !x.ok)?.error ?? "";
const sample = () => run(() => download("/payments/imports/sample"));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section class="card stack">
      <h2>{{ t("payments.import.title") }}</h2>
      <p class="muted">{{ t("payments.import.hint") }}</p>
      <form class="actions bottom" @submit.prevent="upload">
        <label class="field">
          <span>{{ t("payments.import.file") }}</span>
          <input ref="fileInput" type="file" accept=".xml,.zip,.sta,.mt940,.txt,application/xml,text/xml,text/plain,application/zip" required />
        </label>
        <button type="submit" class="primary" :disabled="busy || !!job">{{ t("payments.import.read") }}</button>
        <button v-if="demo.demo" type="button" :disabled="busy" @click="sample">{{ t("payments.import.sample") }}</button>
      </form>
      <p v-if="job" class="muted" role="status">{{ t("payments.import.reading", [job.done, job.total || "…"]) }}</p>
    </section>

    <section v-if="open" class="card stack">
      <div class="head">
        <h2>{{ open.file_name || t("payments.import.statement") }}</h2>
        <span class="muted small">{{ open.format }} · {{ open.account }}</span>
        <span class="spacer" />
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
      <p v-if="open.status === 'failed'" class="note error">{{ open.error }}</p>
      <table v-else class="list rows">
        <thead>
          <tr>
            <th>{{ t("payments.import.book") }}</th>
            <th>{{ t("payments.date") }}</th>
            <th class="num">{{ t("payments.amount") }}</th>
            <th>{{ t("payments.import.from") }}</th>
            <th>{{ t("payments.import.claim") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in open.rows" :key="r.id" :class="{ booked: r.payment_id, problem: r.problem }">
            <td>
              <input
                v-if="!r.payment_id && !r.problem && r.kind !== 'debit'"
                v-model="pick[r.id]!.book"
                type="checkbox"
                :aria-label="t('payments.import.bookOne', [r.counterparty])"
              />
              <span v-else-if="r.payment_id" class="state paid">{{ t("payments.import.booked") }}</span>
            </td>
            <td>{{ formatDay(r.booked_on, locale) }}</td>
            <td :data-label="t('payments.amount')" class="num" :class="{ out: r.kind === 'return' || r.kind === 'debit' }">
              {{ r.kind === "return" || r.kind === "debit" ? "−" : "" }}{{ money(r.amount_cents, locale, r.currency) }}
            </td>
            <td :data-label="t('payments.import.from')" class="text">
              {{ r.counterparty }}
              <div class="muted small text">{{ r.remittance }}</div>
              <div v-if="r.kind === 'return'" class="small warn">{{ t("payments.import.return", [r.reason, r.charges_cents ? money(r.charges_cents, locale) : "–"]) }}</div>
            </td>
            <td :data-label="t('payments.import.claim')" class="claim-cell">
              <span v-if="r.problem" class="warn small">{{ t(`payments.import.problem.${r.problem}`) }}</span>
              <span v-else-if="r.kind === 'debit'" class="muted small">{{ t("payments.import.notOurs") }}</span>
              <template v-else-if="r.kind === 'collection'">
                <span class="small">{{ t("payments.import.collection", [r.match_label]) }}</span>
                <div v-if="r.difference_cents" class="warn small">{{ t("payments.import.difference", [money(r.difference_cents, locale)]) }}</div>
              </template>
              <template v-else-if="!r.payment_id && pick[r.id]">
                <template v-if="!pick[r.id]!.split">
                  <ClaimSearch
                    v-model="pick[r.id]!.item"
                    :label="t('payments.import.claim')"
                    :initial="r.match_label"
                    :returns="r.kind === 'return'"
                    @picked="(c) => chooseClaim(r, c)"
                  />
                  <div v-if="r.match_how" class="muted small">{{ t(`payments.import.how.${r.match_how}`) }}</div>
                  <button v-if="r.kind === 'credit' && pick[r.id]!.item" type="button" class="link small" @click="startSplit(r)">{{ t("payments.import.split") }}</button>
                </template>
                <div v-else class="split stack">
                  <div v-for="(part, i) in pick[r.id]!.split!" :key="i" class="part">
                    <ClaimSearch v-model="part.item" :label="t('payments.import.claim')" :payer="pick[r.id]!.payer" />
                    <input v-model="part.amount" inputmode="decimal" :aria-label="t('payments.amount')" />
                  </div>
                  <div class="small" :class="{ warn: splitSum(r) !== r.amount_cents }">{{ t("payments.import.splitSum", [money(splitSum(r), locale), money(r.amount_cents, locale)]) }}</div>
                  <button type="button" class="link small" @click="pick[r.id]!.split = null">{{ t("common.cancel") }}</button>
                </div>
              </template>
              <span v-else class="small text">{{ r.match_label }}</span>
              <div v-if="r.kind === 'return' && r.charges_high" class="warn small">{{ t("payments.import.chargesHigh") }}</div>
              <div v-if="failed(r.id)" class="warn small">{{ failed(r.id) }}</div>
              <RouterLink v-if="donatable(r)" class="small donate" :to="{ name: 'donations', params: { tab: 'donations' }, query: { entry: r.id, back: route.fullPath } }">
                {{ t("payments.import.asDonation") }}
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="open.status !== 'failed'" class="actions">
        <button type="button" class="primary" :disabled="busy || !chosen.length" @click="book">{{ t("payments.import.bookChosen", { n: chosen.length }, chosen.length) }}</button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("payments.import.list") }}</h2>
      <p v-if="!imports.length" class="muted">{{ t("payments.import.none") }}</p>
      <table v-else class="list">
        <tbody>
          <tr v-for="x in imports" :key="x.id">
            <td><a href="#" @click.prevent="show(x.id)">{{ x.file_name || t("payments.import.statement") }}</a></td>
            <td class="muted small">{{ formatDay(x.created_at.slice(0, 10), locale) }}</td>
            <td>{{ t(`payments.import.status.${x.status}`) }}</td>
            <td class="small">{{ t("payments.import.counts", [x.booked, x.entries]) }}</td>
            <td><DeleteButton :label="t('common.remove')" :question="t('payments.import.confirmDelete')" :busy="busy" @confirm="remove(x.id)" /></td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.head h2 {
  margin: 0;
}
.spacer {
  flex: 1;
}
.bottom {
  align-items: flex-end;
}
.small {
  font-size: 0.9rem;
}
.warn {
  color: var(--warn);
}
.out {
  color: var(--warn);
}
tr.booked td {
  opacity: 0.75;
}
.rows select,
.rows input {
  max-width: 100%;
  min-width: 0;
}
.text,
.claim-cell {
  overflow-wrap: anywhere;
}
.donate {
  display: inline-block;
  margin-top: 4px;
}
.part {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 6rem;
  gap: 6px;
}
button.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
