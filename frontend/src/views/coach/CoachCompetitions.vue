<script setup lang="ts">
// The competitions part of the coach's link: competitions of the own groups, entering who starts and the results
// (until the club's days after a competition run out), teams, a new competition (if the club allows it) and the
// season's statistics of the own groups.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import EntryEditor from "../competitions/EntryEditor.vue";
import EventForm, { type EventInput } from "../competitions/EventForm.vue";
import { kindLabel, seasonName } from "../competitions/labels";
import type { CoachEventDetail, CompetitionEvent, EntryInput, Ranked, TeamInput } from "../competitions/types";
import type { CoachAuth, CoachStart } from "./types";

interface Listed extends CompetitionEvent {
  editable: boolean;
}
interface GroupStats {
  group_id: number;
  name: string;
  competitions: number;
  starts: number;
  medals: number[];
  pbs: number;
  ranking: Ranked[];
}

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const list = ref<{ items: Listed[]; may_add: boolean; kinds: string[]; levels: string[]; days: number } | null>(null);
const detail = ref<CoachEventDetail | null>(null);
const adding = ref(false);
const editing = ref(false);
const view = ref<"list" | "stats">("list");
const stats = ref<{ season: number; season_name: string; season_start: number; seasons: number[]; groups: GroupStats[] } | null>(null);
const season = ref<number | null>(null);
const groups = computed(() => props.start.groups.map((g) => ({ id: g.id, label: g.name })));

const post = <T,>(path: string, body: Record<string, unknown> = {}) => api.post<T>(`/public/coach/${path}`, { ...props.auth, ...body });
const loadList = () =>
  run(async () => {
    list.value = await post("competitions");
  });
const open = (id: number) =>
  run(async () => {
    detail.value = await post<CoachEventDetail>("competition", { event_id: id });
    editing.value = false;
  });
const loadStats = () =>
  run(async () => {
    stats.value = await post("competition/statistics", { season: season.value ?? undefined });
    season.value = stats.value?.season ?? null;
  });
onMounted(loadList);

const fresh = (): EventInput => ({
  name: "", start_date: props.start.today, end_date: null, place: "", kind: "", level: "", department_id: null,
  group_id: props.start.groups[0]?.id ?? null, results_public: false, note: "",
});
const asInput = (e: CompetitionEvent): EventInput => ({
  name: e.name, start_date: e.start_date, end_date: e.end_date, place: e.place, kind: e.kind, level: e.level,
  department_id: null, group_id: e.group_id, results_public: false, note: "",
});
const fields = (x: EventInput) => ({ name: x.name, start_date: x.start_date, end_date: x.end_date, place: x.place, kind: x.kind, level: x.level, group_id: x.group_id, note: x.note });
async function saveEvent(x: EventInput): Promise<void> {
  const got = await run(() => post<CoachEventDetail>("competition/save", { event_id: detail.value && editing.value ? detail.value.id : undefined, ...fields(x) }));
  if (!got) return;
  detail.value = got;
  adding.value = false;
  editing.value = false;
  await loadList();
}

const apply = async (work: () => Promise<CoachEventDetail>): Promise<boolean> => {
  const got = await run(work);
  if (!got) return false;
  detail.value = got;
  return true;
};
const saveEntry = (entry: EntryInput) => {
  const { fee, ...rest } = entry;
  void fee;
  return apply(() => post<CoachEventDetail>("competition/entry", { event_id: detail.value?.id, ...rest }));
};
const deleteEntry = (id: number) => apply(() => post<CoachEventDetail>("competition/entry/delete", { event_id: detail.value?.id, id }));
const saveTeam = (team: TeamInput) => apply(() => post<CoachEventDetail>("competition/team", { event_id: detail.value?.id, ...team }));
const deleteTeam = (id: number) => apply(() => post<CoachEventDetail>("competition/team/delete", { event_id: detail.value?.id, id }));
async function back(): Promise<void> {
  detail.value = null;
  await loadList();
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="detail">
      <button type="button" class="link" @click="back">{{ t("competitions.back") }}</button>
      <h2>{{ detail.name }}</h2>
      <p class="muted">{{ [formatDay(detail.start_date, locale), detail.place, kindLabel(t, detail.kind), detail.group_name].filter(Boolean).join(" · ") }}</p>
      <p v-if="!detail.editable" class="note">{{ t("competitions.coachTooOld", [list?.days ?? 0]) }}</p>
      <div v-else-if="!editing" class="actions"><button type="button" @click="editing = true">{{ t("competitions.edit") }}</button></div>
      <EventForm v-if="editing && list" :value="asInput(detail)" :kinds="list.kinds" :levels="list.levels" :groups="groups" :busy="busy" @save="saveEvent" @cancel="editing = false" />
      <EntryEditor :detail="detail" :disciplines="detail.disciplines" :editable="detail.editable" :busy="busy" :save-entry="saveEntry" :delete-entry="deleteEntry" :save-team="saveTeam" :delete-team="deleteTeam" />
    </template>
    <template v-else>
      <nav class="switch">
        <button type="button" :class="{ active: view === 'list' }" @click="view = 'list'">{{ t("competitions.tabs.events") }}</button>
        <button type="button" :class="{ active: view === 'stats' }" @click="view = 'stats'; loadStats()">{{ t("coachApp.tabs.stats") }}</button>
      </nav>
      <template v-if="view === 'list' && list">
        <div v-if="list.may_add && !adding" class="actions"><button type="button" class="primary" @click="adding = true">{{ t("competitions.add") }}</button></div>
        <EventForm v-if="adding" :value="fresh()" :kinds="list.kinds" :levels="list.levels" :groups="groups" :busy="busy" @save="saveEvent" @cancel="adding = false" />
        <p v-if="!list.items.length" class="muted">{{ t("competitions.none") }}</p>
        <button v-for="e in list.items" :key="e.id" type="button" class="event card" @click="open(e.id)">
          <strong>{{ e.name }}</strong>
          <span class="muted">{{ [formatDay(e.start_date, locale), e.place, e.group_name].filter(Boolean).join(" · ") }}</span>
          <span class="muted small">{{ [t("competitions.startsCount", e.entries), e.medals.some((m) => m) ? t("competitions.medalsShort", e.medals) : ""].filter(Boolean).join(" · ") }}</span>
        </button>
      </template>
      <template v-if="view === 'stats' && stats">
        <label class="field season">
          <span>{{ t("competitions.season") }}</span>
          <select v-model.number="season" @change="loadStats">
            <option v-for="y in stats.seasons" :key="y" :value="y">{{ seasonName(y, stats.season_start) }}</option>
          </select>
        </label>
        <section v-for="g in stats.groups" :key="g.group_id" class="card stack">
          <h3>{{ g.name }}</h3>
          <p class="muted">{{ t("competitions.groupLine", [g.competitions, g.starts, g.medals.join(" / "), g.pbs]) }}</p>
          <div v-if="g.ranking.length" class="scroll"><table class="plain">
            <thead><tr><th>{{ t("competitions.member") }}</th><th class="num">{{ t("competitions.starts") }}</th><th class="num">1.</th><th class="num">2.</th><th class="num">3.</th><th class="num">{{ t("competitions.pbs") }}</th></tr></thead>
            <tbody>
              <tr v-for="r in g.ranking" :key="r.member_id ?? 0">
                <td>{{ r.name }}</td>
                <td class="num">{{ r.starts }}</td>
                <td v-for="(m, i) in r.medals" :key="i" class="num">{{ m || "" }}</td>
                <td class="num">{{ r.pbs || "" }}</td>
              </tr>
            </tbody>
          </table></div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.event {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  white-space: normal;
  text-align: left;
  gap: 2px;
}
.small {
  font-size: 0.85rem;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
.switch {
  display: flex;
  gap: 6px;
}
.switch .active {
  border-color: var(--accent);
  font-weight: 600;
}
.season {
  max-width: 200px;
}
.scroll {
  overflow-x: auto;
}
.plain td:first-child {
  overflow-wrap: anywhere;
  min-width: 8em;
}
h2,
h3,
p,
.event {
  overflow-wrap: anywhere;
}
</style>
