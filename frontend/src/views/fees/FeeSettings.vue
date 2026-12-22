<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PaymentSettings from "./PaymentSettings.vue";
import { changed, useAction } from "../../composables";
import { todayIso } from "../../dates";
import { can } from "../../session";
import { loadLook } from "../../theme";

// the currencies offered first (Kristian: "dollar, pfund und CHF"); any other ISO 4217 code can be typed
const COMMON = ["EUR", "CHF", "GBP", "USD"];

interface Settings {
  period_months: number;
  year_start_month: number;
  notice_weeks: number;
  proration: "month" | "period";
  family_cap: boolean;
  paused_percent: number;
  creditor_name: string;
  creditor_iban: string;
  creditor_bic: string;
  creditor_id: string;
  creditor_street: string;
  creditor_postcode: string;
  creditor_city: string;
  creditor_country: string;
  remittance: string;
  admission_from: string | null;
  auto_draft: boolean;
  runs_from: string | null;
  direct_debit: boolean;
  payment_days: number;
  account_details: string;
  qr_reference_prefix: string;
  ready: boolean;
  warnings: string[];
  currency: string;
  sepa: boolean;
  can_change_currency: boolean;
}

const { t } = useI18n();
const loaded = ref<Settings | null>(null);
const form = ref<Settings | null>(null);
const { error, busy, done, run } = useAction();
const runsFromMissing = ref(false);
const currency = ref("EUR");
const otherCurrency = ref("");
const currencyCode = () => (currency.value === "other" ? otherCurrency.value.trim().toUpperCase() : currency.value);

// The first day of the period that contains today (the suggestion for the start of automatic drafts).
function currentPeriodStart(s: Settings): string {
  const [y, m] = todayIso().split("-").map(Number) as [number, number];
  const index = y * 12 + m - 1;
  const start = index - ((((index - (s.year_start_month - 1)) % s.period_months) + s.period_months) % s.period_months);
  return `${Math.floor(start / 12)}-${String((start % 12) + 1).padStart(2, "0")}-01`;
}

function setMode(auto: boolean): void {
  const f = form.value;
  if (!f) return;
  f.auto_draft = auto;
  if (auto && !f.runs_from) f.runs_from = currentPeriodStart(f);
  runsFromMissing.value = false;
}

function adopt(s: Settings): void {
  loaded.value = s;
  form.value = { ...s };
  currency.value = COMMON.includes(s.currency) ? s.currency : "other";
  otherCurrency.value = COMMON.includes(s.currency) ? "" : s.currency;
}

onMounted(async () => {
  await run(async () => adopt(await api.get<Settings>("/fees/settings")));
  done.value = false;
});

const save = () =>
  run(async () => {
    if (!form.value || !loaded.value) return;
    runsFromMissing.value = form.value.auto_draft && !form.value.runs_from;
    if (runsFromMissing.value) return;
    const code = currencyCode();
    if (code && code !== loaded.value.currency) {
      // first the currency: it decides whether direct debit is possible and how IBANs are checked
      await api.put("/club/currency", { currency: code });
      await loadLook();
      loaded.value = await api.get<Settings>("/fees/settings");
    }
    const { currency: _c, sepa: _s, ready: _r, can_change_currency: _cc, warnings: _w, ...wanted } = form.value;
    const body = changed<Partial<Settings>>(loaded.value, {
      ...wanted,
      direct_debit: code === "EUR" ? form.value.direct_debit : false,
      admission_from: form.value.admission_from || null,
      runs_from: form.value.runs_from || null,
    });
    adopt(await api.patch<Settings>("/fees/settings", body));
    await loadLook();
  });
</script>

<template>
  <form v-if="form" class="stack" @submit.prevent="save">
    <section class="card stack">
      <h2>{{ t("fees.settings.payment") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("fees.settings.currency") }}</span>
          <select v-model="currency" :disabled="!form.can_change_currency || !can('club')">
            <option v-for="c in COMMON" :key="c" :value="c">{{ c }} – {{ t(`fees.settings.currencies.${c}`) }}</option>
            <option value="other">{{ t("fees.settings.currencyOther") }}</option>
          </select>
        </label>
        <label v-if="currency === 'other'" class="field">
          <span>{{ t("fees.settings.currencyCode") }}</span>
          <input v-model="otherCurrency" maxlength="3" pattern="[A-Za-z]{3}" placeholder="SEK" :disabled="!form.can_change_currency || !can('club')" />
        </label>
        <label class="field">
          <span>{{ t("fees.settings.paymentDays") }}</span>
          <input v-model.number="form.payment_days" type="number" min="0" max="365" />
        </label>
      </div>
      <p class="muted">{{ t(form.can_change_currency ? "fees.settings.currencyHint" : "fees.settings.currencyLocked") }}</p>
      <label class="check">
        <input v-model="form.direct_debit" type="checkbox" :disabled="currencyCode() !== 'EUR'" />
        {{ t("fees.settings.directDebit") }}
      </label>
      <p class="muted">{{ t(currencyCode() === "EUR" ? "fees.settings.directDebitHint" : "fees.settings.directDebitEuroOnly") }}</p>
    </section>
    <section class="card stack">
      <h2>{{ t("fees.settings.periods") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("fees.settings.period") }}</span>
          <select v-model.number="form.period_months">
            <option :value="1">{{ t("fees.settings.periodMonths.1") }}</option>
            <option :value="3">{{ t("fees.settings.periodMonths.3") }}</option>
            <option :value="6">{{ t("fees.settings.periodMonths.6") }}</option>
            <option :value="12">{{ t("fees.settings.periodMonths.12") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("fees.settings.yearStart") }}</span>
          <select v-model.number="form.year_start_month">
            <option v-for="m in 12" :key="m" :value="m">{{ new Date(2000, m - 1, 1).toLocaleString($i18n.locale, { month: "long" }) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("fees.settings.noticeWeeks") }}</span>
          <input v-model.number="form.notice_weeks" type="number" min="0" max="52" />
        </label>
        <label class="field wide">
          <span>{{ t("fees.settings.proration") }}</span>
          <select v-model="form.proration">
            <option value="month">{{ t("fees.settings.prorationMonth") }}</option>
            <option value="period">{{ t("fees.settings.prorationPeriod") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("fees.settings.pausedPercent") }}</span>
          <input v-model.number="form.paused_percent" type="number" min="0" max="100" required />
        </label>
      </div>
      <p class="muted">{{ t("fees.settings.pausedPercentHint") }}</p>
      <label class="check"><input v-model="form.family_cap" type="checkbox" /> {{ t("fees.settings.familyCap") }}</label>
      <p class="muted">{{ t("fees.settings.familyCapHint") }}</p>
    </section>
    <section class="card stack">
      <h2>{{ t(form.sepa ? "fees.settings.creditor" : "fees.settings.account") }}</h2>
      <p class="muted">{{ t(form.sepa ? "fees.settings.creditorIntro" : "fees.settings.accountIntro") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("fees.settings.creditorName") }}</span><input v-model="form.creditor_name" maxlength="70" /></label>
        <label class="field"><span>{{ t("members.iban") }}</span><input v-model="form.creditor_iban" autocomplete="off" spellcheck="false" /></label>
        <label class="field"><span>BIC</span><input v-model="form.creditor_bic" maxlength="11" autocomplete="off" /></label>
        <label v-if="form.sepa" class="field"><span>{{ t("fees.settings.creditorId") }}</span><input v-model="form.creditor_id" maxlength="35" placeholder="DE98ZZZ09999999999" /></label>
        <label v-if="!form.sepa" class="field"><span>{{ t("fees.settings.accountDetails") }}</span><input v-model="form.account_details" maxlength="200" /></label>
        <label v-if="/^(CH|LI)/i.test(form.creditor_iban.replace(/\s/g, ''))" class="field">
          <span>{{ t("fees.settings.qrPrefix") }}</span>
          <input v-model="form.qr_reference_prefix" maxlength="14" inputmode="numeric" pattern="[0-9]*" />
        </label>
        <label class="field"><span>{{ t("members.street") }}</span><input v-model="form.creditor_street" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.postcode") }}</span><input v-model="form.creditor_postcode" maxlength="12" /></label>
        <label class="field"><span>{{ t("members.city") }}</span><input v-model="form.creditor_city" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.country") }}</span><input v-model="form.creditor_country" maxlength="2" minlength="2" pattern="[A-Za-z]{2}" /></label>
      </div>
      <p v-if="form.sepa && form.creditor_id && !(form.creditor_street && form.creditor_city)" class="note warn">{{ t("fees.settings.addressMissing") }}</p>
      <p class="muted">{{ t(form.sepa ? "fees.settings.creditorAddressHint" : "fees.settings.accountAddressHint") }}</p>
      <p v-for="w in loaded?.warnings ?? []" :key="w" class="note">{{ w }}</p>
      <template v-if="form.sepa">
        <label class="field">
          <span>{{ t("fees.settings.remittance") }}</span>
          <input v-model="form.remittance" maxlength="140" />
        </label>
        <p class="muted">{{ t("fees.settings.remittanceHint") }}</p>
      </template>
    </section>
    <section class="card stack">
      <h2>{{ t("fees.settings.admission") }}</h2>
      <label class="field narrow">
        <span>{{ t("fees.settings.admissionFrom") }}</span>
        <input v-model="form.admission_from" type="date" />
      </label>
      <p class="muted">{{ t("fees.settings.admissionHint") }}</p>
    </section>
    <section class="card stack">
      <h2>{{ t("fees.settings.runs") }}</h2>
      <div class="choice" role="radiogroup" :aria-label="t('fees.settings.runs')">
        <label class="check"><input type="radio" name="runs-mode" :checked="!form.auto_draft" @change="setMode(false)" /> {{ t("fees.settings.runsManual") }}</label>
        <label class="check"><input type="radio" name="runs-mode" :checked="form.auto_draft" @change="setMode(true)" /> {{ t("fees.settings.runsAuto") }}</label>
      </div>
      <template v-if="form.auto_draft">
        <label class="field narrow">
          <span>{{ t("fees.settings.runsFrom") }}</span>
          <input v-model="form.runs_from" type="date" :aria-invalid="runsFromMissing" />
          <small v-if="runsFromMissing" class="warn">{{ t("fees.settings.runsFromMissing") }}</small>
        </label>
        <p class="muted">{{ t("fees.settings.runsFromHint") }}</p>
        <p class="muted">{{ t("fees.settings.autoDraftHint") }}</p>
      </template>
      <ErrorNote :error="error" />
      <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
    </section>
  </form>
  <ErrorNote v-else :error="error" />
  <PaymentSettings class="payments" />
</template>

<style scoped>
.payments {
  margin-top: 16px;
}
.choice {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.warn {
  color: var(--warn);
}
</style>
