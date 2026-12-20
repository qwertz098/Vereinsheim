<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";

interface Settings {
  period_months: number;
  year_start_month: number;
  notice_weeks: number;
  proration: "month" | "period";
  creditor_name: string;
  creditor_iban: string;
  creditor_bic: string;
  creditor_id: string;
  remittance: string;
  ready: boolean;
}

const { t } = useI18n();
const loaded = ref<Settings | null>(null);
const form = ref<Settings | null>(null);
const { error, busy, done, run } = useAction();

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
    if (form.value && loaded.value) adopt(await api.patch<Settings>("/fees/settings", changed(loaded.value, form.value)));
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
      </div>
      <label class="field">
        <span>{{ t("fees.settings.remittance") }}</span>
        <input v-model="form.remittance" maxlength="140" />
      </label>
      <p class="muted">{{ t("fees.settings.remittanceHint") }}</p>
    </section>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
  </form>
  <ErrorNote v-else :error="error" />
</template>
