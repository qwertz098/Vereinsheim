<script setup lang="ts">
// Settings of the coach payments: the period of a run, the account the club pays from (empty: the fee settings'),
// the purpose of the transfers and when to warn about the allowance.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { CoachPaySettings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const saved = ref(false);
const current = ref<CoachPaySettings | null>(null);
const form = ref({ period: "quarter", payer_name: "", payer_iban: "", payer_bic: "", remittance: "", warn_percent: 90 });

function take(s: CoachPaySettings): void {
  current.value = s;
  form.value = { period: s.period, payer_name: s.payer_name, payer_iban: s.payer_iban, payer_bic: s.payer_bic, remittance: s.remittance, warn_percent: s.warn_percent };
}
onMounted(() => run(async () => take(await api.get<CoachPaySettings>("/coachpay/settings"))));
const save = () =>
  run(async () => {
    take(await api.patch<CoachPaySettings>("/coachpay/settings", form.value));
    saved.value = true;
  });
</script>

<template>
  <form v-if="current" class="card stack" @submit.prevent="save" @input="saved = false">
    <ErrorNote :error="error" />
    <label class="field narrow">
      <span>{{ t("coachpay.settings.period") }}</span>
      <select v-model="form.period">
        <option v-for="p in ['month', 'quarter', 'half', 'year']" :key="p" :value="p">{{ t(`coachpay.periods.${p}`) }}</option>
      </select>
    </label>
    <h2>{{ t("coachpay.settings.payer") }}</h2>
    <p class="muted small">{{ current.payer_shown ? t("coachpay.settings.payerNow", [current.payer_shown]) : t("coachpay.settings.payerNone") }}</p>
    <div class="fields">
      <label class="field"><span>{{ t("coachpay.settings.payerName") }}</span><input v-model="form.payer_name" maxlength="70" /></label>
      <label class="field"><span>IBAN</span><input v-model="form.payer_iban" maxlength="42" autocomplete="off" /></label>
      <label class="field"><span>BIC</span><input v-model="form.payer_bic" maxlength="11" autocomplete="off" /></label>
    </div>
    <p class="muted small">{{ t("coachpay.settings.payerHint") }}</p>
    <label class="field">
      <span>{{ t("coachpay.settings.remittance") }}</span>
      <input v-model="form.remittance" maxlength="140" required />
    </label>
    <p class="muted small">{{ t("coachpay.settings.remittanceHint") }}</p>
    <label class="field narrow">
      <span>{{ t("coachpay.settings.warnPercent") }}</span>
      <input v-model.number="form.warn_percent" type="number" min="1" max="100" required />
    </label>
    <p class="muted small">{{ current.sepa ? t("coachpay.settings.sepa") : t("coachpay.settings.noSepa", [current.currency]) }}</p>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.narrow {
  max-width: 260px;
}
.small {
  font-size: 0.88rem;
}
</style>
