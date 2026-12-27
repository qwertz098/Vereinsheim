<script setup lang="ts">
// Fee runs: a draft for a period, checked here, then made final with the SEPA file for online banking (where the club
// collects by direct debit) and payment requests for everyone else (PDF with a QR code, by e-mail or WhatsApp). A final run is
// never deleted, only cancelled (for instance when the bank refused the file); who joins after the main run of a period
// is collected by a supplementary run. The claims of every run can be downloaded as CSV or XLSX.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { ApiError, api, download, fetchFile, saveFile } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import ReleaseBox from "../../components/ReleaseBox.vue";
import { useAction } from "../../composables";
import { formatDay, proposedCollection, todayIso } from "../../dates";
import { money } from "../../money";
import { isPutOff, loadFeeNotices, putOff } from "../../notices";
import { duration, heldText, isHeld, type Release, type Way } from "../../releases";
import { can } from "../../session";
import type { AmendmentKind } from "../../types";

interface Line {
  key: string;
  member_id: number;
  name: string;
  department: string;
  kind: "person" | "family" | "admission" | "carry" | "claim" | "credit";
  months: number;
  amount_cents: number;
  due_on?: string;
  note?: string;
  // a family fee higher than its members' fees alone (first line of the family): the family fee, the individual sum,
  // and whether the setting family_cap made the individual sum the amount
  family_cents?: number | null;
  individual_cents?: number | null;
  capped?: boolean;
  cap_changed?: boolean;
  resting?: number | null; // how many of the months the membership rested (charged at the lower rate)
  rest_free?: number | null; // how many more it rested and cost nothing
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
  amendment: AmendmentKind[];
}
interface Run {
  id: number;
  period_start: string;
  period_end: string;
  kind: "main" | "supplement" | "extra";
  status: "draft" | "final" | "cancelled";
  collection_date: string | null;
  total_cents: number;
  collectable_cents: number;
  payers: number;
  problems: number;
  cash: number;
  cash_cents: number;
  transfer: number;
  transfer_cents: number;
  currency: string;
  due_on: string | null;
  requests: number;
  changed_debits: number;
  amended: number;
  family_over: number;
  family_capped: number;
  family_free: number;
  auto: boolean;
  has_file: boolean;
  file_cents: number;
  file_count: number;
  downloaded_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
  release: Release | null; // a draft that waits before it is made final, or whose release failed
}
interface RunDetail extends Run {
  items: Item[];
  release_way: Way; // what making it final leads to
  release_minutes: number;
  // cancelled runs of the period whose file was downloaded: if the bank has it, everybody pays twice
  cancelled_files: { run_id: number; collection_date: string | null; downloaded_at: string }[];
}

const { t, locale } = useI18n();
const route = useRoute();
const runs = ref<Run[]>([]);
interface Admission {
  member_id: number;
  name: string;
  department: string;
  due_on: string;
  to_pay_cents: number;
}
const openAdmissions = ref<Admission[]>([]);
const open = ref<RunDetail | null>(null);
const period = ref({ period_months: 6, year_start_month: 1, payment_days: 14, sepa: true, family_cap: false });
interface Overview {
  items: { item_id: number; payer_name: string; amount_cents: number; method: string; emails: string[]; whatsapp: string[]; sent: number; by_hand: number; settled: boolean }[];
  qr: "epc" | "swiss" | "";
  email_ready: boolean;
  may_send: boolean;
  without_email: number;
  not_sent: number;
  whatsapp_mode: "links" | "api";
  whatsapp_ready: boolean;
  by_email: number;
  by_whatsapp: number;
  without_whatsapp: number;
  whatsapp_not_sent: number;
}
type SendWay = "email" | "whatsapp";
interface Job {
  id: number;
  target_id: number;
  status: string;
  done: number;
  total: number;
}
const printJob = ref<Job | null>(null);
const overview = ref<Overview | null>(null);
const sentNote = ref<{ text: string; id: number } | null>(null);
const claimsFormat = ref<"xlsx" | "csv">("xlsx");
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
const collection = ref(proposedCollection(todayIso()));
const dueOn = ref("");
const label = (r: Run) =>
  r.kind === "extra" ? t("fees.runs.extraLabel", [formatDay(r.period_start, locale.value)]) : `${formatDay(r.period_start, locale.value)} – ${formatDay(r.period_end, locale.value)}`;
// carried amounts and further claims (payments): what they are for
function lineText(line: Line): string {
  if (line.kind === "credit") {
    const [from, to] = (line.note ?? "/").split("/");
    return t("fees.runs.creditLine", [formatDay(from, locale.value), formatDay(to, locale.value)]);
  }
  if (line.kind === "carry") {
    const [from, to] = (line.note ?? "/").split("/");
    return t("fees.runs.carryLine", [formatDay(from, locale.value), formatDay(to, locale.value)]);
  }
  const [kind, note] = (line.note ?? "|").split("|");
  return kind === "return_fee" ? t("payments.further.returnFee", [note]) : note || t("payments.further.short");
}
// direct debits that take open amounts of earlier runs along: the payers must be told the amount in time
const carried = computed(() => open.value?.changed_debits ?? 0);
// The run list tells the board which runs still matter: a final run with a file not yet downloaded is the next step.
// drafts Vereinsheim made itself after a period ended: shown on top until the board finalizes or deletes them, or puts
// the notice off until tomorrow ("Later")
const laterTick = ref(0);
const autoDrafts = computed(() => {
  void laterTick.value;
  return runs.value.filter((r) => r.status === "draft" && r.auto && r.period_end < todayIso() && r.id !== open.value?.id && !isHeld(r.release) && !isPutOff(r.id));
});
function later(r: Run): void {
  putOff(r.id);
  laterTick.value++;
}
// what goes into the SEPA file (draft: would go; final: went) and what is to be collected in cash
const debitCents = (r: Run) => (r.status === "draft" ? r.collectable_cents : r.file_cents);
const debitPayers = (r: Run) => (r.status === "draft" ? r.payers - r.problems - r.cash - r.transfer : r.file_count);
// nobody in the draft is collected by direct debit: no collection date, no file (payment requests only)
const noDebit = computed(() => !!open.value && open.value.status === "draft" && debitPayers(open.value) === 0 && open.value.payers > 0);
// who is asked with a payment request after finalizing: everyone not collected by direct debit
const requested = (r: Run) => r.cash + r.transfer + r.problems;
// cancelling asks for the reason; when debits already count as collected, it asks once more in the page
const cancelling = ref<{ reason: string; collected: number; downloaded: string; notAtBank: boolean } | null>(null);
const nextStep = (r: Run) =>
  isHeld(r.release) ? heldText(r.release) : r.status === "draft" ? t("fees.runs.next.check") : r.status === "final" && r.has_file && !r.downloaded_at ? t("fees.runs.next.download") : "";
// "of which direct debit … · transfer … · cash …": only the ways that occur
const listParts = (r: Run) =>
  t("fees.runs.listOf", [
    [
      debitCents(r) ? t("fees.runs.listPart.debit", [money(debitCents(r), locale.value)]) : "",
      r.transfer ? t("fees.runs.listPart.transfer", [money(r.transfer_cents, locale.value)]) : "",
      r.cash ? t("fees.runs.listPart.cash", [money(r.cash_cents, locale.value)]) : "",
    ]
      .filter(Boolean)
      .join(" · "),
  ]);

async function load(): Promise<void> {
  const [list, settings, admissions] = await Promise.all([
    api.get<{ items: Run[] }>("/fees/runs"),
    api.get<{ period_months: number; year_start_month: number; payment_days: number; sepa: boolean; family_cap: boolean }>("/fees/settings"),
    api.get<{ items: Admission[] }>("/fees/admissions", { open: true }),
  ]);
  runs.value = list.items;
  openAdmissions.value = admissions.items;
  void loadFeeNotices().catch(() => undefined);
  period.value = settings;
  if (!newPeriod.value) newPeriod.value = lastPeriodDay.value;
  if (!dueOn.value) dueOn.value = addDays(todayIso(), settings.payment_days);
}

const show = (id: number) =>
  run(async () => {
    open.value = await api.get(`/fees/runs/${id}`);
    cancelling.value = null;
    cappingAsked.value = false;
    overview.value = null;
    sentNote.value = null;
  });

// a period that has not ended: the board decides (who joins later goes into a supplementary run)
const unfinished = ref(""); // the period's last day while the page asks
watch([newPeriod, newKind], () => (unfinished.value = ""));
async function create(anyway = false): Promise<void> {
  const body = { period_start: newPeriod.value, kind: newKind.value, unfinished_ok: anyway };
  unfinished.value = "";
  await run(async () => {
    try {
      open.value = await api.post("/fees/runs", body);
    } catch (err) {
      if (!(err instanceof ApiError && err.code === "period_not_ended")) throw err;
      unfinished.value = err.args[0] ?? "";
      return;
    }
    await load();
  });
}

// Family fees higher than the members' fees alone (decisions 2026-12-21: "Familienbeitrag zur deckelung vorschlagen"):
// the draft proposes the cap; the button asks once in the page, turns the setting on and computes the draft again.
const cappingAsked = ref(false);
const capFamilies = () =>
  run(async () => {
    const r = open.value;
    if (!r) return;
    try {
      await api.patch("/fees/settings", { family_cap: true });
      open.value = await api.post(`/fees/runs/${r.id}/recalculate`);
      cappingAsked.value = false;
    } finally {
      await load(); // the setting may have changed even when computing again failed
    }
  });
// the draft was computed with the other setting: capped while the cap is off now, or over while it is on
const capStale = computed(
  () => !!open.value && open.value.status === "draft" && (period.value.family_cap ? open.value.family_over > 0 : open.value.family_capped > 0),
);

const recalculate = () =>
  run(async () => {
    if (open.value) open.value = await api.post(`/fees/runs/${open.value.id}/recalculate`);
    await load();
  });

// A run that waits for a release or its grace period (releases.ts) is a draft nobody changes
const held = computed(() => isHeld(open.value?.release));
const waits = computed(() => (open.value && open.value.release_way !== "none" ? open.value.release_way : null));
const waitText = computed(() => (waits.value ? t(`releases.run.before.${waits.value}`, [duration(open.value?.release_minutes ?? 0)]) : ""));
const waitDays = computed(() => (waits.value === "delay" || waits.value === "both" ? Math.ceil((open.value?.release_minutes ?? 0) / 1440) : 0));
watch(waitDays, (days) => {
  const first = proposedCollection(addDays(todayIso(), days));
  if (collection.value < first) collection.value = first; // the bank gets the file only after the grace period
});
const releaseQuestion = (r: Release) =>
  t(r.way === "both" ? "releases.run.askBoth" : "releases.run.ask", [formatDay(r.collection_date, locale.value), money(open.value?.collectable_cents ?? 0, locale.value)]);
const approve = () =>
  run(async () => {
    const r = open.value;
    if (r) open.value = await api.post(`/fees/runs/${r.id}/approve`, { release_id: r.release?.id });
    await load();
  });
const withdraw = () =>
  run(async () => {
    if (open.value) open.value = await api.post(`/fees/runs/${open.value.id}/withdraw`);
    await load();
  });
const refresh = () =>
  run(async () => {
    if (open.value) open.value = await api.get(`/fees/runs/${open.value.id}`);
    await load();
  });

const finalizeQuestion = (r: Run) =>
  waits.value
    ? `${t("releases.run.collects", [formatDay(collection.value, locale.value), money(r.collectable_cents, locale.value)])} ${waitText.value}`
    : noDebit.value
    ? t("fees.runs.confirmFinalizeRequests", [money(r.total_cents, locale.value), formatDay(dueOn.value, locale.value)])
    : t("fees.runs.confirmFinalize", [formatDay(collection.value, locale.value), money(r.collectable_cents, locale.value)]);
async function finalize(): Promise<void> {
  const r = open.value;
  if (!r) return;
  const others = requested(r) > 0 ? { due_on: dueOn.value } : {};
  await run(async () => {
    open.value = await api.post(`/fees/runs/${r.id}/finalize`, noDebit.value ? others : { collection_date: collection.value, ...others });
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
    if (!r) return;
    await api.del(`/fees/runs/${r.id}`);
    open.value = null;
    await load();
  });

// cancelling asks for the reason in a small form under the button (no browser prompt)
const cancel = () =>
  run(async () => {
    const r = open.value;
    const reason = cancelling.value?.reason.trim();
    if (!r || !reason) return;
    try {
      open.value = await api.post(`/fees/runs/${r.id}/cancel`, {
        reason, confirm: !!cancelling.value?.collected, not_at_bank: !!cancelling.value?.notAtBank,
      });
    } catch (err) {
      if (err instanceof ApiError && err.code === "run_cancel_collected" && cancelling.value) {
        cancelling.value.collected = Number(err.args[0] ?? 1);
        return;
      }
      if (err instanceof ApiError && err.code === "run_cancel_downloaded" && cancelling.value) {
        cancelling.value.downloaded = err.args[0] ?? "";
        return;
      }
      throw err;
    }
    cancelling.value = null;
    await load();
  });

function downloaded(): void {
  // the server records the first download; show it without waiting for a reload
  setTimeout(() => {
    if (open.value) void show(open.value.id);
    void run(load);
  }, 800);
}

const loadOverview = () =>
  run(async () => {
    if (open.value) overview.value = await api.get<Overview>(`/fees/runs/${open.value.id}/requests/overview`);
  });

// by default only to those not sent one yet; "again" sends to everyone with an address
const reachable = computed(() => (overview.value?.by_email ?? 0));
const reachableWhatsapp = computed(() => (overview.value?.by_whatsapp ?? 0));
// how WhatsApp messages go out: prepared to send from one's own phone, or sent over the club's number
const waKey = computed(() => (overview.value?.whatsapp_mode === "api" ? "whatsappApi" : "whatsappHand"));
async function sendRequests(way: SendWay, again = false): Promise<void> {
  const r = open.value;
  if (!r) return;
  await run(async () => {
    const sent = await api.post<{ message_id: number; emails: number; whatsapp: number }>(`/fees/runs/${r.id}/requests/send`, { way, again });
    const n = way === "email" ? sent.emails : sent.whatsapp;
    sentNote.value = { text: t(way === "email" ? "fees.runs.requests.sent" : `fees.runs.requests.${waKey.value}.sent`, { n }, n), id: sent.message_id };
    overview.value = await api.get<Overview>(`/fees/runs/${r.id}/requests/overview`);
  });
}

// claims and payment requests come in the app's language (download sends it)
const getFile = (path: string, query: Record<string, string> = {}) => run(() => download(path, query));

// all requests as one PDF: made in the background (hundreds of pages take a while), then fetched once
let printTimer: ReturnType<typeof setTimeout> | undefined;
function followPrint(id: number): void {
  clearTimeout(printTimer);
  printTimer = setTimeout(async () => {
    try {
      printJob.value = await api.get<Job>(`/jobs/${id}`);
    } catch (err) {
      error.value = err;
      return;
    }
    if (printJob.value.status === "queued" || printJob.value.status === "running") followPrint(id);
  }, 600);
}
const printAll = () =>
  run(async () => {
    if (!open.value) return;
    printJob.value = await api.post<Job>(`/fees/runs/${open.value.id}/requests/print`);
    followPrint(printJob.value.id);
  });
const savePrint = () =>
  run(async () => {
    if (!printJob.value) return;
    saveFile(await fetchFile(`/fees/request-files/${printJob.value.target_id}`));
    printJob.value = null;
  });

onMounted(async () => {
  await run(load);
  const wanted = Number(route.query.run); // opened from elsewhere (further claims asked for at once)
  if (wanted) await show(wanted);
});
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div v-for="r in autoDrafts" :key="r.id" class="note auto-note">
      <span>{{ t("fees.runs.autoNotice", [label(r)]) }}</span>
      <span class="auto-actions">
        <button type="button" class="primary" :disabled="busy" @click="show(r.id)">{{ t("fees.runs.autoOpen") }}</button>
        <button type="button" @click="later(r)">{{ t("fees.runs.autoLater") }}</button>
      </span>
    </div>
    <form class="card actions new" @submit.prevent="create()">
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
      <button v-if="!unfinished" class="primary" type="submit" :disabled="busy">{{ t("fees.runs.create") }}</button>
      <ConfirmBox v-else :text="t('fees.runs.confirmUnfinished', [formatDay(unfinished, locale)])" :yes="t('fees.runs.create')" :busy="busy" @yes="create(true)" @no="unfinished = ''" />
      <p class="muted hint">{{ t(newKind === "main" ? "fees.runs.createHint" : "fees.runs.supplementHint") }}</p>
    </form>

    <section v-if="open" class="card stack">
      <div class="head">
        <h2>{{ label(open) }}</h2>
        <span v-if="open.kind === 'supplement'" class="state">{{ t("fees.runs.kinds.supplement") }}</span>
        <span v-if="open.kind === 'extra'" class="state">{{ t("fees.runs.kinds.extra") }}</span>
        <span v-if="open.auto" class="state">{{ t("fees.runs.auto") }}</span>
        <span v-if="held && open.release" class="state waiting">{{ heldText(open.release) }}</span>
        <span v-else class="state" :class="open.status">{{ t(`fees.runs.status.${open.status}`) }}</span>
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
      </div>
      <p v-if="open.status === 'draft'" class="parts">
        <span>{{ t("fees.runs.summaryTotal", [money(open.total_cents, locale)]) }}</span>
        <span v-if="debitPayers(open)">{{ t("fees.runs.partDebit", { amount: money(open.collectable_cents, locale), n: debitPayers(open) }, debitPayers(open)) }}</span>
        <span v-if="open.transfer">{{ t("fees.runs.partTransfer", { amount: money(open.transfer_cents, locale), n: open.transfer }, open.transfer) }}</span>
        <span v-if="open.cash">{{ t("fees.runs.partCash", { amount: money(open.cash_cents, locale), n: open.cash }, open.cash) }}</span>
        <strong v-if="open.problems" class="warn">{{ t("fees.runs.problems", [open.problems]) }}</strong>
      </p>
      <p v-else class="parts">
        <span v-if="open.has_file">{{ t("fees.runs.fileSummary", [money(open.file_cents, locale), open.file_count, formatDay(open.collection_date, locale)]) }}</span>
        <span v-else>{{ t("fees.runs.noFile") }}</span>
        <span v-if="open.transfer">{{ t("fees.runs.partTransfer", { amount: money(open.transfer_cents, locale), n: open.transfer }, open.transfer) }}</span>
        <span v-if="open.cash">{{ t("fees.runs.partCash", { amount: money(open.cash_cents, locale), n: open.cash }, open.cash) }}</span>
        <strong v-if="open.problems" class="warn">{{ t("fees.runs.problemsOutside", [open.problems]) }}</strong>
      </p>
      <ReleaseBox
        v-if="held && open.release"
        :release="open.release"
        what="run"
        :may="can('fees')"
        :question="releaseQuestion(open.release)"
        :busy="busy"
        @approve="approve"
        @withdraw="withdraw"
        @refresh="refresh"
      />
      <p v-if="held && open.release?.collection_date">{{ t("releases.run.collects", [formatDay(open.release.collection_date, locale), money(open.collectable_cents, locale)]) }}</p>
      <p v-if="open.release?.state === 'failed'" class="note error" role="alert" data-test="release-failed">{{ t("releases.run.failed", [open.release.error]) }}</p>
      <p v-for="x in open.cancelled_files" :key="x.run_id" class="note warn" data-test="cancelled-file">
        {{ t("fees.runs.cancelledFile", [formatDay(x.downloaded_at.slice(0, 10), locale), formatDay(x.collection_date, locale)]) }}
      </p>
      <p v-if="open.auto && open.status === 'draft' && !held" class="muted">{{ t("fees.runs.autoHint") }}</p>
      <div v-if="capStale && !held" class="note warn family-cap" data-test="family-cap-stale">
        <span>{{ t(period.family_cap ? "fees.runs.familyCapStale" : "fees.runs.familyCapStaleOff") }}</span>
        <span class="actions"><button type="button" :disabled="busy" @click="recalculate">{{ t("fees.runs.recalculate") }}</button></span>
      </div>
      <div v-else-if="open.status === 'draft' && open.family_over && can('fees') && !held" class="note warn family-cap" data-test="family-cap">
        <span>{{ t("fees.runs.familyOverNotice", { n: open.family_over }, open.family_over) }}</span>
        <span v-if="!cappingAsked" class="actions">
          <button type="button" :disabled="busy" @click="cappingAsked = true">{{ t("fees.runs.familyCapButton") }}</button>
        </span>
        <ConfirmBox v-else :text="t('fees.runs.familyCapConfirm')" :yes="t('fees.runs.familyCapYes')" :busy="busy" @yes="capFamilies" @no="cappingAsked = false" />
      </div>
      <p v-if="open.status === 'draft' && open.family_free" class="note" data-test="family-free">
        {{ t("fees.runs.familyFree", { n: open.family_free }, open.family_free) }}
      </p>
      <p v-if="carried && open.status === 'draft'" class="note warn">{{ t("fees.runs.carryNotice", { n: carried }, carried) }}</p>
      <p v-if="open.amended && open.status !== 'cancelled'" class="note" data-test="amended">{{ t(open.status === "draft" ? "fees.runs.amendedDraft" : "fees.runs.amended", { n: open.amended }, open.amended) }}</p>
      <p v-if="open.status === 'cancelled'" class="note">{{ t("fees.runs.cancelledBecause", [open.cancel_reason]) }}</p>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("fees.runs.payer") }}</th>
            <th>{{ t("fees.runs.for") }}</th>
            <th class="num">{{ t("fees.rates.amount") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in open.items" :key="item.id" :class="{ problem: item.problem && !['cash', 'transfer'].includes(item.problem) }">
            <td>
              <RouterLink v-if="item.payer_member_id" :to="{ name: 'member', params: { id: item.payer_member_id } }">{{ item.payer_name }}</RouterLink>
              <span v-else>{{ item.payer_name || t("fees.runs.deletedPerson") }}</span>
              <span v-if="item.family_id" class="muted small"> · {{ t("fees.runs.familyPayer") }}</span>
              <div v-if="item.iban_hint" class="muted small">{{ item.iban_hint }}</div>
              <div v-if="item.amendment.length && open.status !== 'cancelled'" class="muted small" data-test="item-amendment">{{ t("fees.runs.amendment", { what: item.amendment.map((k) => t(`fees.amendment.${k}`)).join(", ") }) }}</div>
              <div v-if="item.problem" class="small" :class="['cash', 'transfer'].includes(item.problem) ? 'muted' : 'warn'">
                {{ t(`fees.runs.problem.${item.problem === "cash" && !period.sepa ? "cashNoSepa" : item.problem}`) }}
              </div>
              <button
                v-if="open.status === 'final' && !item.end_to_end_id && item.payer_member_id"
                type="button"
                class="link small"
                @click="getFile(`/fees/runs/${open.id}/requests/${item.id}`)"
              >{{ t("fees.runs.requests.one") }}</button>
            </td>
            <td :data-label="t('fees.runs.for')">
              <div v-for="(line, i) in item.lines" :key="i" class="small line">
                <span>
                  <template v-if="line.kind === 'admission'">{{ line.name || t("fees.runs.deletedPerson") }} · {{ t("fees.rates.kinds.admission") }} {{ line.department || t("fees.runs.club") }}</template>
                  <template v-else-if="line.kind === 'carry' || line.kind === 'claim' || line.kind === 'credit'">{{ line.name || t("fees.runs.deletedPerson") }} · {{ lineText(line) }}</template>
                  <template v-else>{{ line.name || t("fees.runs.deletedPerson") }} · {{ line.department || t("fees.rates.base") }}</template>
                  <span v-if="line.kind === 'family'" class="muted"> ({{ t("fees.rates.kinds.family") }})</span>
                  <span v-if="line.months" class="muted"> · {{ t("fees.runs.months", [line.months], line.months) }}<template v-if="line.resting">, {{ t("fees.runs.resting", [line.resting]) }}</template><template v-if="line.rest_free">, {{ t("fees.runs.restFree", [line.rest_free]) }}</template></span>
                </span>
                <span v-if="line.amount_cents" class="num muted">{{ money(line.amount_cents, locale) }}</span>
                <span v-if="line.capped && line.family_cents != null" class="muted family-note">{{ t("fees.runs.familyCapped", [money(line.family_cents, locale)]) }}</span>
                <span v-else-if="line.individual_cents != null && line.family_cents != null && open.status === 'draft'" class="warn family-note">{{
                  t("fees.runs.familyOver", [money(line.family_cents, locale), money(line.individual_cents, locale)])
                }}</span>
              </div>
            </td>
            <td :data-label="t('fees.rates.amount')" class="num">{{ money(item.amount_cents, locale) }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="open.status === 'draft' && !held" class="actions finish">
        <button type="button" :disabled="busy" @click="recalculate">{{ t("fees.runs.recalculate") }}</button>
        <label v-if="!noDebit" class="field">
          <span>{{ t("fees.runs.collectionDate") }}</span>
          <input v-model="collection" type="date" :min="addDays(todayIso(), waitDays + 1)" required />
        </label>
        <label v-if="requested(open) > 0" class="field">
          <span>{{ t("fees.runs.dueOn") }}</span>
          <input v-model="dueOn" type="date" :min="todayIso()" required />
        </label>
        <DeleteButton :key="open.id" :label="t(waits ? `releases.run.submit.${waits}` : noDebit ? 'fees.runs.finalizeRequests' : 'fees.runs.finalize')" :question="finalizeQuestion(open)" tone="primary" :busy="busy" @confirm="finalize" />
      </div>
      <p v-if="waits && !held" class="muted small" data-test="waits">{{ waitText }}</p>
      <p v-if="open.status === 'draft' && !held" class="muted small">{{ t(noDebit ? "fees.runs.finalizeRequestsHint" : "fees.runs.collectionHint") }}</p>
      <div v-else-if="open.status !== 'draft'" class="actions">
        <a v-if="open.has_file && open.status === 'final'" class="button primary" :href="`/api/v1/fees/runs/${open.id}/file`" @click="downloaded">{{ t("fees.runs.download") }}</a>
        <span v-if="open.downloaded_at" class="muted">{{ t("fees.runs.downloadedAt", [formatDay(open.downloaded_at.slice(0, 10), locale)]) }}</span>
      </div>
      <p v-if="open.status === 'final' && open.has_file" class="muted">{{ t("fees.runs.uploadHint") }}</p>
      <p v-if="open.status === 'final' && open.changed_debits" class="note">
        {{ t("fees.runs.prenoticed", { n: open.changed_debits }, open.changed_debits) }}
        <button type="button" class="link" :disabled="busy" @click="getFile(`/fees/runs/${open.id}/prenotices`)">{{ t("fees.runs.prenoticePdf") }}</button>
      </p>
      <div class="actions claims">
        <label class="field">
          <span>{{ t("fees.runs.claims") }}</span>
          <select v-model="claimsFormat">
            <option value="xlsx">Excel (XLSX)</option>
            <option value="csv">CSV</option>
          </select>
        </label>
        <button type="button" :disabled="busy" @click="getFile(`/fees/runs/${open.id}/claims`, { format: claimsFormat })">{{ t("fees.runs.claimsDownload") }}</button>
      </div>
      <section v-if="open.status === 'final' && open.requests" class="inline-box stack">
        <h3>{{ t("fees.runs.requests.title", { n: open.requests }, open.requests) }}</h3>
        <p class="muted small">
          {{ t(period.sepa ? "fees.runs.requests.hint" : "fees.runs.requests.hintNoSepa", [formatDay(open.due_on, locale)]) }}
        </p>
        <div class="actions">
          <button v-if="!printJob" type="button" class="primary" :disabled="busy" @click="printAll">{{ t("fees.runs.requests.pdf") }}</button>
          <span v-else-if="printJob.status === 'queued' || printJob.status === 'running'" class="muted" role="status">
            {{ t("fees.runs.requests.making", [printJob.done, printJob.total]) }}
          </span>
          <button v-else-if="printJob.status === 'done'" type="button" class="primary" :disabled="busy" @click="savePrint">{{ t("fees.runs.requests.save") }}</button>
          <button type="button" :disabled="busy" @click="loadOverview">{{ t("fees.runs.requests.byEmail") }}</button>
        </div>
        <template v-if="overview">
          <p class="muted small">{{ t(`fees.runs.requests.qr.${overview.qr || "none"}`) }}</p>
          <p v-if="!overview.email_ready" class="note">{{ t("fees.runs.requests.noEmail") }}</p>
          <ul class="small recipients">
            <li v-for="x in overview.items" :key="x.item_id">
              {{ x.payer_name }} · {{ money(x.amount_cents, locale) }} ·
              <span v-if="x.settled" class="muted">{{ t("fees.runs.requests.settled") }}</span>
              <span v-else-if="x.emails.length">{{ x.emails.join(", ") }}</span>
              <span v-else class="warn">{{ t(x.whatsapp.length ? "fees.runs.requests.onlyWhatsapp" : "fees.runs.requests.withoutEmail") }}</span>
              <span v-if="x.whatsapp.length && !x.settled" class="num"> · WhatsApp {{ x.whatsapp.join(", ") }}</span>
              <span v-if="x.sent" class="muted"> · {{ t(x.by_hand === x.sent ? "fees.runs.requests.byHand" : "fees.runs.requests.alreadySent") }}</span>
            </li>
          </ul>
          <div class="actions">
            <DeleteButton
              v-if="overview.may_send"
              :label="t('fees.runs.requests.send', { n: overview.not_sent }, overview.not_sent)"
              :question="t('fees.runs.requests.confirmSend', { n: overview.not_sent }, overview.not_sent)"
              tone="primary"
              :busy="busy || !overview.email_ready || !overview.not_sent"
              @confirm="sendRequests('email')"
            />
            <DeleteButton
              v-if="overview.may_send && overview.not_sent < reachable"
              :label="t('fees.runs.requests.sendAgain')"
              :question="t('fees.runs.requests.confirmSendAgain', { n: reachable }, reachable)"
              tone=""
              :busy="busy || !overview.email_ready"
              @confirm="sendRequests('email', true)"
            />
          </div>
          <p v-if="overview.may_send && !overview.whatsapp_ready && overview.whatsapp_mode === 'api'" class="note">{{ t("fees.runs.requests.noWhatsapp") }}</p>
          <div v-if="overview.whatsapp_ready || !overview.may_send" class="actions" data-test="requests-whatsapp">
            <DeleteButton
              v-if="overview.may_send"
              :label="t(`fees.runs.requests.${waKey}.send`, { n: overview.whatsapp_not_sent }, overview.whatsapp_not_sent)"
              :question="t(`fees.runs.requests.${waKey}.confirm`, { n: overview.whatsapp_not_sent }, overview.whatsapp_not_sent)"
              tone=""
              :busy="busy || !overview.whatsapp_not_sent"
              @confirm="sendRequests('whatsapp')"
            />
            <DeleteButton
              v-if="overview.may_send && overview.whatsapp_not_sent < reachableWhatsapp"
              :label="t(`fees.runs.requests.${waKey}.again`)"
              :question="t(`fees.runs.requests.${waKey}.confirmAgain`, { n: reachableWhatsapp }, reachableWhatsapp)"
              tone=""
              :busy="busy"
              @confirm="sendRequests('whatsapp', true)"
            />
            <span v-if="!overview.may_send" class="muted small">{{ t("fees.runs.requests.noRight") }}</span>
          </div>
        </template>
        <p v-if="sentNote" class="note ok">{{ sentNote.text }} <RouterLink :to="{ name: 'message', params: { id: sentNote.id } }">{{ t("fees.runs.requests.follow") }}</RouterLink></p>
      </section>
      <div class="actions">
        <DeleteButton :key="open.id" v-if="open.status === 'draft' && !held" :label="t('fees.runs.delete')" :question="t('fees.runs.confirmDelete')" :busy="busy" @confirm="remove" />
        <button v-if="open.status === 'final' && !cancelling" type="button" class="danger" :disabled="busy" @click="cancelling = { reason: '', collected: 0, downloaded: '', notAtBank: false }">{{ t("fees.runs.cancel") }}</button>
      </div>
      <form v-if="open.status === 'final' && cancelling" class="inline-box stack" @submit.prevent="cancel">
        <label class="field">
          <span>{{ t("fees.runs.cancelReason") }}</span>
          <input v-model="cancelling.reason" maxlength="500" required />
        </label>
        <p class="muted small">{{ t("fees.runs.cancelHint") }}</p>
        <div v-if="cancelling.downloaded" class="note warn stack" data-test="cancel-downloaded">
          <span>{{ t("fees.runs.cancelDownloaded", [formatDay(cancelling.downloaded, locale)]) }}</span>
          <label class="check"><input v-model="cancelling.notAtBank" type="checkbox" required /> {{ t("fees.runs.cancelNotAtBank") }}</label>
        </div>
        <p v-if="cancelling.collected" class="note warn">{{ t("fees.runs.cancelCollected", { n: cancelling.collected }, cancelling.collected) }}</p>
        <div class="actions">
          <button type="submit" class="danger" :disabled="busy || !cancelling.reason.trim()">{{ t("fees.runs.cancelConfirm") }}</button>
          <button type="button" @click="cancelling = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
    </section>

    <section v-if="openAdmissions.length" class="card stack">
      <h2>{{ t("fees.runs.openAdmissions") }}</h2>
      <p class="muted">{{ t("fees.runs.openAdmissionsHint") }}</p>
      <table class="list">
        <tbody>
          <tr v-for="a in openAdmissions" :key="`${a.member_id}-${a.department}-${a.due_on}`">
            <td><RouterLink :to="{ name: 'member', params: { id: a.member_id } }">{{ a.name }}</RouterLink></td>
            <td>{{ a.department || t("fees.runs.club") }}</td>
            <td class="nowrap">{{ formatDay(a.due_on, locale) }}</td>
            <td class="num">{{ money(a.to_pay_cents, locale) }}</td>
          </tr>
        </tbody>
      </table>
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
              <span v-if="r.kind === 'extra'" class="muted small"> · {{ t("fees.runs.kinds.extra") }}</span>
              <span v-if="r.auto" class="muted small"> · {{ t("fees.runs.auto") }}</span>
            </td>
            <td><span class="state" :class="isHeld(r.release) ? 'waiting' : r.status">{{ t(`fees.runs.status.${r.status}`) }}</span></td>
            <td class="num">
              {{ money(r.total_cents, locale) }}
              <div v-if="r.cash || r.transfer" class="muted small">{{ listParts(r) }}</div>
            </td>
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
.next {
  margin-left: 8px;
}
.line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  justify-content: space-between;
  gap: 0 12px;
}
.family-note {
  grid-column: 1 / -1;
}
.family-cap {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
.family-cap .actions {
  margin-top: 0;
}
.list td:not(:last-child) {
  overflow-wrap: anywhere; /* a long name without spaces wraps at 390 px */
}
tr.problem td {
  background: color-mix(in srgb, var(--warn) 8%, transparent);
}
.finish {
  align-items: flex-end;
}
.finish button {
  max-width: 100%;
  white-space: normal;
}
.parts > * + * {
  margin-left: 0.35em;
}
.auto-actions {
  display: flex;
  gap: 8px;
}
.claims {
  align-items: flex-end;
}
.recipients {
  margin: 0;
  padding-left: 1.2em;
}
.inline-box button {
  max-width: 100%;
  white-space: normal;
}
.auto-note {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
}
</style>
