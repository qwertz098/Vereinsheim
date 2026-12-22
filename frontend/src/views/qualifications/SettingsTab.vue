<script setup lang="ts">
// Settings of qualifications: days ahead, the police certificate's interval and greatest age, how long its notes stay,
// what coaches and helpers of groups with minors need, warning or refusing, reminders. Changed only by the board and the
// child protection officer.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { look } from "../../theme";
import { useAction } from "../../composables";
import { can } from "../../session";
import { LEVELS, type QualSettings } from "./types";

const { t } = useI18n();
const s = ref<QualSettings | null>(null);
const { error, busy, done, run } = useAction();
const load = () => run(async () => (s.value = await api.get<QualSettings>("/qualifications/settings"))).then(() => (done.value = false));
const save = () =>
  run(async () => {
    if (!s.value) return;
    const { mail_ready: _ready, ...body } = s.value;
    s.value = await api.patch<QualSettings>("/qualifications/settings", body);
  });
const mayChange = can("qualifications.certificates");
onMounted(load);
</script>

<template>
  <form v-if="s" class="card stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <fieldset :disabled="!mayChange" class="stack">
      <h2>{{ t("qualifications.settingsTitle") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("qualifications.daysAhead") }}</span><input v-model.number="s.days_ahead" type="number" min="0" max="365" required /></label>
        <label class="field"><span>{{ t("qualifications.recheckYears") }}</span><input v-model.number="s.recheck_years" type="number" min="1" max="10" required /></label>
        <label class="field"><span>{{ t("qualifications.maxAgeMonths") }}</span><input v-model.number="s.max_age_months" type="number" min="1" max="12" required /></label>
        <label class="field"><span>{{ t("qualifications.retentionMonths") }}</span><input v-model.number="s.retention_months" type="number" min="0" max="6" required /></label>
      </div>
      <h3>{{ t("qualifications.minorsTitle") }}</h3>
      <div class="fields">
        <label class="field">
          <span>{{ t("qualifications.coachNeeds") }}</span>
          <select v-model="s.coach_needs"><option v-for="l in LEVELS" :key="l" :value="l">{{ t(`qualifications.level.${l}`) }}</option></select>
        </label>
        <label class="field">
          <span>{{ t("qualifications.helperNeeds") }}</span>
          <select v-model="s.helper_needs"><option v-for="l in LEVELS" :key="l" :value="l">{{ t(`qualifications.level.${l}`) }}</option></select>
        </label>
        <label class="field">
          <span>{{ t("qualifications.leadCheck") }}</span>
          <select v-model="s.lead_check">
            <option v-for="m in ['off', 'warn', 'block']" :key="m" :value="m">{{ t(`qualifications.leadCheckModes.${m}`) }}</option>
          </select>
        </label>
      </div>
      <h3>{{ t("qualifications.remindersTitle") }}</h3>
      <p v-if="!s.mail_ready" class="note warn">{{ t("qualifications.mailNotReady") }}</p>
      <label class="check"><input v-model="s.remind_people" type="checkbox" /> {{ t("qualifications.remindPeople") }}</label>
      <label v-if="!look.local" class="check"><input v-model="s.remind_board" type="checkbox" /> {{ t("qualifications.remindBoard") }}</label>
      <label class="field narrow">
        <span>{{ t("qualifications.mailLanguage") }}</span>
        <select v-model="s.language"><option value="en">English</option><option value="de">Deutsch</option></select>
      </label>
      <p class="muted small">{{ t("qualifications.settingsHint") }}</p>
      <div v-if="mayChange" class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="done" class="muted">{{ t("common.saved") }}</span>
      </div>
    </fieldset>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
}
.small {
  font-size: 0.85rem;
}
</style>
