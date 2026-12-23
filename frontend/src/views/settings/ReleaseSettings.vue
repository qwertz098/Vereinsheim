<script setup lang="ts">
// Whether fee runs with direct debits and messages to many wait before they go out: for a release, for a grace period,
// or for both (backend app/releases.py).
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { modules } from "../../modules";
import { MINUTES, splitMinutes, type Unit, type Way, WAYS } from "../../releases";
import { look } from "../../theme";

interface Settings {
  runs: Way;
  runs_minutes: number;
  messages: Way;
  messages_minutes: number;
  messages_from: number;
  other_person: boolean;
}
type Kind = "runs" | "messages";

const { t } = useI18n();
const form = ref<Settings | null>(null);
const time = reactive<Record<Kind, { n: number; unit: Unit }>>({ runs: { n: 24, unit: "hours" }, messages: { n: 1, unit: "hours" } });
const { error, done, busy, run } = useAction();
const kinds = computed<Kind[]>(() => [...(modules.fees ? ["runs" as const] : []), ...(modules.messages ? ["messages" as const] : [])]);
const delays = (way: Way) => way === "delay" || way === "both";
const approves = computed(() => !!form.value && kinds.value.some((k) => ["approval", "both"].includes(form.value?.[k] ?? "")));

function take(settings: Settings): void {
  form.value = settings;
  time.runs = splitMinutes(settings.runs_minutes);
  time.messages = splitMinutes(settings.messages_minutes);
}
onMounted(async () => {
  await run(async () => take(await api.get<Settings>("/releases/settings")));
  done.value = false;
});
const minutes = (k: Kind) => time[k].n * MINUTES[time[k].unit];
const save = () =>
  run(async () => {
    const f = form.value;
    if (f) take(await api.patch<Settings>("/releases/settings", { ...f, runs_minutes: minutes("runs"), messages_minutes: minutes("messages") }));
  });
</script>

<template>
  <form v-if="form" class="stack" @submit.prevent="save">
    <p class="muted">{{ t("releases.settings.intro") }}</p>
    <p v-if="!kinds.length" class="note">{{ t("releases.settings.noModule") }}</p>
    <section v-for="k in kinds" :key="k" class="card stack">
      <h2>{{ t(`releases.settings.${k}`) }}</h2>
      <p class="muted">{{ t(`releases.settings.${k}Text`) }}</p>
      <fieldset class="plain stack">
        <legend class="sr-only">{{ t(`releases.settings.${k}`) }}</legend>
        <label v-for="way in WAYS" :key="way" class="check">
          <input v-model="form[k]" type="radio" :name="`way-${k}`" :value="way" />
          <span><strong>{{ t(`releases.way.${way}`) }}</strong><br /><span class="muted">{{ t(`releases.way.${way}Text`) }}</span></span>
        </label>
      </fieldset>
      <div v-if="form[k] !== 'none'" class="fields">
        <template v-if="delays(form[k])">
          <label class="field">
            <span>{{ t("releases.settings.time") }}</span>
            <input v-model.number="time[k].n" type="number" min="1" :max="20160 / MINUTES[time[k].unit]" step="1" required />
          </label>
          <label class="field">
            <span>{{ t("releases.settings.unit") }}</span>
            <select v-model="time[k].unit">
              <option value="minutes">{{ t("releases.settings.units.minutes") }}</option>
              <option value="hours">{{ t("releases.settings.units.hours") }}</option>
              <option value="days">{{ t("releases.settings.units.days") }}</option>
            </select>
          </label>
        </template>
        <label v-if="k === 'messages'" class="field">
          <span>{{ t("releases.settings.from") }}</span>
          <input v-model.number="form.messages_from" type="number" min="1" max="100000" step="1" required />
        </label>
      </div>
    </section>
    <section v-if="approves && !look.local" class="card stack">
      <label class="check">
        <input v-model="form.other_person" type="checkbox" />
        <span><strong>{{ t("releases.settings.other") }}</strong><br /><span class="muted">{{ t("releases.settings.otherText") }}</span></span>
      </label>
    </section>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok" role="status">{{ t("common.saved") }}</p>
    <div v-if="kinds.length" class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>
