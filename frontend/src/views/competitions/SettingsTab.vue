<script setup lang="ts">
// Settings of competitions: kinds and levels, age classes and how the age is counted, the season's first month, what
// coaches may do, and the consent topic for naming members in results on the website (chosen by whoever manages
// consents).
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import { kindLabel, levelLabel } from "./labels";
import type { Settings } from "./types";
import WbIcon from "../../components/WbIcon.vue";

const { t, locale } = useI18n();
const s = ref<Settings | null>(null);
const kinds = ref("");
const levels = ref("");
const { error, busy, done, run } = useAction();

function fill(v: Settings): void {
  s.value = v;
  kinds.value = v.kinds.join("\n");
  levels.value = v.levels.join("\n");
}
const lines = (text: string) => text.split("\n").map((x) => x.trim()).filter(Boolean);
const load = () => run(async () => fill(await api.get<Settings>("/competitions/settings"))).then(() => (done.value = false));
const save = () =>
  run(async () => {
    if (!s.value) return;
    const { age_basis, age_classes, season_start, coach_entries, coach_events, coach_days } = s.value;
    fill(await api.patch<Settings>("/competitions/settings", {
      kinds: lines(kinds.value), levels: lines(levels.value), age_basis, season_start, coach_entries, coach_events, coach_days,
      age_classes: age_classes.map((c) => ({ name: c.name.trim(), min_age: c.min_age === null || String(c.min_age) === "" ? null : Number(c.min_age), max_age: c.max_age === null || String(c.max_age) === "" ? null : Number(c.max_age) })),
    }));
  });
const setTopic = (topic: string | null) => run(async () => fill(await api.patch<Settings>("/competitions/settings/topic", { results_topic: topic })));
const fromTemplate = () => run(async () => fill(await api.post<Settings>("/competitions/settings/topic/from-template", {})));
const monthName = (m: number) => new Intl.DateTimeFormat(locale.value, { month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, m - 1, 1)));
onMounted(load);
</script>

<template>
  <div v-if="s" class="stack">
    <ErrorNote :error="error" />
    <form class="card stack" @submit.prevent="save">
      <h2>{{ t("competitions.settingsTitle") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("competitions.kindsLabel") }}</span>
          <textarea v-model="kinds" rows="6" />
          <small class="muted">{{ t("common.shownAs", [s.kinds.map((k) => kindLabel(t, k)).join(", ")]) }}</small>
        </label>
        <label class="field">
          <span>{{ t("competitions.levelsLabel") }}</span>
          <textarea v-model="levels" rows="6" />
          <small class="muted">{{ t("common.shownAs", [s.levels.map((k) => levelLabel(t, k)).join(", ")]) }}</small>
        </label>
      </div>
      <p class="muted small">{{ t("competitions.listsHint") }}</p>
      <label class="field narrow">
        <span>{{ t("competitions.seasonStart") }}</span>
        <select v-model.number="s.season_start"><option v-for="m in 12" :key="m" :value="m">{{ monthName(m) }}</option></select>
      </label>
      <h3>{{ t("competitions.ageClasses") }}</h3>
      <label class="field basis">
        <span>{{ t("competitions.ageBasis") }}</span>
        <select v-model="s.age_basis">
          <option value="year">{{ t("competitions.basisYear") }}</option>
          <option value="day">{{ t("competitions.basisDay") }}</option>
        </select>
      </label>
      <div class="classes">
        <div v-for="(c, i) in s.age_classes" :key="i" class="cls">
          <label class="field"><span>{{ t("competitions.className") }}</span><input v-model="c.name" required maxlength="40" /></label>
          <label class="field"><span>{{ t("competitions.fromAge") }}</span><input v-model.number="c.min_age" type="number" min="0" max="120" /></label>
          <label class="field"><span>{{ t("competitions.toAge") }}</span><input v-model.number="c.max_age" type="number" min="0" max="120" /></label>
          <button type="button" :aria-label="t('competitions.removeClass', [c.name])" @click="s.age_classes.splice(i, 1)"><WbIcon name="close" /></button>
        </div>
      </div>
      <div><button type="button" @click="s.age_classes.push({ name: '', min_age: null, max_age: null })">{{ t("competitions.addClass") }}</button></div>
      <h3>{{ t("competitions.coaches") }}</h3>
      <div class="checks">
        <label class="check"><input v-model="s.coach_entries" type="checkbox" /> {{ t("competitions.coachEntries") }}</label>
        <label class="check"><input v-model="s.coach_events" type="checkbox" /> {{ t("competitions.coachEvents") }}</label>
      </div>
      <label class="field narrow"><span>{{ t("competitions.coachDays") }}</span><input v-model.number="s.coach_days" type="number" min="0" max="365" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="done" class="muted">{{ t("common.saved") }}</span>
      </div>
    </form>
    <section class="card stack">
      <h2>{{ t("competitions.websiteTitle") }}</h2>
      <p class="muted">{{ t("competitions.websiteIntro") }}</p>
      <p v-if="!s.results_ok" class="note warn">{{ t("competitions.noTopic") }}</p>
      <template v-if="can('members')">
        <label class="field">
          <span>{{ t("competitions.topic") }}</span>
          <select :value="s.results_topic ?? ''" @change="setTopic(($event.target as HTMLSelectElement).value || null)">
            <option value="">{{ t("competitions.noTopicChoice") }}</option>
            <option v-for="c in s.choices" :key="c.topic" :value="c.topic">{{ c.title }}</option>
          </select>
        </label>
        <div v-if="!s.results_ok" class="actions"><button type="button" class="wrap" :disabled="busy" @click="fromTemplate">{{ t("competitions.fromTemplate") }}</button></div>
      </template>
    </section>
  </div>
  <ErrorNote v-else :error="error" />
</template>

<style scoped>
.wrap {
  white-space: normal;
  text-align: left;
  padding-block: 6px;
}
.basis {
  max-width: 480px;
}
/* the first row names the columns for all */
.cls + .cls .field > span {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
.small {
  font-size: 0.85rem;
}
.classes {
  max-width: 560px;
}
.classes .cls + .cls {
  margin-top: 6px;
}
.checks {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cls {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr) auto;
  gap: 8px;
  align-items: end;
}
</style>
