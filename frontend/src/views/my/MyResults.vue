<script setup lang="ts">
// The competitions of oneself or a child: what is coming, personal bests, the results as a line and as a list.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import ResultCurve from "../competitions/ResultCurve.vue";
import type { Entry } from "../competitions/types";
import type { PersonRef } from "./types";
import { useWho } from "./who";
import WhoSelect from "./WhoSelect.vue";

type MyStart = Omit<Entry, "fee" | "note"> & { event_name: string; start_date: string; end_date: string | null; place_name: string; via_team: boolean };
interface Results {
  member_id: number;
  coming: MyStart[];
  results: MyStart[];
  bests: { discipline_id: number; discipline_name: string; result: string; start_date: string; event_name: string; starts: number }[];
  starts: number;
  medals: number[];
}

const props = defineProps<{ people: PersonRef[] }>();
const { t, locale } = useI18n();
const { error, run } = useAction();
const who = useWho(() => props.people);
const data = ref<Results | null>(null);
watch(who, (id) => {
  data.value = null;
  void run(async () => {
    const got = await api.get<Results>(`/public/my/competitions/${id}`);
    if (got.member_id === who.value) data.value = got; // not a late answer for somebody chosen before
  });
}, { immediate: true });
const days = (s: MyStart) => [s.start_date, s.end_date].filter(Boolean).map((d) => formatDay(d, locale.value)).join(" – ");
const result = (s: MyStart) => [s.place ? t("my.results.place", [s.place]) : s.state === "started" ? "" : t(`competitions.states.${s.state}`), s.result && [s.result, s.unit].filter(Boolean).join(" ")].filter(Boolean).join(" · ");
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.competitions") }}</h1>
    <WhoSelect v-model="who" :people="people" />
    <ErrorNote :error="error" />
    <template v-if="data">
      <section v-if="data.coming.length" class="card stack">
        <h2>{{ t("my.results.coming") }}</h2>
        <article v-for="s in data.coming" :key="s.id">
          <h3>{{ s.event_name }}</h3>
          <p class="muted">{{ [days(s), s.place_name, s.discipline_name, s.via_team ? s.name : "", t(`competitions.states.${s.state}`)].filter(Boolean).join(" · ") }}</p>
        </article>
      </section>
      <section v-if="data.bests.length" class="card stack">
        <h2>{{ t("competitions.bests") }}</h2>
        <dl class="bests">
          <div v-for="b in data.bests" :key="b.discipline_id">
            <dt>{{ b.discipline_name }}</dt>
            <dd>{{ b.result }}</dd>
            <dd class="muted">{{ formatDay(b.start_date, locale) }}, {{ b.event_name }}</dd>
          </div>
        </dl>
        <ResultCurve :items="data.results" />
      </section>
      <section class="card stack">
        <h2>{{ t("my.results.all") }}</h2>
        <p v-if="data.starts" class="muted">{{ t("competitions.historyLine", [data.starts, data.medals.join(" / ")]) }}</p>
        <p v-if="!data.results.length" class="muted">{{ t("my.results.none") }}</p>
        <article v-for="s in data.results" :key="s.id">
          <h3>{{ s.event_name }} <span v-if="s.pb" class="state paid">{{ t("my.results.pb") }}</span></h3>
          <p>{{ [s.discipline_name, s.via_team ? s.name : "", result(s)].filter(Boolean).join(" · ") }}</p>
          <p class="muted">{{ [days(s), s.age_class].filter(Boolean).join(" · ") }}</p>
        </article>
      </section>
    </template>
  </div>
</template>

<style scoped>
article,
.bests > div {
  overflow-wrap: anywhere;
}
article > * {
  margin: 0 0 2px;
}
.bests {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
  margin: 0;
}
.bests dt {
  color: var(--muted);
}
.bests dd {
  margin: 0;
}
.bests dd:not(.muted) {
  font-size: 1.3rem;
  font-weight: 600;
}
.bests dd.muted {
  font-size: 0.85rem;
}
</style>
