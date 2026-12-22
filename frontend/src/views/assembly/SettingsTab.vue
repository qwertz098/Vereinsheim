<script setup lang="ts">
// Settings of assemblies: holidays for the invitation's deadline, the working day before, days a letter travels,
// how early expiring terms show.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { Settings } from "./types";
import { STATES } from "./types";

const { t } = useI18n();
const s = ref<Settings | null>(null);
const days = ref<string[]>([]); // one date field each
const { error, busy, done, run } = useAction();

function fill(v: Settings): void {
  s.value = v;
  days.value = [...v.extra_holidays];
}
onMounted(() => run(async () => fill(await api.get<Settings>("/assembly/settings"))).then(() => (done.value = false)));
const save = () =>
  run(async () => {
    if (!s.value) return;
    const { national_holidays, state, workday, post_days, remind_days } = s.value;
    fill(await api.patch<Settings>("/assembly/settings", { national_holidays, state, workday, post_days, remind_days, extra_holidays: days.value.filter(Boolean) }));
  });
</script>

<template>
  <form v-if="s" class="card stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <h2>{{ t("assembly.settingsTitle") }}</h2>
    <p class="muted">{{ t("assembly.deadlineRule") }}</p>
    <label class="check"><input v-model="s.workday" type="checkbox" /> {{ t("assembly.workday") }}</label>
    <label class="check"><input v-model="s.national_holidays" type="checkbox" /> {{ t("assembly.nationalHolidays") }}</label>
    <div class="fields">
      <label class="field">
        <span>{{ t("assembly.stateHolidays") }}</span>
        <select v-model="s.state">
          <option value="">{{ t("assembly.noState") }}</option>
          <option v-for="(name, code) in STATES" :key="code" :value="code">{{ name }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t("assembly.postDays") }}</span><input v-model.number="s.post_days" type="number" min="0" max="14" /></label>
      <label class="field"><span>{{ t("assembly.remindDays") }}</span><input v-model.number="s.remind_days" type="number" min="0" max="730" /></label>
    </div>
    <fieldset class="days">
      <legend>{{ t("assembly.extraHolidays") }}</legend>
      <p v-for="(_, n) in days" :key="n" class="actions">
        <input v-model="days[n]" type="date" :aria-label="t('assembly.extraHoliday', [n + 1])" />
        <button type="button" @click="days.splice(n, 1)">{{ t("common.remove") }}</button>
      </p>
      <div class="actions"><button type="button" @click="days.push('')">{{ t("assembly.addHoliday") }}</button></div>
    </fieldset>
    <p class="muted small">{{ t("assembly.noLegalAdvice") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="done" class="muted" role="status">{{ t("common.saved") }}</span>
    </div>
  </form>
</template>

<style scoped>
.days {
  border: 0;
  padding: 0;
  margin-inline: 0;
  margin-bottom: 0;
  display: grid;
  gap: 8px;
}
.days input {
  width: 200px;
}
.days p {
  margin: 0;
}
</style>
