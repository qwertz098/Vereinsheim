<script setup lang="ts">
// One claim (what a payer owes in a fee run) with its history of payments, and what can be recorded by hand: a
// payment (transfer, cash with receipt, correction, refund), a returned debit with its fee, a write-off, moving a
// credit. Every entry can be undone (but carry-overs and debits taken as collected). Used in the open items and on
// the member's page.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money, toMinor } from "../../money";
import type { Claim, ClaimDetail } from "./payments";
import { RETURN_REASONS } from "./payments";

const props = defineProps<{ itemId: number; owedOfPayer?: Claim[] }>();
const emit = defineEmits<{ changed: [ClaimDetail]; close: [] }>();
const { t, locale } = useI18n();
const claim = ref<ClaimDetail | null>(null);
const { error, busy, run } = useAction();
type Mode = "" | "pay" | "return" | "write_off" | "credit";
const mode = ref<Mode>("");
const pay = ref({ amount: "", way: "transfer", booked_on: todayIso(), note: "", negative: false });
const ret = ref({ reason: "AM04", booked_on: todayIso(), note: "", fee: "settings" as "settings" | "yes" | "no", fee_amount: "" });
const off = ref({ note: "" });
const credit = ref({ to: 0 });
const amountWrong = ref(false);

async function load(): Promise<void> {
  claim.value = await api.get<ClaimDetail>(`/payments/claims/${props.itemId}`);
  mode.value = "";
}
watch(() => props.itemId, () => void run(load), { immediate: true });

function adopt(c: ClaimDetail): void {
  claim.value = c;
  mode.value = "";
  emit("changed", c);
}

function start(m: Mode): void {
  const c = claim.value;
  if (!c) return;
  mode.value = m;
  amountWrong.value = false;
  if (m === "pay") pay.value = { amount: fromMinor(Math.max(c.open_cents, 0)), way: c.method === "cash" ? "cash" : "transfer", booked_on: todayIso(), note: "", negative: false };
  if (m === "return") ret.value = { reason: "AM04", booked_on: todayIso(), note: "", fee: "settings", fee_amount: fromMinor(c.fee_suggestion_cents) };
  if (m === "credit") credit.value = { to: creditTargets.value[0]?.item_id ?? 0 };
}

const creditTargets = computed(() => (props.owedOfPayer ?? []).filter((x) => x.item_id !== props.itemId && x.open_cents > 0));

const record = () =>
  run(async () => {
    const amount = toMinor(pay.value.amount);
    amountWrong.value = amount === null || amount <= 0;
    if (amountWrong.value) return;
    const { way, booked_on, note, negative } = pay.value;
    adopt(await api.post<ClaimDetail>(`/payments/claims/${props.itemId}/payments`, { amount_cents: amount, way, booked_on, note, negative: way === "correction" && negative }));
  });

const recordReturn = () =>
  run(async () => {
    const r = ret.value;
    const body: Record<string, unknown> = { reason: r.reason, booked_on: r.booked_on, note: r.note };
    if (r.fee !== "settings") body.charge_fee = r.fee === "yes";
    if (r.fee === "yes") {
      const fee = toMinor(r.fee_amount);
      amountWrong.value = fee === null || fee < 0;
      if (amountWrong.value) return;
      body.fee_cents = fee;
    }
    adopt(await api.post<ClaimDetail>(`/payments/claims/${props.itemId}/return`, body));
  });

const writeOff = () => run(async () => adopt(await api.post<ClaimDetail>(`/payments/claims/${props.itemId}/write-off`, { note: off.value.note })));
const moveCredit = () => run(async () => adopt(await api.post<ClaimDetail>(`/payments/claims/${props.itemId}/credit`, { to_item_id: credit.value.to })));

// undoing books a reversal entry (the history keeps both); asked right in the row, no browser dialog
const undoing = ref<number | null>(null);
const undo = (id: number) =>
  run(async () => {
    adopt(await api.post<ClaimDetail>(`/payments/entries/${id}/reverse`, {}));
    undoing.value = null;
  });
const receipt = (id: number) => run(() => download(`/payments/entries/${id}/receipt`));
const reminder = (level: number) => run(() => download(`/payments/claims/${props.itemId}/reminder`, { level }));
const owed = computed(() => !!claim.value && ["open", "part", "returned"].includes(claim.value.state));
</script>

<template>
  <section v-if="claim" class="claim stack" :aria-label="t('payments.claim')">
    <div class="head">
      <h3>
        {{ claim.payer_name || t("fees.runs.deletedPerson") }} ·
        {{ claim.run_kind === "extra" ? formatDay(claim.period_start, locale) : `${formatDay(claim.period_start, locale)} – ${formatDay(claim.period_end, locale)}` }}
      </h3>
      <span class="state" :class="claim.state">{{ t(`payments.state.${claim.state}`) }}</span>
      <span class="spacer" />
      <button type="button" @click="emit('close')">{{ t("common.close") }}</button>
    </div>
    <p class="sums">
      <span>{{ t("payments.amount") }}: <b class="num">{{ money(claim.amount_cents, locale) }}</b></span>
      <span>{{ t("payments.paid") }}: <b class="num">{{ money(claim.paid_cents, locale) }}</b></span>
      <span>{{ claim.open_cents < 0 ? t("payments.credit") : t("payments.open") }}: <b class="num">{{ money(Math.abs(claim.open_cents), locale) }}</b></span>
      <span v-if="claim.due_on">{{ t("payments.dueOn") }}: {{ formatDay(claim.due_on, locale) }}</span>
      <span>{{ t(`payments.method.${claim.method}`) }}</span>
      <span v-if="claim.reference" class="muted ref">{{ claim.reference }}</span>
    </p>
    <p v-if="claim.state === 'returned'" class="note warn">{{ t("payments.returnedBecause", [claim.return_reason, t(`payments.reasons.${claim.return_reason}`)]) }}</p>
    <p v-if="claim.payer_stopped" class="note warn">{{ t("payments.payerStopped") }}</p>
    <p v-if="claim.method === 'sepa' && !claim.fee_clause" class="muted small">{{ t("payments.noFeeClause") }}</p>
    <p v-if="claim.state === 'expected'" class="muted small">{{ t("payments.expectedHint") }}</p>
    <ul class="lines small">
      <li v-for="(line, i) in claim.lines" :key="i">
        <span>{{ line.name || t("fees.runs.deletedPerson") }} · {{ t(`payments.lineKind.${line.kind}`) }}<template v-if="line.department"> · {{ line.department }}</template></span>
        <span v-if="line.amount_cents" class="num muted">{{ money(line.amount_cents, locale) }}</span>
      </li>
    </ul>
    <table v-if="claim.entries.length" class="list entries">
      <thead>
        <tr>
          <th>{{ t("payments.date") }}</th>
          <th>{{ t("payments.way") }}</th>
          <th class="num">{{ t("payments.amount") }}</th>
          <th>{{ t("payments.note") }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr v-for="e in claim.entries" :key="e.id" :class="{ undone: e.reversed || e.reverses_id }">
          <td>{{ formatDay(e.booked_on, locale) }}</td>
          <td :data-label="t('payments.way')">
            {{ t(`payments.ways.${e.way}`) }}<template v-if="e.reason"> · {{ e.reason }}</template>
            <span v-if="e.reverses_id" class="muted small"> · {{ t("payments.reversal") }}</span>
            <span v-if="e.reversed" class="muted small"> · {{ t("payments.reversedMark") }}</span>
            <span v-if="e.assumed" class="muted small"> · {{ t("payments.assumed") }}</span>
            <span v-if="e.imported" class="muted small"> · {{ t("payments.imported") }}</span>
          </td>
          <td :data-label="t('payments.amount')" class="num">{{ money(e.amount_cents, locale) }}</td>
          <td :data-label="t('payments.note')" class="small text">
            {{ [e.counterparty, e.note].filter(Boolean).join(" · ") }}
            <span v-if="e.carried_to_run" class="muted"> {{ t("payments.carriedTo", [e.carried_to_run]) }}</span>
          </td>
          <td class="acts">
            <button v-if="e.receipt_no" type="button" class="link" @click="receipt(e.id)">{{ t("payments.receipt", [e.receipt_label || e.receipt_no]) }}</button>
            <template v-if="e.reversible">
              <button v-if="undoing !== e.id" type="button" class="link" :disabled="busy" @click="undoing = e.id">{{ t("payments.undo") }}</button>
              <span v-else class="confirm">
                {{ t("payments.confirmUndo") }}
                <button type="button" class="link" :disabled="busy" @click="undo(e.id)">{{ t("payments.undoYes") }}</button>
                <button type="button" class="link" @click="undoing = null">{{ t("common.cancel") }}</button>
              </span>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted small">{{ t("payments.noEntries") }}</p>
    <p v-if="claim.reminders.length" class="muted small">
      {{ claim.reminders.map((r) => t("payments.reminderOn", [r.level, formatDay(r.created_at.slice(0, 10), locale), t(`payments.remindWay.${r.way}`)])).join(" · ") }}
    </p>
    <div class="actions">
      <button type="button" class="primary" :disabled="busy" @click="start('pay')">{{ t("payments.record") }}</button>
      <button v-if="claim.method === 'sepa' && claim.state !== 'returned'" type="button" :disabled="busy" @click="start('return')">{{ t("payments.recordReturn") }}</button>
      <button v-if="owed" type="button" :disabled="busy" @click="start('write_off')">{{ t("payments.writeOff") }}</button>
      <button v-if="claim.open_cents < 0 && creditTargets.length" type="button" :disabled="busy" @click="start('credit')">{{ t("payments.moveCredit") }}</button>
      <button v-if="owed && claim.payer_member_id && claim.reminder_level < 2" type="button" :disabled="busy" @click="reminder(claim.reminder_level + 1)">
        {{ t("payments.reminderPdf", [claim.reminder_level + 1]) }}
      </button>
    </div>

    <form v-if="mode === 'pay'" class="inline-box stack" @submit.prevent="record">
      <div class="fields">
        <label class="field">
          <span>{{ t("payments.amount") }}</span>
          <input v-model="pay.amount" inputmode="decimal" required :aria-invalid="amountWrong" />
        </label>
        <label class="field">
          <span>{{ t("payments.way") }}</span>
          <select v-model="pay.way">
            <option value="transfer">{{ t("payments.ways.transfer") }}</option>
            <option value="cash">{{ t("payments.ways.cash") }}</option>
            <option v-if="claim.method === 'sepa'" value="sepa">{{ t("payments.ways.sepa") }}</option>
            <option value="correction">{{ t("payments.ways.correction") }}</option>
            <option value="refund">{{ t("payments.ways.refund") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("payments.date") }}</span>
          <input v-model="pay.booked_on" type="date" :max="todayIso()" required />
        </label>
        <label class="field wide">
          <span>{{ t("payments.note") }}</span>
          <input v-model="pay.note" maxlength="500" />
        </label>
      </div>
      <label v-if="pay.way === 'correction'" class="check"><input v-model="pay.negative" type="checkbox" /> {{ t("payments.lower") }}</label>
      <p class="muted small">{{ t(pay.way === "cash" ? "payments.cashHint" : pay.way === "refund" ? "payments.refundHint" : "payments.payHint") }}</p>
      <small v-if="amountWrong" class="warn">{{ t("fees.rates.amountWrong") }}</small>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="mode = ''">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <form v-if="mode === 'return'" class="inline-box stack" @submit.prevent="recordReturn">
      <div class="fields">
        <label class="field wide">
          <span>{{ t("payments.reason") }}</span>
          <select v-model="ret.reason">
            <option v-for="code in RETURN_REASONS" :key="code" :value="code">{{ code }} – {{ t(`payments.reasons.${code}`) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("payments.date") }}</span>
          <input v-model="ret.booked_on" type="date" :max="todayIso()" required />
        </label>
        <label class="field">
          <span>{{ t("payments.returnFee") }}</span>
          <select v-model="ret.fee">
            <option value="settings">{{ t("payments.feeBySettings") }}</option>
            <option value="yes">{{ t("payments.feeYes") }}</option>
            <option value="no">{{ t("payments.feeNo") }}</option>
          </select>
        </label>
        <label v-if="ret.fee === 'yes'" class="field">
          <span>{{ t("payments.feeAmount") }}</span>
          <input v-model="ret.fee_amount" inputmode="decimal" :aria-invalid="amountWrong" />
        </label>
        <label class="field wide">
          <span>{{ t("payments.note") }}</span>
          <input v-model="ret.note" maxlength="500" />
        </label>
      </div>
      <p class="muted small">{{ t("payments.returnHint") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("payments.recordReturn") }}</button>
        <button type="button" @click="mode = ''">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <form v-if="mode === 'write_off'" class="inline-box stack" @submit.prevent="writeOff">
      <label class="field">
        <span>{{ t("payments.writeOffWhy") }}</span>
        <input v-model="off.note" maxlength="500" required />
      </label>
      <p class="muted small">{{ t("payments.writeOffHint", [money(claim.open_cents, locale)]) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || !off.note.trim()">{{ t("payments.writeOff") }}</button>
        <button type="button" @click="mode = ''">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <form v-if="mode === 'credit'" class="inline-box stack" @submit.prevent="moveCredit">
      <label class="field">
        <span>{{ t("payments.creditTo") }}</span>
        <select v-model.number="credit.to">
          <option v-for="x in creditTargets" :key="x.item_id" :value="x.item_id">
            {{ formatDay(x.period_start, locale) }} · {{ money(x.open_cents, locale) }}
          </option>
        </select>
      </label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || !credit.to">{{ t("payments.moveCredit") }}</button>
        <button type="button" @click="mode = ''">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <ErrorNote :error="error" />
  </section>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.claim {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 12px;
  background: var(--panel);
}
.head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.head h3 {
  margin: 0;
}
.spacer {
  flex: 1;
}
.sums {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin: 0;
}
.ref {
  font-family: var(--mono, monospace);
  font-size: 0.85rem;
}
.lines {
  margin: 0;
  padding: 0;
  list-style: none;
}
.lines li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
.small {
  font-size: 0.9rem;
}
.warn {
  color: var(--warn);
}
.inline-box {
  padding: 10px;
  border-radius: var(--radius);
  background: var(--panel2);
}
.field.wide {
  flex-basis: 100%;
}
.acts {
  white-space: nowrap;
}
.text,
.ref,
.head h3 {
  overflow-wrap: anywhere;
}
select {
  max-width: 100%;
  min-width: 0;
}
tr.undone td {
  color: var(--muted);
}
tr.undone td.num {
  text-decoration: line-through;
}
.confirm {
  white-space: normal;
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
