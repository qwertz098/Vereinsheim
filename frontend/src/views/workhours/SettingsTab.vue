<script setup lang="ts">
// Settings of the work hours: what a member owes per year (ages, fee categories, families with a cap, the months of
// membership), the rate per missing hour, cancelling and reporting through the helper link.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { fromMinor, toMinor } from "../../money";
import { look } from "../../theme";
import { hm, parseHours } from "./hours";
import type { WorkSettings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const saved = ref(false);
const current = ref<WorkSettings | null>(null);
const form = ref({ hours: "10:00", age_from: "" as string | number, age_to: "" as string | number, fee_exempt_free: true, paused_free: true, family: true, cap: "", prorate: true, rate: "", cancel_hours: 24, report_hours: true, link_days: 365, categories: {} as Record<string, string> });
const minutes = computed(() => parseHours(form.value.hours));
const cap = computed(() => (form.value.cap.trim() ? parseHours(form.value.cap) : undefined));
const rate = computed(() => toMinor(form.value.rate));
const bad = computed(() => minutes.value === null || cap.value === null || rate.value === null || Object.values(form.value.categories).some((v) => v.trim() !== "" && parseHours(v) === null));

function take(s: WorkSettings): void {
  current.value = s;
  form.value = {
    hours: hm(s.minutes), age_from: s.age_from ?? "", age_to: s.age_to ?? "", fee_exempt_free: s.fee_exempt_free, paused_free: s.paused_free, family: s.family,
    cap: s.family_cap === null ? "" : hm(s.family_cap), prorate: s.prorate, rate: fromMinor(s.rate), cancel_hours: s.cancel_hours,
    report_hours: s.report_hours, link_days: s.link_days,
    categories: Object.fromEntries(s.categories.map((c) => [String(c.id), s.category_minutes[String(c.id)] === undefined ? "" : hm(s.category_minutes[String(c.id)] ?? 0)])),
  };
}
onMounted(() => run(async () => take(await api.get<WorkSettings>("/workhours/settings"))));
const number = (v: string | number) => (v === "" ? null : Number(v));
const save = () =>
  run(async () => {
    const f = form.value;
    const categories = Object.fromEntries(Object.entries(f.categories).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, parseHours(v) ?? 0]));
    take(await api.patch<WorkSettings>("/workhours/settings", {
      minutes: minutes.value, age_from: number(f.age_from), age_to: number(f.age_to), fee_exempt_free: f.fee_exempt_free, paused_free: f.paused_free, family: f.family,
      family_cap: cap.value ?? null, prorate: f.prorate, rate: rate.value, cancel_hours: f.cancel_hours, report_hours: f.report_hours,
      link_days: f.link_days, category_minutes: categories,
    }));
    saved.value = true;
  });
</script>

<template>
  <form v-if="current" class="card stack" @submit.prevent="save" @input="saved = false">
    <ErrorNote :error="error" />
    <h2>{{ t("workhours.settings.owed") }}</h2>
    <div class="fields">
      <label class="field"><span>{{ t("workhours.settings.hours") }}</span><input v-model="form.hours" inputmode="decimal" required :aria-invalid="minutes === null" /></label>
      <label class="field"><span>{{ t("workhours.settings.ageFrom") }}</span><input v-model="form.age_from" type="number" min="0" max="120" /></label>
      <label class="field"><span>{{ t("workhours.settings.ageTo") }}</span><input v-model="form.age_to" type="number" min="0" max="120" /></label>
    </div>
    <p class="muted small">{{ t("workhours.settings.ageHint") }}</p>
    <div v-if="current.categories.length" class="stack">
      <p class="muted small">{{ t("workhours.settings.categoriesHint") }}</p>
      <div class="fields">
        <label v-for="c in current.categories" :key="c.id" class="field">
          <span>{{ c.name }}</span>
          <input v-model="form.categories[String(c.id)]" inputmode="decimal" :placeholder="form.hours" />
        </label>
      </div>
    </div>
    <label class="check"><input v-model="form.fee_exempt_free" type="checkbox" /> {{ t("workhours.settings.feeExempt") }}</label>
    <label class="check"><input v-model="form.paused_free" type="checkbox" /> {{ t("workhours.settings.paused") }}</label>
    <label class="check"><input v-model="form.prorate" type="checkbox" /> {{ t("workhours.settings.prorate") }}</label>
    <label class="check"><input v-model="form.family" type="checkbox" /> {{ t("workhours.settings.family") }}</label>
    <label v-if="form.family" class="field narrow">
      <span>{{ t("workhours.settings.cap") }}</span>
      <input v-model="form.cap" inputmode="decimal" :placeholder="t('workhours.settings.noCap')" :aria-invalid="cap === null" />
    </label>
    <h2>{{ t("workhours.settings.money") }}</h2>
    <label class="field narrow">
      <span>{{ t("workhours.settings.rate", [current.currency]) }}</span>
      <input v-model="form.rate" inputmode="decimal" required :aria-invalid="rate === null" />
    </label>
    <p class="muted small">{{ current.fees ? t("workhours.settings.rateHint") : t("workhours.settings.noFees") }}</p>
    <h2 v-if="!look.local">{{ t("workhours.settings.link") }}</h2>
    <div v-if="!look.local" class="fields">
      <label class="field"><span>{{ t("workhours.settings.cancelHours") }}</span><input v-model.number="form.cancel_hours" type="number" min="0" max="720" required /></label>
      <label class="field"><span>{{ t("workhours.settings.linkDays") }}</span><input v-model.number="form.link_days" type="number" min="1" max="1825" required /></label>
    </div>
    <label v-if="!look.local" class="check"><input v-model="form.report_hours" type="checkbox" /> {{ t("workhours.settings.report") }}</label>
    <div class="actions">
      <button type="submit" class="primary" :disabled="busy || bad">{{ t("common.save") }}</button>
      <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
label.check {
  display: flex;
}
.small {
  font-size: 0.88rem;
}
</style>
