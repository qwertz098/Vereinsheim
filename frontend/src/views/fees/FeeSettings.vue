<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import { todayIso } from "../../dates";

interface Settings {
  period_months: number;
  year_start_month: number;
  notice_weeks: number;
  proration: "month" | "period";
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
  ready: boolean;
}

const { t } = useI18n();
const loaded = ref<Settings | null>(null);
const form = ref<Settings | null>(null);
const { error, busy, done, run } = useAction();
const runsFromMissing = ref(false);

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
    const body = changed(loaded.value, {
      ...form.value,
      admission_from: form.value.admission_from || null,
      runs_from: form.value.runs_from || null,
    });
    adopt(await api.patch<Settings>("/fees/settings", body));
  });
</script>

<template>
  <form v-if="form" class="stack" @submit.prevent="save">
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
        <label class="field">
          <span>{{ t("fees.settings.proration") }}</span>
          <select v-model="form.proration">
            <option value="month">{{ t("fees.settings.prorationMonth") }}</option>
            <option value="period">{{ t("fees.settings.prorationPeriod") }}</option>
          </select>
        </label>
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("fees.settings.creditor") }}</h2>
      <p class="muted">{{ t("fees.settings.creditorIntro") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("fees.settings.creditorName") }}</span><input v-model="form.creditor_name" maxlength="70" /></label>
        <label class="field"><span>{{ t("members.iban") }}</span><input v-model="form.creditor_iban" autocomplete="off" spellcheck="false" /></label>
        <label class="field"><span>BIC</span><input v-model="form.creditor_bic" maxlength="11" autocomplete="off" /></label>
        <label class="field"><span>{{ t("fees.settings.creditorId") }}</span><input v-model="form.creditor_id" maxlength="35" placeholder="DE98ZZZ09999999999" /></label>
        <label class="field"><span>{{ t("members.street") }}</span><input v-model="form.creditor_street" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.postcode") }}</span><input v-model="form.creditor_postcode" maxlength="12" /></label>
        <label class="field"><span>{{ t("members.city") }}</span><input v-model="form.creditor_city" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.country") }}</span><input v-model="form.creditor_country" maxlength="2" minlength="2" pattern="[A-Za-z]{2}" /></label>
      </div>
      <p class="muted">{{ t("fees.settings.creditorAddressHint") }}</p>
      <label class="field">
        <span>{{ t("fees.settings.remittance") }}</span>
        <input v-model="form.remittance" maxlength="140" />
      </label>
      <p class="muted">{{ t("fees.settings.remittanceHint") }}</p>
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
    </section>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.choice {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.warn {
  color: var(--warn);
}
</style>
