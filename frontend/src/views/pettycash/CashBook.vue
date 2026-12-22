<script setup lang="ts">
// The cash book of one box, made for the phone: book income or an expense with a photo of the receipt, see the
// running balance, correct by reversal, move cash to another box or the bank, count the cash. Nothing is deleted
// and what an entry booked never changes (decisions 2026-12-21); the server says what is fixed.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { can } from "../../session";
import { look } from "../../theme";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money as shownMoney, toMinor } from "../../money";
import { photoForUpload, readDataUrl } from "../../site/resize";
import FileButton from "./FileButton.vue";
import type { Box, BoxList, Category, Direction, Entry, EntryList, PettyCashSettings } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();

const boxes = ref<Box[]>([]);
const loaded = ref(false);
const categories = ref<Category[]>([]);
const maxMb = ref(10);
const book = ref<EntryList | null>(null);
const boxId = computed<number | null>(() => {
  const asked = Number(route.query.box);
  return boxes.value.find((b) => b.id === asked)?.id ?? boxes.value[0]?.id ?? null;
});
const current = computed(() => boxes.value.find((b) => b.id === boxId.value) ?? null);
const now = todayIso();
const year = ref(Number(now.slice(0, 4)));
const month = ref(Number(now.slice(5, 7))); // 0: the whole year
const years = computed(() => {
  const first = Number((current.value?.opening_on ?? now).slice(0, 4));
  const last = Number(now.slice(0, 4));
  return Array.from({ length: Math.max(1, last - first + 1) }, (_, i) => last - i);
});
const monthName = (m: number) => new Intl.DateTimeFormat(locale.value, { month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2000, m - 1, 1)));
const money = (minor: number) => shownMoney(minor, locale.value);

async function loadBoxes(): Promise<void> {
  const [list, cats, settings] = await Promise.all([
    api.get<BoxList>("/pettycash/boxes"),
    api.get<{ items: Category[] }>("/pettycash/categories"),
    api.get<PettyCashSettings>("/pettycash/settings"),
  ]);
  boxes.value = list.items;
  categories.value = cats.items;
  maxMb.value = settings.max_receipt_mb;
  loaded.value = true;
}

async function loadBook(): Promise<void> {
  if (boxId.value === null) {
    book.value = null;
    return;
  }
  book.value = await api.get<EntryList>(`/pettycash/boxes/${boxId.value}/entries`, { year: year.value, month: month.value || undefined });
  const fresh = book.value.box;
  boxes.value = boxes.value.map((b) => (b.id === fresh.id ? fresh : b));
}
const reload = () => run(loadBook);

function chooseBox(id: number): void {
  void router.replace({ query: { ...route.query, box: String(id) } });
}
watch([boxId, year, month], () => void reload());
onMounted(() => run(async () => {
  await loadBoxes();
  await loadBook();
}));

// --- a new entry ---
const direction = ref<Direction>("out");
const amount = ref("");
const text = ref("");
const categoryId = ref<number | null>(null);
const day = ref(now);
const receipt = ref<{ data: string; name: string } | null>(null);
const receiptProblem = ref("");
const fileInput = ref<HTMLInputElement | null>(null);
const offered = computed(() => categories.value.filter((c) => c.active && (c.kind === "both" || (c.kind === "income") === (direction.value === "in"))));
watch(direction, () => {
  if (!offered.value.some((c) => c.id === categoryId.value)) categoryId.value = null;
});
const amountMinor = computed(() => toMinor(amount.value));
const canBook = computed(() => !!current.value && !current.value.closed_on && !!amountMinor.value && !!text.value.trim());

let picks = 0; // a large photo takes a moment; one chosen after it wins
async function pickReceipt(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file) return;
  const pick = ++picks;
  receiptProblem.value = "";
  if (file.size > maxMb.value * 1024 * 1024 && !file.type.startsWith("image/")) {
    receiptProblem.value = t("pettycash.book.receiptTooLarge", [maxMb.value]);
    return;
  }
  // photos are made smaller before upload (the server makes them anew anyway); PDFs go as they are
  const data = file.type.startsWith("image/") ? await photoForUpload(file) : await readDataUrl(file);
  if (pick !== picks) return;
  forgetReading();
  const picked = { data, name: file.name };
  receipt.value = picked;
  if (can("receipts.read") && !readingOff.value) await readReceipt(picked);
}

// Where the club uses Docs, it reads the receipt: day and amount are filled in as suggestions, only into fields nobody
// touched, and only while they still belong to this receipt. Booking never waits for it.
let readings = 0;
const readingOff = ref(false); // switched off since this page was loaded
const dayTouched = ref(false);
const reading = ref(false);
const readNote = ref("");
const suggested = ref<{ amount?: string; day?: string; dayBefore?: string }>({});
async function readReceipt(picked: { data: string; name: string }): Promise<void> {
  if (!current.value) return;
  const box = current.value.id;
  const asked = ++readings;
  const mine = () => asked === readings;
  reading.value = true;
  try {
    const found = await api.post<{ day: string | null; amount: number | null }>("/pettycash/receipts/read", { box_id: box, receipt: picked.data, receipt_name: picked.name });
    if (!mine()) return;
    const names: string[] = [];
    if (found.amount !== null && !amount.value.trim()) {
      amount.value = suggested.value.amount = fromMinor(found.amount);
      names.push(t("pettycash.amount"));
    }
    if (found.day && !dayTouched.value) {
      suggested.value.dayBefore = day.value;
      day.value = suggested.value.day = found.day;
      names.push(t("pettycash.day"));
    }
    if (names.length) readNote.value = t("pettycash.book.readFound", [names.join(", ")]);
    else if (found.amount === null && !found.day) readNote.value = t("pettycash.book.readNothing");
  } catch (err) {
    if (!mine()) return;
    const code = err instanceof ApiError ? err.code : "";
    if (code === "docs_read_off") readingOff.value = true;
    else if (code === "pc_bad_receipt" || code.startsWith("pc_receipt_")) receiptProblem.value = (err as ApiError).message; // booking would say the same
    else readNote.value = t("pettycash.book.readFailed");
  } finally {
    if (mine()) reading.value = false;
  }
}
/** The receipt goes: what was read from it goes too, unless somebody changed it. */
function forgetReading(): void {
  readings++; // an answer still on its way is dropped
  if (suggested.value.amount !== undefined && amount.value === suggested.value.amount) amount.value = "";
  if (suggested.value.day !== undefined && day.value === suggested.value.day) day.value = suggested.value.dayBefore ?? todayIso();
  suggested.value = {};
  readNote.value = "";
  reading.value = false;
}
function dropReceipt(): void {
  picks++;
  receiptProblem.value = "";
  forgetReading();
  receipt.value = null;
  if (fileInput.value) fileInput.value.value = "";
}

const bookEntry = () =>
  run(async () => {
    if (!current.value || !amountMinor.value) return;
    await api.post<Entry>("/pettycash/entries", {
      box_id: current.value.id,
      day: day.value,
      direction: direction.value,
      amount: amountMinor.value,
      text: text.value,
      category_id: categoryId.value,
      ...(receipt.value ? { receipt: receipt.value.data, receipt_name: receipt.value.name } : {}),
    });
    amount.value = "";
    text.value = "";
    dropReceipt();
    dayTouched.value = false; // the next receipt may have another day
    await loadBook();
  });

// --- transfer, bank, count ---
type Panel = "transfer" | "bank" | "count";
const panel = ref<Panel | null>(null);
const otherBoxes = computed(() => boxes.value.filter((b) => b.id !== boxId.value && !b.closed_on));
const move = ref({ to: null as number | null, amount: "", text: "", day: now, bankDirection: "out" as Direction });
const count = ref({ counted: "", counted_by: "", note: "", day: now });
const countMinor = computed(() => toMinor(count.value.counted));
const countDiff = computed(() => (countMinor.value === null || !current.value ? null : countMinor.value - current.value.balance));
function open(which: Panel): void {
  panel.value = panel.value === which ? null : which;
  move.value = { to: otherBoxes.value[0]?.id ?? null, amount: "", text: "", day: todayIso(), bankDirection: "out" };
  count.value = { counted: "", counted_by: "", note: "", day: todayIso() };
}
const transfer = () =>
  run(async () => {
    const minor = toMinor(move.value.amount);
    if (!current.value || !minor || !move.value.to) return;
    await api.post("/pettycash/transfers", { from_box_id: current.value.id, to_box_id: move.value.to, amount: minor, text: move.value.text, day: move.value.day });
    panel.value = null;
    await loadBoxes();
    await loadBook();
  });
const bank = () =>
  run(async () => {
    const minor = toMinor(move.value.amount);
    if (!current.value || !minor) return;
    const fallback = t(move.value.bankDirection === "out" ? "pettycash.book.bankOutText" : "pettycash.book.bankInText");
    await api.post("/pettycash/entries", { box_id: current.value.id, kind: "bank", direction: move.value.bankDirection, amount: minor, text: move.value.text.trim() || fallback, day: move.value.day });
    panel.value = null;
    await loadBook();
  });
const countCash = () =>
  run(async () => {
    if (!current.value || countMinor.value === null) return;
    await api.post(`/pettycash/boxes/${current.value.id}/count`, { counted: countMinor.value, counted_by: count.value.counted_by, note: count.value.note, day: count.value.day });
    panel.value = null;
    await loadBook();
  });

// --- per entry: change, reverse, add a receipt ---
const selected = ref<number | null>(null); // the entry whose actions are shown (tap the entry)
const editing = ref<{ id: number; text: string; category_id: number | null } | null>(null);
const reversing = ref<{ id: number; reason: string } | null>(null);
function startEdit(e: Entry): void {
  reversing.value = null;
  editing.value = { id: e.id, text: e.text, category_id: e.category_id };
}
const saveEdit = () =>
  run(async () => {
    const edit = editing.value;
    if (!edit) return;
    await api.patch(`/pettycash/entries/${edit.id}`, { text: edit.text, category_id: edit.category_id });
    editing.value = null;
    await loadBook();
  });
const reverse = () =>
  run(async () => {
    const r = reversing.value;
    if (!r) return;
    await api.post(`/pettycash/entries/${r.id}/reverse`, { reason: r.reason });
    reversing.value = null;
    await loadBook();
  });
async function laterReceipt(e: Entry, event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file) return;
  const data = file.type.startsWith("image/") ? await photoForUpload(file) : await readDataUrl(file);
  await run(async () => {
    await api.patch(`/pettycash/entries/${e.id}`, { receipt: data, receipt_name: file.name });
    await loadBook();
  });
}
const categoriesFor = (e: Entry) => categories.value.filter((c) => (c.active || c.id === e.category_id) && (c.kind === "both" || (c.kind === "income") === (e.direction === "in")));
const kindLabel = (e: Entry) => (e.kind === "booking" ? e.category || t("pettycash.book.noCategory") : t(`pettycash.kinds.${e.kind}`));
const items = computed(() => (book.value?.items ?? []).toReversed()); // newest on top
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="loaded && !boxes.length" class="note">{{ t("pettycash.book.noBoxes") }}</p>

    <section v-if="current" class="card head">
      <label v-if="boxes.length > 1" class="field narrow">
        <span>{{ t("pettycash.box") }}</span>
        <select :value="boxId" @change="chooseBox(Number(($event.target as HTMLSelectElement).value))">
          <option v-for="b in boxes" :key="b.id" :value="b.id">{{ b.name }}</option>
        </select>
      </label>
      <h2 v-else>{{ current.name }}</h2>
      <p class="balance">
        <span class="muted">{{ t("pettycash.balance") }}</span>
        <strong class="num" :class="{ negative: current.balance < 0 }" data-testid="balance">{{ money(current.balance) }}</strong>
      </p>
      <p class="muted small">
        <template v-if="current.keepers.length">{{ t("pettycash.keptBy", [current.keepers.map((k) => k.name).join(", ")]) }}</template>
        <template v-if="current.last_count"> · {{ t("pettycash.book.lastCount", [formatDay(current.last_count.day, locale)]) }}</template>
      </p>
      <p v-if="current.closed_on" class="note warn">{{ t("pettycash.closedOn", [formatDay(current.closed_on, locale)]) }}</p>
    </section>

    <form v-if="current && !current.closed_on" class="card stack entry" @submit.prevent="bookEntry">
      <div class="switch" role="group" :aria-label="t('pettycash.book.direction')">
        <button type="button" :class="{ on: direction === 'out' }" :aria-pressed="direction === 'out'" @click="direction = 'out'">{{ t("pettycash.expense") }}</button>
        <button type="button" :class="{ on: direction === 'in' }" :aria-pressed="direction === 'in'" @click="direction = 'in'">{{ t("pettycash.income") }}</button>
      </div>
      <div class="fields">
        <label class="field">
          <span>{{ t("pettycash.amount") }} ({{ look.currency }})</span>
          <input v-model="amount" inputmode="decimal" autocomplete="off" required :aria-invalid="amount !== '' && amountMinor === null" />
        </label>
        <label class="field">
          <span>{{ t("pettycash.text") }}</span>
          <input v-model="text" maxlength="200" required :placeholder="t('pettycash.book.textHint')" />
        </label>
        <label class="field">
          <span>{{ t("pettycash.category") }}</span>
          <select v-model="categoryId">
            <option :value="null">{{ t("pettycash.book.noCategory") }}</option>
            <option v-for="c in offered" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("pettycash.day") }}</span>
          <input v-model="day" type="date" :max="now" required @input="dayTouched = true" />
        </label>
      </div>
      <div class="receipt">
        <label class="button">
          {{ receipt ? t("pettycash.book.otherReceipt") : t("pettycash.book.addReceipt") }}
          <input ref="fileInput" class="sr-only" type="file" accept="image/*,application/pdf" @change="pickReceipt" />
        </label>
        <span v-if="receipt" class="muted small">{{ receipt.name }} <button type="button" class="link" @click="dropReceipt">{{ t("common.remove") }}</button></span>
        <span v-else class="muted small">{{ t("pettycash.book.receiptHint") }}</span>
      </div>
      <p v-if="reading || readNote" class="muted small" role="status" data-testid="reading">{{ reading ? t("pettycash.book.reading") : readNote }}</p>
      <p v-if="receiptProblem" class="note error">{{ receiptProblem }}</p>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy || !canBook">{{ t(direction === "in" ? "pettycash.book.bookIncome" : "pettycash.book.bookExpense") }}</button>
      </div>
    </form>

    <div v-if="current && !current.closed_on" class="actions">
      <button type="button" :aria-expanded="panel === 'transfer'" :disabled="!otherBoxes.length" @click="open('transfer')">{{ t("pettycash.book.transfer") }}</button>
      <button type="button" :aria-expanded="panel === 'bank'" @click="open('bank')">{{ t("pettycash.book.bank") }}</button>
      <button type="button" :aria-expanded="panel === 'count'" @click="open('count')">{{ t("pettycash.book.count") }}</button>
    </div>

    <form v-if="panel === 'transfer'" v-reveal class="card stack" @submit.prevent="transfer">
      <h2>{{ t("pettycash.book.transfer") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("pettycash.book.toBox") }}</span>
          <select v-model="move.to" required>
            <option v-for="b in otherBoxes" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("pettycash.amount") }}</span><input v-model="move.amount" inputmode="decimal" required /></label>
        <label class="field"><span>{{ t("pettycash.text") }}</span><input v-model="move.text" maxlength="200" /></label>
        <label class="field"><span>{{ t("pettycash.day") }}</span><input v-model="move.day" type="date" :max="now" required /></label>
      </div>
      <div class="actions"><button type="submit" class="primary" :disabled="busy || !toMinor(move.amount)">{{ t("pettycash.book.transferDo") }}</button></div>
    </form>

    <form v-if="panel === 'bank'" v-reveal class="card stack" @submit.prevent="bank">
      <h2>{{ t("pettycash.book.bank") }}</h2>
      <div class="switch" role="group" :aria-label="t('pettycash.book.bank')">
        <button type="button" :class="{ on: move.bankDirection === 'out' }" :aria-pressed="move.bankDirection === 'out'" @click="move.bankDirection = 'out'">{{ t("pettycash.book.toBank") }}</button>
        <button type="button" :class="{ on: move.bankDirection === 'in' }" :aria-pressed="move.bankDirection === 'in'" @click="move.bankDirection = 'in'">{{ t("pettycash.book.fromBank") }}</button>
      </div>
      <div class="fields">
        <label class="field"><span>{{ t("pettycash.amount") }}</span><input v-model="move.amount" inputmode="decimal" required /></label>
        <label class="field"><span>{{ t("pettycash.text") }}</span><input v-model="move.text" maxlength="200" :placeholder="t(move.bankDirection === 'out' ? 'pettycash.book.bankOutText' : 'pettycash.book.bankInText')" /></label>
        <label class="field"><span>{{ t("pettycash.day") }}</span><input v-model="move.day" type="date" :max="now" required /></label>
      </div>
      <div class="actions"><button type="submit" class="primary" :disabled="busy || !toMinor(move.amount)">{{ t("pettycash.book.bankDo") }}</button></div>
    </form>

    <form v-if="panel === 'count'" v-reveal class="card stack" @submit.prevent="countCash">
      <h2>{{ t("pettycash.book.count") }}</h2>
      <p class="muted">{{ t("pettycash.book.countHint") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("pettycash.book.counted") }}</span><input v-model="count.counted" inputmode="decimal" required /></label>
        <label class="field"><span>{{ t("pettycash.book.countedBy") }}</span><input v-model="count.counted_by" maxlength="200" /></label>
        <label class="field"><span>{{ t("pettycash.day") }}</span><input v-model="count.day" type="date" :max="now" required /></label>
        <label class="field"><span>{{ t("pettycash.note") }}</span><input v-model="count.note" maxlength="500" /></label>
      </div>
      <p v-if="countDiff !== null" :class="countDiff === 0 ? 'note ok' : 'note warn'">
        {{ countDiff === 0 ? t("pettycash.book.countMatches") : t("pettycash.book.countDifference", [money(countDiff)]) }}
      </p>
      <div class="actions"><button type="submit" class="primary" :disabled="busy || countMinor === null">{{ t("pettycash.book.countDo") }}</button></div>
    </form>

    <section v-if="current && book" class="card stack">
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
      </div>
      <dl class="sums">
        <div><dt>{{ t("pettycash.opening") }}</dt><dd class="num">{{ money(book.opening) }}</dd></div>
        <div><dt>{{ t("pettycash.income") }}</dt><dd class="num">{{ money(book.income) }}</dd></div>
        <div><dt>{{ t("pettycash.expense") }}</dt><dd class="num">{{ money(book.expense) }}</dd></div>
        <div><dt>{{ t("pettycash.closing") }}</dt><dd class="num">{{ money(book.closing) }}</dd></div>
      </dl>
      <p v-if="!items.length" class="muted">{{ t("pettycash.book.none") }}</p>
      <table v-else class="list entries">
        <thead>
          <tr>
            <th>{{ t("pettycash.number") }}</th>
            <th>{{ t("pettycash.day") }}</th>
            <th>{{ t("pettycash.text") }}</th>
            <th class="num">{{ t("pettycash.amount") }}</th>
            <th class="num">{{ t("pettycash.balance") }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="e in items" :key="e.id">
            <tr :class="{ reversed: e.reversed_by_number || e.kind === 'reversal' }">
              <td class="num no">{{ e.label }}</td>
              <td class="when">{{ formatDay(e.day, locale) }}</td>
              <td class="what">
                <button type="button" class="entry-text" :aria-expanded="selected === e.id" @click="selected = selected === e.id ? null : e.id">{{ e.text }}</button>
                <div class="muted small">
                  {{ kindLabel(e) }}
                  <template v-if="e.reversed_by_number"> · {{ t("pettycash.book.reversedBy", [e.reversed_by_label]) }}</template>
                  <template v-if="e.receipt">
                    · <a :href="`/api/v1/pettycash/entries/${e.id}/receipt`">{{ t("pettycash.receipt") }}</a>
                  </template>
                  <template v-else-if="e.kind === 'booking'"> · <span class="warn">{{ t("pettycash.book.noReceipt") }}</span></template>
                  <template v-if="e.changes"> · {{ t("pettycash.book.changed", e.changes) }}</template>
                  · {{ e.created_by }}
                </div>
                <div v-if="selected === e.id" class="row-actions">
                  <button v-if="!e.fixed" type="button" class="small-button" @click="startEdit(e)">{{ t("common.change") }}</button>
                  <label v-if="(!e.receipt && e.kind !== 'reversal' && e.fixed !== 'closed') || e.receipt_replaceable" class="button small-button">
                    {{ e.receipt ? t("pettycash.book.otherReceipt") : t("pettycash.book.addReceipt") }}
                    <input class="sr-only" type="file" accept="image/*,application/pdf" @change="laterReceipt(e, $event)" />
                  </label>
                  <span v-if="!e.can_reverse && e.kind === 'transfer' && !e.reversed_by_number && !current.closed_on" class="muted small">{{ t("pettycash.book.transferOthers") }}</span>
                  <button v-if="e.can_reverse" type="button" class="small-button" @click="reversing = { id: e.id, reason: '' }; editing = null">{{ t("pettycash.book.reverse") }}</button>
                  <a v-if="e.kind === 'booking' || e.kind === 'bank'" class="button small-button" :href="`/api/v1/pettycash/entries/${e.id}/voucher`">{{ t("pettycash.book.voucher") }}</a>
                </div>
              </td>
              <td class="num amount" :class="e.direction" :data-label="t('pettycash.amount')">{{ e.direction === "in" ? "+" : "−" }}{{ money(e.amount) }}</td>
              <td class="num" :data-label="t('pettycash.balance')">{{ money(e.balance) }}</td>
            </tr>
            <tr v-if="editing && editing.id === e.id" class="inline">
              <td colspan="5">
                <form class="inline-box stack" @submit.prevent="saveEdit">
                  <div class="fields">
                    <label class="field"><span>{{ t("pettycash.text") }}</span><input v-model="editing.text" maxlength="200" required /></label>
                    <label v-if="e.kind === 'booking'" class="field">
                      <span>{{ t("pettycash.category") }}</span>
                      <select v-model="editing.category_id">
                        <option :value="null">{{ t("pettycash.book.noCategory") }}</option>
                        <option v-for="c in categoriesFor(e)" :key="c.id" :value="c.id">{{ c.name }}</option>
                      </select>
                    </label>
                  </div>
                  <p class="muted small">{{ t("pettycash.book.editHint") }}</p>
                  <div class="actions">
                    <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
                    <button type="button" @click="editing = null">{{ t("common.cancel") }}</button>
                  </div>
                </form>
              </td>
            </tr>
            <tr v-if="reversing && reversing.id === e.id" class="inline">
              <td colspan="5">
                <form class="inline-box stack" @submit.prevent="reverse">
                  <p>{{ t("pettycash.book.reverseQuestion", [e.label, money(e.amount)]) }}</p>
                  <label class="field"><span>{{ t("pettycash.book.reason") }}</span><input v-model="reversing.reason" maxlength="200" /></label>
                  <div class="actions">
                    <button type="submit" class="danger" :disabled="busy">{{ t("pettycash.book.reverseDo") }}</button>
                    <button type="button" @click="reversing = null">{{ t("common.cancel") }}</button>
                  </div>
                </form>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
      <div v-if="book.counts.length" class="counts">
        <h3>{{ t("pettycash.book.counts") }}</h3>
        <p v-for="c in book.counts" :key="c.id" class="small">
          {{ formatDay(c.day, locale) }}: {{ t("pettycash.book.countLine", [money(c.counted), money(c.book), money(c.difference)]) }}
          <span class="muted">({{ c.counted_by || c.created_by }})</span>
        </p>
      </div>
      <div class="actions files">
        <FileButton path="/pettycash/book-pdf" :body="{ box_id: current.id, year, month: month || undefined }" :label="t('pettycash.report.pdf')" @error="error = $event" />
        <FileButton path="/pettycash/export" :body="{ box_id: current.id, year, month: month || undefined, format: 'xlsx' }" :label="t('pettycash.report.excel')" @error="error = $event" />
      </div>
      <p class="muted small">{{ t("pettycash.book.tapHint") }} {{ t("pettycash.book.fixedHint") }}</p>
    </section>
  </div>
</template>

<style scoped>
.head h2 {
  margin: 0;
}
.balance {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin: 12px 0 4px;
}
.balance strong {
  font-size: 1.6rem;
}
.negative,
.warn {
  color: var(--warn);
}
.small {
  font-size: 0.88rem;
}
.switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0;
}
.switch button {
  border-radius: 0;
  white-space: normal;
}
.switch button:first-child {
  border-radius: var(--radius) 0 0 var(--radius);
}
.switch button:last-child {
  border-radius: 0 var(--radius) var(--radius) 0;
  border-left: 0;
}
.switch button.on {
  background: var(--accent-soft);
  border-color: var(--accent);
  font-weight: 600;
}
.receipt {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
.period {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.period .field {
  flex: 0 1 200px;
}
.sums {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 8px;
  margin: 12px 0 0;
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
.entries td.what {
  overflow-wrap: anywhere;
}
.amount.in {
  color: var(--ok);
}
.entry-text {
  display: block;
  width: 100%;
  min-height: 0;
  padding: 0;
  border: 0;
  background: none;
  text-align: left;
  white-space: normal;
  cursor: pointer;
}
.entries th.num,
.entries td.num:not(.no) {
  text-align: right;
}
tr.reversed .entry-text {
  text-decoration: line-through;
  text-decoration-color: var(--muted);
}
.row-actions {
  justify-content: flex-start;
  margin-top: 4px;
}
.row-actions:empty {
  display: none;
}
.small-button {
  min-height: 28px;
  padding: 0 10px;
  font-size: 0.85rem;
}
@media (pointer: coarse) {
  .small-button {
    min-height: 40px;
  }
}
.counts h3 {
  font-size: 1rem;
  margin: 8px 0 4px;
}
.counts p {
  margin: 2px 0;
}
@media (max-width: 719px) {
  .entries td.no,
  .entries td.when {
    display: inline-block;
    color: var(--muted);
    font-size: 0.85rem;
  }
  .entries td.amount {
    font-weight: 600;
  }
}
</style>
