<script setup lang="ts">
// The Sports Badge on the coach's phone: the people of a group with their points, entering results and swimming for
// this and the last year. Badges given are the club's to note.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import BadgeEditor from "../badges/BadgeEditor.vue";
import PeopleTable from "../badges/PeopleTable.vue";
import type { BadgeApi, Standing, Suggestion } from "../badges/types";
import type { CoachAuth, CoachStart } from "./types";

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t } = useI18n();
const { error, run } = useAction();
const now = Number(props.start.today.slice(0, 4));
const year = ref(now);
const group = ref(props.start.groups[0]?.id ?? 0);
const data = ref<{ items: Standing[]; suggestions: Suggestion[] } | null>(null);
const open = ref<number | null>(null);
const person = computed(() => data.value?.items.find((s) => s.member_id === open.value));
const post = <T,>(path: string, body: object) => api.post<T>(`/public/coach/badges${path}`, { ...props.auth, ...body });
const load = () =>
  run(async () => {
    const asked = [year.value, group.value];
    const got = await post<{ items: Standing[]; suggestions: Suggestion[] }>("", { group_id: group.value, year: year.value });
    if (asked[0] === year.value && asked[1] === group.value) data.value = got; // not a late answer
  });
watch([year, group], () => {
  open.value = null;
  data.value = null;
  void load();
}, { immediate: true });
const coachApi: BadgeApi = {
  saveResult: (input) => post<Standing>("/result", input),
  deleteResult: (id) => post<Standing>("/result/delete", { id }),
  saveSwim: (input) => post<Standing>("/swim", input),
  deleteSwim: (id) => post<Standing>("/swim/delete", { id }),
};
</script>

<template>
  <div class="stack">
    <p class="muted">{{ t("badges.coachIntro") }}</p>
    <ErrorNote :error="error" />
    <div class="fields">
      <label v-if="start.groups.length > 1" class="field"><span>{{ t("badges.group") }}</span>
        <select v-model.number="group"><option v-for="g in start.groups" :key="g.id" :value="g.id">{{ g.name }}</option></select>
      </label>
      <label class="field"><span>{{ t("badges.year") }}</span>
        <select v-model.number="year"><option :value="now">{{ now }}</option><option :value="now - 1">{{ now - 1 }}</option></select>
      </label>
    </div>
    <BadgeEditor v-if="person && data" :key="person.member_id" v-reveal="person.member_id" :standing="person" :api="coachApi" :suggestions="data.suggestions" :today="start.today" @changed="load" @close="open = null" />
    <section v-if="data" class="card stack">
      <p v-if="!data.items.length" class="muted">{{ t("badges.nobodyInGroup") }}</p>
      <PeopleTable v-else :items="data.items" @open="open = $event.member_id" />
    </section>
  </div>
</template>
