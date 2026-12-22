<script setup lang="ts">
// On the start page: the next training of everybody one looks after, with "cannot come".
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import SessionRow from "./SessionRow.vue";
import { loadTraining, nextOf, tellAbsence, type MySession, type MyTraining } from "./training";
import type { PersonRef } from "./types";

const props = defineProps<{ people: PersonRef[] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();
const all = ref<Record<number, MyTraining>>({});
onMounted(() => run(async () => {
  for (const got of await Promise.all(props.people.map((p) => loadTraining(p.id)))) all.value[got.member_id] = got;
}));
const tell = (member: number, s: MySession, absent: boolean) => 
  run(async () => {
    try {
      all.value[member] = await tellAbsence(member, s, absent);
    } catch (err) {
      all.value[member] = await loadTraining(member); // refused: show what holds now
      throw err;
    }
  });
</script>

<template>
  <section class="card stack">
    <h2>{{ t("my.training.next") }}</h2>
    <ErrorNote :error="error" />
    <template v-for="p in people" :key="p.id">
      <SessionRow v-for="s in nextOf(all[p.id]?.coming ?? [])" :key="s.key" :session="s" :member="p.id" :name="people.length > 1 || !p.me ? p.first_name : ''" :busy="busy" @tell="tell(p.id, s, $event)" />
    </template>
    <p v-if="Object.keys(all).length && !people.some((p) => all[p.id]?.coming.length)" class="muted">{{ t("my.training.none") }}</p>
    <RouterLink :to="{ name: 'my', params: { tab: 'attendance' } }">{{ t("my.training.all") }}</RouterLink>
  </section>
</template>
