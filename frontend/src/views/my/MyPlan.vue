<script setup lang="ts">
// The plan of a training as the coach opened it: its parts with their exercises, no notes.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { byPhase, phaseLabel } from "../training/labels";
import type { MyPlan } from "./training";

const props = defineProps<{ member: number; plan: number }>();
const { t } = useI18n();
const { error, run } = useAction();
const data = ref<MyPlan | null>(null);
const base = `/public/my/training/${props.member}/plans/${props.plan}`;
const phases = computed(() => byPhase(data.value?.parts ?? [], []));
onMounted(() => run(async () => (data.value = await api.get<MyPlan>(base))));
</script>

<template>
  <div class="stack plan">
    <ErrorNote :error="error" />
    <p v-if="data && !data.parts.length" class="muted">{{ t("my.training.planEmpty") }}</p>
    <section v-for="g in phases" :key="g.phase">
      <h4>{{ phaseLabel(t, g.phase) }}</h4>
      <ul>
        <li v-for="(p, n) in g.items" :key="n">
          <details v-if="p.description_html || p.links.length || p.equipment || p.picture_version">
            <summary>{{ p.title }} <span class="muted">({{ t("training.minutesShort", [p.minutes]) }})</span></summary>
            <img v-if="p.picture_version" :src="`/api/v1${base}/pictures/${p.exercise_id}?v=${p.picture_version}`" :alt="p.title" loading="lazy" />
            <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
            <div v-if="p.description_html" class="prose" v-html="p.description_html" />
            <p v-if="p.equipment"><strong>{{ t("training.equipment") }}:</strong> {{ p.equipment }}</p>
            <p v-for="l in p.links" :key="l"><a :href="l" target="_blank" rel="noopener noreferrer">{{ l }}</a></p>
          </details>
          <template v-else>{{ p.title }} <span class="muted">({{ t("training.minutesShort", [p.minutes]) }})</span></template>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.plan {
  border-top: 1px solid var(--line);
  padding-top: 8px;
  overflow-wrap: anywhere;
}
h4 {
  margin: 0 0 4px;
}
ul {
  margin: 0;
  padding-left: 1.2em;
}
li {
  margin-bottom: 6px;
}
img {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: var(--radius);
  margin: 8px 0;
}
</style>
