<script setup lang="ts">
// One person's measured results as a line, a discipline at a time: from two results on. Used by the evaluation and the
// members' area; the results themselves stand in the list beside it.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { lineScale } from "../../chartScale";
import LineChart from "../../components/LineChart.vue";
import { formatDay } from "../../dates";
import { bestOf, curves, tickText, type Measured } from "./curves";

const props = defineProps<{ items: Measured[] }>();
const { t, locale } = useI18n();
const all = computed(() => curves(props.items));
const chosen = ref<number | null>(null);
const curve = computed(() => all.value.find((c) => c.id === chosen.value) ?? all.value[0]);
const scale = computed(() => {
  const values = curve.value?.points.map((p) => p.value) ?? [0];
  return lineScale(Math.min(...values), Math.max(...values), curve.value?.measure === "time");
});
const step = computed(() => (scale.value.ticks[1] ?? 1) - (scale.value.ticks[0] ?? 0));
</script>

<template>
  <section v-if="curve" class="stack">
    <h3>{{ t("competitions.curve") }}</h3>
    <label v-if="all.length > 1" class="field">
      <span>{{ t("competitions.discipline") }}</span>
      <select :value="curve.id" @change="chosen = Number(($event.target as HTMLSelectElement).value)">
        <option v-for="c in all" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
    </label>
    <p class="muted">{{ [all.length > 1 ? "" : curve.name, curve.unit && t("competitions.curveUnit", [curve.unit]), t(curve.better === "lower" ? "competitions.lowerBetter" : "competitions.higherBetter")].filter(Boolean).join(" · ") }}</p>
    <LineChart
      :key="curve.id" :points="curve.points" :scale="scale" :mark="bestOf(curve)" :tick="(v) => tickText(v, curve?.measure ?? '', step, locale)"
      :day="(d) => formatDay(d, locale)" :label="t('competitions.curveLabel', [curve.name])"
    />
  </section>
</template>

<style scoped>
p {
  overflow-wrap: anywhere;
}
</style>
