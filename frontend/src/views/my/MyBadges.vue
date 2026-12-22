<script setup lang="ts">
// The Sports Badge of oneself or a child: what is reached this year, what is missing, earlier badges.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import StandingCard from "../badges/StandingCard.vue";
import type { Standing } from "../badges/types";
import type { PersonRef } from "./types";
import { useWho } from "./who";
import WhoSelect from "./WhoSelect.vue";

const props = defineProps<{ people: PersonRef[] }>();
const { t, locale } = useI18n();
const { error, run } = useAction();
const who = useWho(() => props.people);
const now = Number(todayIso().slice(0, 4));
const year = ref(now);
const data = ref<Standing | null>(null);
const years = computed(() => [...new Set([now, ...(data.value?.years ?? []), year.value])].toSorted((a, b) => b - a));
watch(who, () => (year.value = now));
watch([who, year], ([id, y], before) => {
  if (id !== before[0]) data.value = null;
  void run(async () => {
    const got = await api.get<Standing>(`/public/my/badges/${id}`, { year: y });
    if (got.member_id === who.value && got.year === year.value) data.value = got; // not a late answer
  });
}, { immediate: true });
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.badges") }}</h1>
    <WhoSelect v-model="who" :people="people" />
    <ErrorNote :error="error" />
    <template v-if="data">
      <label v-if="years.length > 1" class="field">
        <span>{{ t("badges.year") }}</span>
        <select v-model.number="year"><option v-for="y in years" :key="y" :value="y">{{ y }}</option></select>
      </label>
      <section class="card stack">
        <h2>{{ t("badges.standOf", [data.year]) }}</h2>
        <StandingCard :standing="data" />
        <p class="muted">{{ t("badges.memberHint") }}</p>
      </section>
      <section v-if="data.areas.some((a) => a.results.length)" class="card stack">
        <h2>{{ t("badges.results") }}</h2>
        <ul>
          <template v-for="a in data.areas" :key="a.area">
            <li v-for="r in a.results" :key="r.id">
              {{ t(`badges.areas.${a.area}`) }} · {{ [r.discipline, r.result].filter(Boolean).join(": ") }}
              <span class="muted">({{ formatDay(r.day, locale) }}, {{ r.points ? t("badges.points", r.points) : t("badges.notYet") }})</span>
            </li>
          </template>
        </ul>
      </section>
      <section v-if="data.awards.length" class="card stack">
        <h2>{{ t("badges.awards") }}</h2>
        <p class="muted">{{ t("badges.count", data.awards.length) }}</p>
        <ul><li v-for="a in data.awards" :key="a.id">{{ a.year }}: {{ t(`badges.levels.${a.level}`) }}</li></ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
ul {
  margin: 0;
  padding-left: 1.2em;
  overflow-wrap: anywhere;
}
</style>
