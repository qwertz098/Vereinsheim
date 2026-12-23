<script setup lang="ts">
// The club records: the best result per discipline, age class and category, who set it and who equalled it later.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import FileButton from "../pettycash/FileButton.vue";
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
  overall: boolean; // the best of all age classes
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
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("competitions.recordsIntro") }}</p>
    <p v-if="!items.length" class="muted">{{ t("competitions.noRecords") }}</p>
    <section v-for="[name, rows] in byDiscipline" :key="name" class="card stack">
      <h2>{{ name }}</h2>
      <ul class="list records">
        <li v-for="r in rows" :key="`${r.overall}|${r.age_class}|${r.category}`" :class="{ overall: r.overall }">
          <span class="cls">{{ [r.overall ? t("competitions.overall") : r.age_class, r.category].filter(Boolean).join(" · ") }}</span>
          <strong class="res">{{ r.result }} {{ r.unit }}</strong>
          <span v-for="h in r.holders" :key="h.entry_id" class="holder">
            {{ h.name || t("competitions.deletedPerson") }}, {{ formatDay(h.start_date, locale) }}, {{ h.first ? h.event_name : `${h.event_name} (${t("competitions.equalled")})` }}
          </span>
        </li>
      </ul>
    </section>
    <div v-if="items.length" class="actions">
      <FileButton path="/competitions/export" download="/competitions/downloads" :body="{ what: 'records', format: 'xlsx' }" :label="t('competitions.fileRecords')" @error="error = $event" />
      <FileButton path="/competitions/export" download="/competitions/downloads" :body="{ what: 'records', format: 'csv' }" :label="t('competitions.fileCsv')" @error="error = $event" />
    </div>
  </div>
</template>

<style scoped>
/* the columns of all lines stand under each other */
.records {
  display: grid;
  grid-template-columns: auto auto minmax(0, 1fr);
}
.records li {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  gap: 4px 12px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.holder {
  grid-column: 3;
  overflow-wrap: anywhere;
  min-width: 0;
}
.overall .cls {
  font-weight: 600;
}
h2 {
  overflow-wrap: anywhere;
}
.res {
  font-variant-numeric: tabular-nums;
  text-align: right;
}
.cls,
.res {
  overflow-wrap: anywhere;
  min-width: 0;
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
