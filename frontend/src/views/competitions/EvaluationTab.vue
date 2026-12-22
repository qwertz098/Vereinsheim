<script setup lang="ts">
// A season of the club, a department or a group: competitions, starts, medals, personal bests, the ranking of members
// and, on a click, a member's history with their personal bests; Excel and CSV.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import FileButton from "../pettycash/FileButton.vue";
import { formatDay } from "../../dates";
import { departmentOptions, groupOptions } from "../../structure";
import type { Structure } from "../../types";
import { seasonName } from "./labels";
import ResultCurve from "./ResultCurve.vue";
import type { CompetitionEvent, Entry, Ranked } from "./types";

interface Evaluation {
  season: number;
  season_name: string;
  events: CompetitionEvent[];
  competitions: number;
  starts: number;
  people: number;
  medals: number[];
  pbs: number;
  ranking: Ranked[];
}
interface History {
  name: string;
  starts: number;
  medals: number[];
  items: (Entry & { event_name: string; start_date: string; via_team: boolean })[];
  bests: { discipline_id: number; discipline_name: string; result: string; start_date: string; event_name: string; starts: number }[];
}

const { t, locale } = useI18n();
const { error, run } = useAction();
const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const departments = departmentOptions(structure);
const seasons = ref<number[]>([]);
const start = ref(1);
const season = ref<number | null>(null);
const scope = ref("");
const data = ref<Evaluation | null>(null);
const history = ref<History | null>(null);

const filter = () => {
  const [kind, id] = scope.value.split(":");
  return { season: season.value ?? undefined, department_id: kind === "d" ? Number(id) : undefined, group_id: kind === "g" ? Number(id) : undefined };
};
const load = () =>
  run(async () => {
    data.value = await api.get<Evaluation>("/competitions/evaluation", filter());
    history.value = null;
  });
const show = (memberId: number | null) =>
  memberId !== null &&
  run(async () => {
    history.value = await api.get<History>(`/competitions/members/${memberId}`);
  });
const body = (what: string, format: string) => ({ ...filter(), what, format });

onMounted(async () => {
  await run(async () => {
    const [st, ss] = await Promise.all([
      api.get<Structure>("/departments"),
      api.get<{ seasons: number[]; current: number; season_start: number }>("/competitions/seasons"),
    ]);
    structure.value = st;
    seasons.value = ss.seasons;
    start.value = ss.season_start;
    season.value = ss.current;
  });
});
watch([season, scope], load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="bar">
      <label class="field">
        <span>{{ t("competitions.season") }}</span>
        <select v-model.number="season"><option v-for="y in seasons" :key="y" :value="y">{{ seasonName(y, start) }}</option></select>
      </label>
      <label class="field">
        <span>{{ t("competitions.scope") }}</span>
        <select v-model="scope">
          <option value="">{{ t("competitions.wholeClub") }}</option>
          <optgroup v-if="departments.length" :label="t('competitions.departments')">
            <option v-for="d in departments" :key="d.id" :value="`d:${d.id}`">{{ d.label }}</option>
          </optgroup>
          <optgroup v-if="groups.length" :label="t('competitions.groups')">
            <option v-for="g in groups" :key="g.id" :value="`g:${g.id}`">{{ g.label }}</option>
          </optgroup>
        </select>
      </label>
    </div>
    <template v-if="data">
      <section class="card">
        <dl class="figures">
          <div><dt>{{ t("competitions.figCompetitions") }}</dt><dd>{{ data.competitions }}</dd></div>
          <div><dt>{{ t("competitions.figStarts") }}</dt><dd>{{ data.starts }}</dd></div>
          <div><dt>{{ t("competitions.figPeople") }}</dt><dd>{{ data.people }}</dd></div>
          <div><dt>{{ t("competitions.figMedals") }}</dt><dd>{{ data.medals.join(" / ") }}</dd></div>
          <div><dt>{{ t("competitions.figPbs") }}</dt><dd>{{ data.pbs }}</dd></div>
        </dl>
      </section>
      <section class="card stack">
        <h2>{{ t("competitions.ranking") }}</h2>
        <p v-if="!data.ranking.length" class="muted">{{ t("competitions.noStarts") }}</p>
        <div v-else class="scroll">
          <table class="plain">
            <thead>
              <tr>
                <th>{{ t("competitions.member") }}</th>
                <th class="num">{{ t("competitions.starts") }}</th>
                <th class="num">1.</th>
                <th class="num">2.</th>
                <th class="num">3.</th>
                <th class="num">{{ t("competitions.pbs") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in data.ranking" :key="r.member_id ?? 0">
                <td><button type="button" class="link" @click="show(r.member_id)">{{ r.name }}</button></td>
                <td class="num">{{ r.starts }}</td>
                <td v-for="(m, i) in r.medals" :key="i" class="num">{{ m || "" }}</td>
                <td class="num">{{ r.pbs || "" }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="actions">
          <FileButton path="/competitions/export" download="/competitions/downloads" :body="body('results', 'xlsx')" :label="t('competitions.fileResults')" @error="error = $event" />
          <FileButton path="/competitions/export" download="/competitions/downloads" :body="body('ranking', 'xlsx')" :label="t('competitions.fileRanking')" @error="error = $event" />
          <FileButton path="/competitions/export" download="/competitions/downloads" :body="body('results', 'csv')" :label="t('competitions.fileCsv')" @error="error = $event" />
        </div>
      </section>
      <section v-if="history" class="card stack">
        <h2>{{ history.name }}</h2>
        <p class="muted">{{ t("competitions.historyLine", [history.starts, history.medals.join(" / ")]) }}</p>
        <h3>{{ t("competitions.bests") }}</h3>
        <p v-if="!history.bests.length" class="muted">{{ t("competitions.noBests") }}</p>
        <ul class="plainlist">
          <li v-for="b in history.bests" :key="b.discipline_id">
            <strong>{{ b.discipline_name }}: {{ b.result }}</strong>
            <span class="muted"> · {{ formatDay(b.start_date, locale) }}, {{ b.event_name }} · {{ t("competitions.startsCount", b.starts) }}</span>
          </li>
        </ul>
        <ResultCurve :items="history.items" />
        <h3>{{ t("competitions.history") }}</h3>
        <ul class="plainlist">
          <li v-for="h in history.items" :key="h.id">
            {{ formatDay(h.start_date, locale) }} · {{ h.event_name }} · {{ h.discipline_name }}
            {{ h.via_team ? `(${h.name})` : "" }}
            · {{ h.place ? `${h.place}.` : t(`competitions.states.${h.state}`) }} {{ h.result }} {{ h.result ? h.unit : "" }}
            <strong v-if="h.pb" class="pb">{{ t("competitions.pb") }}</strong>
          </li>
        </ul>
      </section>
      <section class="card stack">
        <h2>{{ t("competitions.tabs.events") }}</h2>
        <ul class="plainlist">
          <li v-for="e in data.events" :key="e.id">
            <RouterLink :to="{ name: 'competitions', params: { tab: 'events' }, query: { event: String(e.id) } }">{{ e.name }}</RouterLink>
            <span class="muted"> · {{ formatDay(e.start_date, locale) }} · {{ t("competitions.startsCount", e.entries) }}</span>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.bar .field {
  flex: 1 1 160px;
  max-width: 280px;
}
.figures {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 12px;
  margin: 0;
}
.figures dt {
  color: var(--muted);
  font-size: 0.85rem;
}
.figures dd {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 600;
}
.scroll {
  overflow-x: auto;
}
.link {
  overflow-wrap: anywhere;
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
  white-space: normal;
  text-align: left;
}
.plainlist {
  margin: 0;
  padding-left: 1.2em;
  overflow-wrap: anywhere;
}
h2,
p {
  overflow-wrap: anywhere;
}
.pb {
  color: var(--ok);
  font-size: 0.8rem;
}
</style>
