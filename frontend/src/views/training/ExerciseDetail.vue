<script setup lang="ts">
// One exercise as coaches and the board read it: picture, description (Markdown made safe on the server), minutes,
// intensity, equipment, ages, tags and links (videos are linked, never embedded).
import { useI18n } from "vue-i18n";

import { categoryLabel } from "./labels";
import type { Exercise } from "./types";

defineProps<{ exercise: Exercise; picture?: string }>();
const emit = defineEmits<{ close: [] }>();
const { t } = useI18n();
const ages = (e: Exercise) =>
  e.min_age !== null && e.max_age !== null ? t("training.agesFromTo", [e.min_age, e.max_age])
    : e.min_age !== null ? t("training.agesFrom", [e.min_age]) : e.max_age !== null ? t("training.agesTo", [e.max_age]) : "";
</script>

<template>
  <section class="card stack exercise">
    <div class="top">
      <h3>{{ exercise.title }}</h3>
      <button type="button" @click="emit('close')">{{ t("common.close") }}</button>
    </div>
    <img v-if="picture" :src="picture" :alt="exercise.title" class="picture" />
    <p class="muted">
      {{ [categoryLabel(t, exercise.category), exercise.minutes ? t("training.minutesShort", [exercise.minutes]) : "",
          exercise.intensity ? t(`training.intensities.${exercise.intensity}`) : "", ages(exercise), exercise.department_name,
          exercise.discipline_name].filter(Boolean).join(" · ") }}
    </p>
    <p v-if="exercise.equipment"><strong>{{ t("training.equipment") }}:</strong> {{ exercise.equipment }}</p>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
    <div v-if="exercise.description_html" class="text" v-html="exercise.description_html" />
    <p v-if="exercise.tags.length" class="muted">{{ exercise.tags.join(", ") }}</p>
    <ul v-if="exercise.links.length" class="links">
      <li v-for="l in exercise.links" :key="l"><a :href="l" target="_blank" rel="noopener noreferrer">{{ l }}</a></li>
    </ul>
  </section>
</template>

<style scoped>
.top {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: flex-start;
}
h3 {
  flex: 1 1 auto;
  min-width: 0;
}
h3,
.text,
.links a,
p {
  overflow-wrap: anywhere;
}
.picture {
  max-width: 100%;
  height: auto;
  border-radius: 6px;
}
.links {
  margin: 0;
  padding-left: 1.2em;
}
</style>
