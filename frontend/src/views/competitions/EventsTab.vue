<script setup lang="ts">
// Competitions of a season with a new one; one competition (?event=<id>) with its fields, result list, teams and the
// link to a date of the website's calendar.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { modules } from "../../modules";
import { departmentOptions, groupOptions } from "../../structure";
import type { Structure } from "../../types";
import WbIcon from "../../components/WbIcon.vue";
import EntryEditor from "./EntryEditor.vue";
import EventForm, { type EventInput } from "./EventForm.vue";
import { kindLabel, levelLabel, seasonName } from "./labels";
import type { AdminEvent, CompetitionEvent, Discipline, EntryInput, PersonRef, Settings, TeamInput } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();

const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const departments = departmentOptions(structure);
const settings = ref<Settings | null>(null);
const disciplines = ref<Discipline[]>([]);
const seasons = ref<number[]>([]);
const season = ref<number | null>(null);
const groupFilter = ref<number | null>(null);
const list = ref<CompetitionEvent[]>([]);
const adding = ref(false);
const editing = ref(false);
const detail = ref<AdminEvent | null>(null);
const calendarChoices = ref<{ id: number; title: string; start_date: string; status: string; taken: boolean }[]>([]);

const eventId = computed(() => (typeof route.query.event === "string" ? Number(route.query.event) : null));
const fresh = (): EventInput => ({
  name: "", start_date: todayIso(), end_date: null, place: "", kind: "", level: "", department_id: null,
  group_id: groupFilter.value, results_public: false, note: "",
});
const asInput = (e: CompetitionEvent): EventInput => ({
  name: e.name, start_date: e.start_date, end_date: e.end_date, place: e.place, kind: e.kind, level: e.level,
  department_id: e.department_id, group_id: e.group_id, results_public: e.results_public, note: e.note ?? "",
});
const days = (e: CompetitionEvent) =>
  e.end_date ? `${formatDay(e.start_date, locale.value)} – ${formatDay(e.end_date, locale.value)}` : formatDay(e.start_date, locale.value);

async function loadList(): Promise<void> {
  await run(async () => {
    const answer = await api.get<{ season: number; items: CompetitionEvent[] }>("/competitions/events", {
      season: season.value ?? undefined, group_id: groupFilter.value ?? undefined,
    });
    season.value = answer.season;
    list.value = answer.items;
  });
}

async function loadDetail(): Promise<void> {
  if (eventId.value === null) {
    detail.value = null;
    return;
  }
  await run(async () => {
    detail.value = await api.get<AdminEvent>(`/competitions/events/${eventId.value}`);
  });
  editing.value = false;
  calendarChoices.value = [];
}

onMounted(async () => {
  await run(async () => {
    const [st, se, di, ss] = await Promise.all([
      api.get<Structure>("/departments"),
      api.get<Settings>("/competitions/settings"),
      api.get<{ items: Discipline[] }>("/competitions/disciplines"),
      api.get<{ seasons: number[]; current: number }>("/competitions/seasons"),
    ]);
    structure.value = st;
    settings.value = se;
    disciplines.value = di.items;
    seasons.value = ss.seasons;
    season.value = ss.current;
  });
  await Promise.all([loadList(), loadDetail()]);
});
watch([season, groupFilter], loadList);
watch(eventId, loadDetail);

const open = (id: number | null) => router.push({ query: id === null ? {} : { event: String(id) } });

async function create(input: EventInput): Promise<void> {
  const made = await run(() => api.post<AdminEvent>("/competitions/events", input));
  if (!made) return;
  adding.value = false;
  await loadList();
  await open(made.id);
}
async function update(input: EventInput): Promise<void> {
  if (!detail.value) return;
  const saved = await run(() => api.post<AdminEvent>("/competitions/events", { id: detail.value?.id, ...input }));
  if (saved) {
    detail.value = saved;
    editing.value = false;
    await loadList();
  }
}
async function removeEvent(): Promise<void> {
  if (!detail.value) return;
  const id = detail.value.id;
  if ((await run(() => api.del(`/competitions/events/${id}`))) === undefined) return;
  await open(null);
  await loadList();
}

const apply = async (work: () => Promise<AdminEvent>): Promise<boolean> => {
  const got = await run(work);
  if (!got) return false;
  detail.value = got;
  return true;
};
const saveEntry = (entry: EntryInput) => apply(() => api.post<AdminEvent>("/competitions/entries", { event_id: detail.value?.id, ...entry }));
const deleteEntry = (id: number) => apply(() => api.post<AdminEvent>("/competitions/entries/delete", { event_id: detail.value?.id, id }));
const saveTeam = (team: TeamInput) => apply(() => api.post<AdminEvent>("/competitions/teams", { event_id: detail.value?.id, ...team }));
const deleteTeam = (id: number) => apply(() => api.post<AdminEvent>("/competitions/teams/delete", { event_id: detail.value?.id, id }));
const search = async (q: string): Promise<PersonRef[]> =>
  (await api.get<{ items: PersonRef[] }>("/competitions/people", { event_id: detail.value?.id, q })).items;

// Making a date offers the dates on the same days first; a date far from the competition is linked only when confirmed
// (the server answers comp_calendar_overlap / comp_calendar_far; the button below sends `anyway` then).
const pending = ref<{ code: string; body: Record<string, unknown> } | null>(null);
async function calendar(body: Record<string, unknown>): Promise<void> {
  pending.value = null;
  try {
    detail.value = await api.post<AdminEvent>(`/competitions/events/${detail.value?.id}/calendar`, body);
    calendarChoices.value = [];
    error.value = null;
  } catch (err) {
    if (err instanceof ApiError && (err.code === "comp_calendar_overlap" || err.code === "comp_calendar_far")) {
      pending.value = { code: err.code, body };
      if (err.code === "comp_calendar_overlap") await chooseDate();
      error.value = err;
      return;
    }
    error.value = err;
  }
}
const chooseDate = () =>
  run(async () => {
    calendarChoices.value = (await api.get<{ items: typeof calendarChoices.value }>(`/competitions/events/${detail.value?.id}/calendar`)).items;
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="eventId === null">
      <div class="bar">
        <label class="field">
          <span>{{ t("competitions.season") }}</span>
          <select v-model.number="season">
            <option v-for="y in seasons" :key="y" :value="y">{{ seasonName(y, settings?.season_start ?? 1) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("competitions.group") }}</span>
          <select v-model="groupFilter">
            <option :value="null">{{ t("competitions.allGroups") }}</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.label }}</option>
          </select>
        </label>
        <button v-if="!adding" type="button" class="primary" @click="adding = true">{{ t("competitions.add") }}</button>
      </div>
      <EventForm v-if="adding && settings" :value="fresh()" :kinds="settings.kinds" :levels="settings.levels" :groups="groups" :departments="departments" admin :busy="busy" @save="create" @cancel="adding = false" />
      <p v-if="!list.length" class="muted">{{ t("competitions.none") }}</p>
      <ul class="events">
        <li v-for="e in list" :key="e.id">
          <RouterLink :to="{ query: { event: String(e.id) } }" class="event card">
            <strong>{{ e.name }}</strong>
            <span class="muted">{{ [days(e), e.place, kindLabel(t, e.kind), levelLabel(t, e.level), e.group_name].filter(Boolean).join(" · ") }}</span>
            <span class="muted small">
              {{ [t("competitions.startsCount", e.entries), e.medals.some((m) => m) ? t("competitions.medalsShort", e.medals) : ""].filter(Boolean).join(" · ") }}
            </span>
            <WbIcon name="chevRight" class="go" />
          </RouterLink>
        </li>
      </ul>
    </template>

    <template v-else-if="detail">
      <nav class="crumbs"><RouterLink :to="{ query: {} }">{{ t("competitions.back") }}</RouterLink></nav>
      <h2>{{ detail.name }}</h2>
      <p class="muted">{{ [days(detail), detail.place, kindLabel(t, detail.kind), levelLabel(t, detail.level), detail.group_name || detail.department_name].filter(Boolean).join(" · ") }}</p>
      <p v-if="detail.note">{{ detail.note }}</p>
      <div v-if="!editing" class="actions">
        <button type="button" @click="editing = true">{{ t("competitions.edit") }}</button>
        <DeleteButton :key="detail.id" :label="t('competitions.delete')" :question="t('competitions.deleteSure', [detail.name])" :busy="busy" @confirm="removeEvent" />
      </div>
      <EventForm v-if="editing && settings" :value="asInput(detail)" :kinds="settings.kinds" :levels="settings.levels" :groups="groups" :departments="departments" admin :busy="busy" @save="update" @cancel="editing = false" />

      <EntryEditor :detail="detail" :disciplines="disciplines" editable board :busy="busy" :search="search" :save-entry="saveEntry" :delete-entry="deleteEntry" :save-team="saveTeam" :delete-team="deleteTeam" />

      <section v-if="modules.homepage" class="card stack">
        <h2>{{ t("competitions.calendar") }}</h2>
        <template v-if="detail.calendar">
          <p>
            {{ t("competitions.linkedTo", [detail.calendar.title, formatDay(detail.calendar.start_date, locale)]) }}
            <span class="muted">({{ t(`competitions.hpStatus.${detail.calendar.status}`) }})</span>
          </p>
          <p class="muted small">{{ detail.results_public ? t("competitions.resultsShown") : t("competitions.resultsNotShown") }}</p>
          <div class="actions"><button type="button" @click="calendar({ unlink: true })">{{ t("competitions.unlink") }}</button></div>
        </template>
        <template v-else>
          <p class="muted">{{ t("competitions.calendarIntro") }}</p>
          <div class="actions">
            <button type="button" @click="calendar({ create: true })">{{ t("competitions.makeDate") }}</button>
            <button type="button" @click="chooseDate">{{ t("competitions.chooseDate") }}</button>
          </div>
          <div v-if="pending" class="actions">
            <button type="button" @click="calendar({ ...pending.body, anyway: true })">{{ t(pending.code === "comp_calendar_far" ? "competitions.linkAnyway" : "competitions.makeAnyway") }}</button>
          </div>
          <ul v-if="calendarChoices.length" class="choices">
            <li v-for="c in calendarChoices" :key="c.id">
              <button type="button" :disabled="c.taken" @click="calendar({ hp_event_id: c.id })">{{ formatDay(c.start_date, locale) }} · {{ c.title }}</button>
              <span v-if="c.taken" class="muted small">{{ t("competitions.taken") }}</span>
            </li>
          </ul>
        </template>
      </section>
    </template>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-end;
}
.bar .field {
  min-width: 160px;
  flex: 1 1 160px;
  max-width: 280px;
}
.events,
.choices {
  list-style: none;
  margin-bottom: 0;
  padding: 0;
}
.events li + li,
.choices li + li {
  margin-top: 8px;
}
.event:hover {
  border-color: var(--accent-text);
}
.go {
  position: absolute;
  right: 12px;
  top: calc(50% - 9px);
}
.event {
  position: relative;
  padding-right: 40px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  text-decoration: none;
  color: var(--fg);
}
.small {
  font-size: 0.85rem;
}
.choices button {
  white-space: normal;
  text-align: left;
  overflow-wrap: anywhere;
}
h2,
p,
.event strong,
.event span {
  overflow-wrap: anywhere;
}
</style>
