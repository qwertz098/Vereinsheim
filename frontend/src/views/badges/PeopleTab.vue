<script setup lang="ts">
// The Sports Badge of a year: everybody with an entry, or a whole group; somebody new through the search; and how many
// badges the club gave each year.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction, vReveal } from "../../composables";
import { todayIso } from "../../dates";
import { groupOptions } from "../../structure";
import type { Structure } from "../../types";
import BadgeEditor from "./BadgeEditor.vue";
import PeopleTable from "./PeopleTable.vue";
import { LEVELS, type BadgeApi, type Standing, type Suggestion } from "./types";

interface Overview { year: number; items: Standing[]; counts: { year: number; bronze: number; silver: number; gold: number }[]; suggestions: Suggestion[] }

const { t } = useI18n();
const { error, run } = useAction();
const today = todayIso();
const year = ref(Number(today.slice(0, 4)));
const group = ref<number | null>(null);
const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const data = ref<Overview | null>(null);
const open = ref<Standing | null>(null);
const years = computed(() => Array.from({ length: 6 }, (_, i) => Number(today.slice(0, 4)) - i));

const load = () =>
  run(async () => {
    const asked = [year.value, group.value];
    const got = await api.get<Overview>("/badges", { year: year.value, group_id: group.value ?? undefined });
    if (asked[0] === year.value && asked[1] === group.value) data.value = got; // not a late answer
  });
watch([year, group], () => {
  open.value = null;
  void load();
}, { immediate: true });
void run(async () => (structure.value = await api.get<Structure>("/departments")));
const pick = (id: number) => run(async () => (open.value = await api.get<Standing>(`/badges/people/${id}`, { year: year.value })));
async function changed(s: Standing): Promise<void> {
  // an entry for a day of another year is shown there
  open.value = s.year === year.value ? s : await api.get<Standing>(`/badges/people/${s.member_id}`, { year: year.value });
  await load();
}
const adminApi: BadgeApi = {
  saveResult: (input) => api.post<Standing>("/badges/results", input),
  deleteResult: (id) => api.del<Standing>(`/badges/results/${id}`),
  saveSwim: (input) => api.post<Standing>("/badges/swims", input),
  deleteSwim: (id) => api.del<Standing>(`/badges/swims/${id}`),
  saveAward: (input) => api.put<Standing>("/badges/awards", input),
  deleteAward: (id) => api.del<Standing>(`/badges/awards/${id}`),
};
</script>

<template>
  <div class="stack">
    <p class="muted">{{ t("badges.intro") }}</p>
    <ErrorNote :error="error" />
    <div class="fields">
      <label class="field"><span>{{ t("badges.year") }}</span>
        <select v-model.number="year"><option v-for="y in years" :key="y" :value="y">{{ y }}</option></select>
      </label>
      <label class="field"><span>{{ t("badges.group") }}</span>
        <select v-model="group">
          <option :value="null">{{ t("badges.everybody") }}</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.label }}</option>
        </select>
      </label>
      <MemberPicker :label="t('badges.pick')" @pick="pick($event.id)" />
    </div>
    <BadgeEditor v-if="open" :key="open.member_id" v-reveal="open.member_id" :standing="open" :api="adminApi" :suggestions="data?.suggestions ?? []" :today="today" @changed="changed" @close="open = null" />
    <section v-if="data" class="card stack">
      <h2>{{ t("badges.people", [data.year]) }}</h2>
      <p v-if="!data.items.length" class="muted">{{ t("badges.nobody") }}</p>
      <PeopleTable v-else :items="data.items" @open="open = $event" />
    </section>
    <section v-if="data?.counts.length" class="card stack">
      <h2>{{ t("badges.perYear") }}</h2>
      <div class="scroll">
        <table class="plain">
          <thead><tr><th>{{ t("badges.year") }}</th><th v-for="l in LEVELS" :key="l" class="num">{{ t(`badges.levels.${l}`) }}</th><th class="num">{{ t("badges.sum") }}</th></tr></thead>
          <tbody>
            <tr v-for="c in data.counts" :key="c.year"><td>{{ c.year }}</td><td v-for="l in LEVELS" :key="l" class="num">{{ c[l] }}</td><td class="num">{{ c.bronze + c.silver + c.gold }}</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.scroll {
  overflow-x: auto;
}
</style>
