<script setup lang="ts">
// The results of a competition on its date's page (module "competitions", when the club shows them): members named
// only with their consent, everybody else as "participant" (backend app/competitions/public.py).
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import { formatValue } from "../../views/competitions/labels";

interface Result {
  name: string; // "" when not named
  team: boolean;
  discipline: string;
  measure: string;
  decimals: number;
  unit: string;
  category: string;
  age_class: string;
  place: number | null;
  value: number | null;
  medal: number;
}

const props = defineProps<{ eventId: number }>();
const { t, locale } = useI18n();
const shown = (r: Result) => {
  const text = formatValue(r.value, r.measure, r.decimals, locale.value);
  return text && r.unit ? `${text} ${r.unit}` : text;
};
const data = ref<{ shown: boolean; items: Result[] } | null>(null);
watch(
  () => props.eventId,
  async (id) => {
    try {
      data.value = await api.get<{ shown: boolean; items: Result[] }>(`/public/competitions/results/${id}`);
    } catch {
      data.value = null; // no results to show: the page stays as it is
    }
  },
  { immediate: true },
);
const blocks = computed(() => {
  const out: { key: string; items: Result[] }[] = [];
  for (const r of data.value?.items ?? []) {
    const key = [r.discipline, r.category].filter(Boolean).join(" · ");
    const last = out[out.length - 1];
    if (last && last.key === key) last.items.push(r);
    else out.push({ key, items: [r] });
  }
  return out;
});
</script>

<template>
  <section v-if="data?.shown && data.items.length" class="results">
    <h2>{{ t("site.results") }}</h2>
    <div v-for="b in blocks" :key="b.key">
      <h3 v-if="b.key">{{ b.key }}</h3>
      <ol class="list">
        <li v-for="(r, i) in b.items" :key="i">
          <span class="place">{{ r.place ? `${r.place}.` : "" }}</span>
          <span class="who">{{ r.name || (r.team ? t("site.team") : t("site.participant")) }}<span v-if="r.age_class" class="muted"> · {{ r.age_class }}</span></span>
          <span class="res">{{ shown(r) }}</span>
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.results {
  margin-top: 24px;
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.list li {
  display: grid;
  grid-template-columns: minmax(2.5em, auto) minmax(0, 1fr) auto;
  gap: 8px;
  padding: 4px 0;
  border-bottom: 1px solid var(--line, #ddd);
}
.who {
  overflow-wrap: anywhere;
}
.res {
  font-variant-numeric: tabular-nums;
}
h3 {
  font-size: 1rem;
  margin: 12px 0 4px;
}
</style>
