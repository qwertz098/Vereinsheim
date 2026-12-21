<script setup lang="ts">
// Settings of the payment status: when a SEPA debit counts as collected, the return debit fee, carrying open amounts
// into the next run, reminders.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import { fromMinor, toMinor } from "../../money";

interface Settings {
  assume_paid_days: number;
  return_bank_fee_cents: number;
  return_pass_on: boolean;
  return_extra_cents: number;
  return_claim_by: "run" | "request";
  carry_over: boolean;
  reminder_after_days: number;
  reminder_days: number;
  return_fee_clause: boolean;
}

const { t } = useI18n();
const loaded = ref<Settings | null>(null);
const form = ref<(Settings & { bank: string; extra: string }) | null>(null);
const { error, busy, done, run } = useAction();
const amountWrong = ref(false);

function adopt(s: Settings): void {
  loaded.value = s;
  form.value = { ...s, bank: fromMinor(s.return_bank_fee_cents), extra: fromMinor(s.return_extra_cents) };
}
onMounted(async () => {
  await run(async () => adopt(await api.get<Settings>("/payments/settings")));
  done.value = false;
});

const save = () =>
  run(async () => {
    const f = form.value;
    if (!f || !loaded.value) return;
    const bank = toMinor(f.bank || "0");
    const extra = toMinor(f.extra || "0");
    amountWrong.value = bank === null || extra === null || bank < 0 || extra < 0;
    if (amountWrong.value) return;
    const { bank: _b, extra: _e, return_fee_clause: _c, ...rest } = f;
    const { return_fee_clause: _l, ...before } = loaded.value;
    adopt(await api.patch<Settings>("/payments/settings", changed(before, { ...rest, return_bank_fee_cents: bank ?? 0, return_extra_cents: extra ?? 0 })));
  });
</script>

<template>
  <form v-if="form" class="card stack" @submit.prevent="save">
    <h2>{{ t("payments.settings.title") }}</h2>
    <div class="fields">
      <label class="field">
        <span>{{ t("payments.settings.assumeDays") }}</span>
        <input v-model.number="form.assume_paid_days" type="number" min="0" max="60" />
      </label>
      <label class="field">
        <span>{{ t("payments.settings.bankFee") }}</span>
        <input v-model="form.bank" inputmode="decimal" :aria-invalid="amountWrong" />
      </label>
      <label class="field">
        <span>{{ t("payments.settings.extraFee") }}</span>
        <input v-model="form.extra" inputmode="decimal" :aria-invalid="amountWrong" />
      </label>
      <label class="field">
        <span>{{ t("payments.settings.claimBy") }}</span>
        <select v-model="form.return_claim_by">
          <option value="run">{{ t("payments.settings.byRun") }}</option>
          <option value="request">{{ t("payments.settings.byRequest") }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("payments.settings.reminderAfter") }}</span>
        <input v-model.number="form.reminder_after_days" type="number" min="0" max="365" />
      </label>
      <label class="field">
        <span>{{ t("payments.settings.reminderDays") }}</span>
        <input v-model.number="form.reminder_days" type="number" min="0" max="365" />
      </label>
    </div>
    <p class="muted">{{ t("payments.settings.assumeHint") }}</p>
    <label class="check"><input v-model="form.return_pass_on" type="checkbox" /> {{ t("payments.settings.passOn") }}</label>
    <p class="muted">{{ t(form.return_fee_clause ? "payments.settings.passOnHint" : "payments.settings.noClause") }}</p>
    <label class="check"><input v-model="form.carry_over" type="checkbox" /> {{ t("payments.settings.carryOver") }}</label>
    <p class="muted">{{ t("payments.settings.carryOverHint") }}</p>
    <small v-if="amountWrong" class="warn">{{ t("fees.rates.amountWrong") }}</small>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.warn {
  color: var(--warn);
}
</style>
