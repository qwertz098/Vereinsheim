<script setup lang="ts">
// The club records: the best result per discipline, age class and category, who set it and who equalled it later.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";

interface Holder {
  entry_id: number;
  name: string;
  forgotten: boolean;
  team: boolean;
  event_name: string;
  start_date: string;
  first: boolean;
}
interface RecordRow {
  discipline_id: number;
  discipline_name: string;
  unit: string;
  age_class: string;
  category: string;
  result: string;
  holders: Holder[];
}

const { t, locale } = useI18n();
const { error, run } = useAction();
const items = ref<RecordRow[]>([]);
const byDiscipline = computed(() => {
  const out = new Map<string, RecordRow[]>();
  for (const r of items.value) out.set(r.discipline_name, [...(out.get(r.discipline_name) ?? []), r]);
  return [...out];
});
onMounted(() =>
  run(async () => {
    items.value = (await api.get<{ items: RecordRow[] }>("/competitions/records")).items;
  }),
);
const file = (format: string) => run(() => download("/competitions/export", { what: "records", format }));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("competitions.recordsIntro") }}</p>
    <p v-if="!items.length" class="muted">{{ t("competitions.noRecords") }}</p>
    <section v-for="[name, rows] in byDiscipline" :key="name" class="card stack">
      <h2>{{ name }}</h2>
      <ul class="records">
        <li v-for="r in rows" :key="`${r.age_class}|${r.category}`">
          <span class="cls">{{ [r.age_class || t("competitions.open"), r.category].filter(Boolean).join(" · ") }}</span>
          <strong class="res">{{ r.result }} {{ r.unit }}</strong>
          <span v-for="h in r.holders" :key="h.entry_id" class="holder">
            {{ h.name || t("competitions.deletedPerson") }}, {{ formatDay(h.start_date, locale) }}, {{ h.first ? h.event_name : `${h.event_name} (${t("competitions.equalled")})` }}
          </span>
        </li>
      </ul>
    </section>
    <div v-if="items.length" class="actions">
      <button type="button" @click="file('xlsx')">{{ t("competitions.fileRecords") }}</button>
      <button type="button" @click="file('csv')">{{ t("competitions.fileCsv") }}</button>
    </div>
  </div>
</template>

<style scoped>
.records {
  list-style: none;
  margin: 0;
  padding: 0;
}
.records li {
  display: grid;
  grid-template-columns: minmax(5em, auto) auto minmax(0, 1fr);
  gap: 4px 12px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.holder {
  grid-column: 3;
  overflow-wrap: anywhere;
}
.res {
  font-variant-numeric: tabular-nums;
}
@media (max-width: 600px) {
  .records li {
    grid-template-columns: 1fr auto;
  }
  .holder {
    grid-column: 1 / -1;
  }
}
</style>
