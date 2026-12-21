<script setup lang="ts">
// Bank statement import: choose a CAMT (or MT940) file from online banking, it is read in the background, then each
// booking shows the claim it seems to belong to. Sure matches (reference, end-to-end id, the collection of a run) are
// ticked; everything else is a suggestion or left for a choice. Nothing is booked before "Book"; a booking is never
// booked twice, also when the same statement is read again.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { demo } from "../../demo";
import { money } from "../../money";
import type { Claim } from "./payments";
import { periodLabel } from "./payments";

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
  counterparty: string;
  remittance: string;
  reference: string;
  match_item_id: number | null;
  match_run_id: number | null;
  match_how: string;
  match_label: string;
  match_open_cents: number | null;
  suggested: boolean;
  problem: string;
  payment_id: number | null;
}
interface Detail extends Import {
  rows: Row[];
  results?: { entry_id: number; ok: boolean; error: string }[];
}

const { t, locale } = useI18n();
const imports = ref<Import[]>([]);
const open = ref<Detail | null>(null);
const pick = ref<Record<number, { book: boolean; item: number | null }>>({});
const claims = ref<Claim[]>([]);
const job = ref<{ status: string; done: number; total: number } | null>(null);
const { error, busy, run } = useAction();
const fileInput = ref<HTMLInputElement | null>(null);
const day = (iso: string) => formatDay(iso, locale.value);

async function loadList(): Promise<void> {
  imports.value = (await api.get<{ items: Import[] }>("/payments/imports")).items;
}
onMounted(() => run(loadList));

function adopt(d: Detail): void {
  open.value = d;
  const next: Record<number, { book: boolean; item: number | null }> = {};
  for (const r of d.rows) next[r.id] = { book: r.suggested, item: r.match_item_id };
  pick.value = next;
}

async function show(id: number): Promise<void> {
  await run(async () => {
    const [d, all] = await Promise.all([api.get<Detail>(`/payments/imports/${id}`), api.get<{ items: Claim[] }>("/payments/claims", { state: "all", limit: 5000 })]);
    claims.value = all.items;
    adopt(d);
  });
}

// claims a booking may go to: owed ones for money in, collected debits for a return
const choices = (r: Row) =>
  claims.value.filter((c) => (r.kind === "return" ? c.method === "sepa" && ["paid", "expected", "credit"].includes(c.state) : ["open", "part", "returned", "expected"].includes(c.state) || c.item_id === r.match_item_id));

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

const chosen = computed(() => open.value?.rows.filter((r) => pick.value[r.id]?.book && !r.payment_id) ?? []);
const book = () =>
  run(async () => {
    const d = open.value;
    if (!d || !chosen.value.length) return;
    const rows = chosen.value.map((r) => ({ id: r.id, item_id: pick.value[r.id]?.item ?? null, run_id: r.kind === "collection" ? r.match_run_id : null }));
    adopt(await api.post<Detail>(`/payments/imports/${d.id}/book`, { rows }));
    await loadList();
  });
const remove = (id: number) =>
  run(async () => {
    if (!confirm(t("payments.import.confirmDelete"))) return;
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
          <input ref="fileInput" type="file" accept=".xml,.sta,.mt940,.txt,application/xml,text/xml,text/plain" required />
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
            <td :data-label="t('payments.import.from')">
              {{ r.counterparty }}
              <div class="muted small">{{ r.remittance }}</div>
              <div v-if="r.kind === 'return'" class="small warn">{{ t("payments.import.return", [r.reason, r.charges_cents ? money(r.charges_cents, locale) : "–"]) }}</div>
            </td>
            <td :data-label="t('payments.import.claim')">
              <span v-if="r.problem" class="warn small">{{ t(`payments.import.problem.${r.problem}`) }}</span>
              <span v-else-if="r.kind === 'debit'" class="muted small">{{ t("payments.import.notOurs") }}</span>
              <span v-else-if="r.kind === 'collection'" class="small">{{ t("payments.import.collection", [r.match_label]) }}</span>
              <template v-else-if="!r.payment_id">
                <select v-model.number="pick[r.id]!.item" :aria-label="t('payments.import.claim')" @change="pick[r.id]!.book = !!pick[r.id]!.item">
                  <option :value="null">{{ t("payments.import.noClaim") }}</option>
                  <option v-for="c in choices(r)" :key="c.item_id" :value="c.item_id">
                    {{ c.payer_name }} · {{ periodLabel(c, day) }} · {{ money(c.open_cents, locale) }}
                  </option>
                </select>
                <div v-if="r.match_how" class="muted small">{{ t(`payments.import.how.${r.match_how}`) }}</div>
              </template>
              <span v-else class="small">{{ r.match_label }}</span>
              <div v-if="failed(r.id)" class="warn small">{{ failed(r.id) }}</div>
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
            <td><button type="button" class="danger" :disabled="busy" @click="remove(x.id)">{{ t("common.remove") }}</button></td>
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
.rows select {
  max-width: 100%;
}
</style>
