<script setup lang="ts">
// Settings of the training plan: categories and phases (shipped names in the reader's language, the club's own as
// they are), what coaches may do and for which days, and the participants' anonymous feedback.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { categoryLabel, phaseLabel } from "./labels";
import type { Settings } from "./types";
import { look } from "../../theme";

const { t } = useI18n();
const { error, busy, done, run } = useAction();
const s = ref<Settings | null>(null);
const categories = ref("");
const phases = ref("");
function fill(v: Settings): void {
  s.value = v;
  categories.value = v.categories.join("\n");
  phases.value = v.phases.join("\n");
}
const lines = (text: string) => text.split("\n").map((x) => x.trim()).filter(Boolean);
onMounted(() => run(async () => fill(await api.get<Settings>("/training/settings"))).then(() => (done.value = false)));
const save = () =>
  run(async () => {
    if (!s.value) return;
    fill(await api.patch<Settings>("/training/settings", { ...s.value, categories: lines(categories.value), phases: lines(phases.value) }));
  });
</script>

<template>
  <form v-if="s" class="stack" @submit.prevent="save">
    <ErrorNote :error="error" />
    <section class="card stack">
      <h2>{{ t("training.listsTitle") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("training.categoriesLabel") }}</span>
          <textarea v-model="categories" rows="7" />
          <small class="muted">{{ t("common.shownAs", [s.categories.map((k) => categoryLabel(t, k)).join(", ")]) }}</small>
        </label>
        <label class="field">
          <span>{{ t("training.phasesLabel") }}</span>
          <textarea v-model="phases" rows="7" />
          <small class="muted">{{ t("common.shownAs", [s.phases.map((k) => phaseLabel(t, k)).join(", ")]) }}</small>
        </label>
      </div>
      <p class="muted small">{{ t("training.listsHint") }}</p>
    </section>
    <section class="card stack">
      <h2>{{ t("training.coachesTitle") }}</h2>
      <label class="check"><input v-model="s.coach_access" type="checkbox" /> {{ t("training.coachAccess") }}</label>
      <div class="fields">
        <label class="field"><span>{{ t("training.daysBack") }}</span><input v-model.number="s.coach_days_back" type="number" min="0" max="60" /></label>
        <label class="field"><span>{{ t("training.daysAhead") }}</span><input v-model.number="s.coach_days_ahead" type="number" min="0" max="60" /></label>
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("training.participantsTitle") }}</h2>
      <p class="muted">{{ t("training.participantsIntro") }}</p>
      <label v-if="!look.local" class="check"><input v-model="s.participant_feedback" type="checkbox" /> {{ t("training.participantFeedback") }}</label>
      <div class="fields">
        <label class="field">
          <span>{{ t("training.who") }}</span>
          <select v-model="s.feedback_who">
            <option v-for="w in ['participants', 'parents', 'both']" :key="w" :value="w">{{ t(`training.whoOptions.${w}`) }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("training.minAgeFeedback") }}</span><input v-model.number="s.feedback_min_age" type="number" min="6" max="21" /></label>
        <label class="field"><span>{{ t("training.feedbackDays") }}</span><input v-model.number="s.feedback_days" type="number" min="1" max="30" /></label>
        <label class="field"><span>{{ t("training.minAnswers") }}</span><input v-model.number="s.min_answers" type="number" min="2" max="20" /></label>
      </div>
    </section>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <span v-if="done" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
</template>

<style scoped>
.small {
  font-size: 0.85rem;
}
</style>
