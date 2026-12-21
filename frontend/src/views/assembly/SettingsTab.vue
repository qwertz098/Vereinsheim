<script setup lang="ts">
// Settings of assemblies: holidays for the invitation's deadline, the working day before, days a letter travels,
// how early expiring terms show.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { Settings } from "./types";

const { t } = useI18n();
const s = ref<Settings | null>(null);
const days = ref("");
const { error, busy, done, run } = useAction();

function fill(v: Settings): void {
  s.value = v;
  days.value = v.extra_holidays.join("\n");
}
onMounted(() => run(async () => fill(await api.get<Settings>("/assembly/settings"))).then(() => (done.value = false)));
const save = () =>
  run(async () => {
    if (!s.value) return;
    const { national_holidays, workday, post_days, remind_days } = s.value;
    const extra = days.value.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);
    fill(await api.patch<Settings>("/assembly/settings", { national_holidays, workday, post_days, remind_days, extra_holidays: extra }));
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
        <span>{{ t("assembly.extraHolidays") }}</span>
        <textarea v-model="days" rows="4" placeholder="2027-06-03" />
      </label>
      <label class="field"><span>{{ t("assembly.postDays") }}</span><input v-model.number="s.post_days" type="number" min="0" max="14" /></label>
      <label class="field"><span>{{ t("assembly.remindDays") }}</span><input v-model.number="s.remind_days" type="number" min="0" max="730" /></label>
    </div>
    <p class="muted small">{{ t("assembly.noLegalAdvice") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="done" class="muted" role="status">{{ t("common.saved") }}</span>
    </div>
  </form>
</template>
