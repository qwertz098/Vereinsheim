<script setup lang="ts">
// The training page: the coming four weeks with "cannot come", the last four with what was entered, and how often
// somebody was there this year and the last.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import SessionRow from "./SessionRow.vue";
import { loadTraining, tellAbsence, type MySession, type MyTraining } from "./training";
import type { PersonRef } from "./types";
import { useWho } from "./who";
import WhoSelect from "./WhoSelect.vue";

const props = defineProps<{ people: PersonRef[] }>();
const { t } = useI18n();
const { error, busy, run } = useAction();
const who = useWho(() => props.people);
const data = ref<MyTraining | null>(null);
const take = (got: MyTraining) => {
  if (got.member_id === who.value) data.value = got; // not a late answer for somebody chosen before
};
watch(who, (id) => {
  data.value = null;
  void run(async () => take(await loadTraining(id)));
}, { immediate: true });
const tell = (s: MySession, absent: boolean) =>
  run(async () => {
    const id = who.value;
    try {
      take(await tellAbsence(id, s, absent));
    } catch (err) {
      take(await loadTraining(id)); // refused: show what holds now (cancelled meanwhile, begun)
      throw err;
    }
  });
const years = computed(() => [...new Set((data.value?.counts ?? []).map((c) => c.year))]);
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.attendance") }}</h1>
    <WhoSelect v-model="who" :people="people" />
    <ErrorNote :error="error" />
    <template v-if="data">
      <section class="card stack">
        <h2>{{ t("my.training.coming") }}</h2>
        <p v-if="data.can_tell && data.coming.length" class="muted">{{ t("my.training.hint") }}</p>
        <p v-if="!data.coming.length" class="muted">{{ t("my.training.none") }}</p>
        <SessionRow v-for="s in data.coming" :key="s.key" :session="s" :member="data.member_id" :busy="busy" @tell="tell(s, $event)" />
      </section>
      <section v-if="data.counts.length" class="card stack">
        <h2>{{ t("my.training.counts") }}</h2>
        <div v-for="y in years" :key="y" class="scroll">
          <table class="plain">
            <caption>{{ y }}</caption>
            <thead>
              <tr>
                <th>{{ t("my.training.group") }}</th>
                <th class="num">{{ t("my.training.status.present") }}</th>
                <th class="num">{{ t("my.training.status.excused") }}</th>
                <th class="num">{{ t("my.training.status.absent") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in data.counts.filter((x) => x.year === y)" :key="c.group_id">
                <td>{{ c.group_name }}</td>
                <td class="num">{{ c.present }}</td>
                <td class="num">{{ c.excused }}</td>
                <td class="num">{{ c.absent }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <section v-if="data.past.length" class="card stack">
        <h2>{{ t("my.training.past") }}</h2>
        <SessionRow v-for="s in data.past" :key="s.key" :session="s" :member="data.member_id" />
      </section>
    </template>
  </div>
</template>

<style scoped>
caption {
  text-align: left;
  font-weight: 600;
  padding-bottom: 4px;
}
.scroll {
  overflow-x: auto;
}
td {
  overflow-wrap: anywhere;
}
</style>
