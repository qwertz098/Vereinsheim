<script setup lang="ts">
// The result list of one competition with its form: who starts (a member of the group's list or found by name, or a
// team), discipline, category, state, place, the result as typed (the server checks it), entry fee and note; and
// the teams. Used by the administration and by the coach's link (which passes no search and no `board`: coaches
// neither see nor send entry fees and the board's notes). An entry of a deleted person keeps having nobody; its result
// can be corrected.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { fromMinor, money, toMinor } from "../../money";
import type { Discipline, Entry, EntryInput, EventDetail, PersonRef, TeamInput } from "./types";
import { STATES } from "./types";

const props = defineProps<{
  detail: EventDetail;
  disciplines: Discipline[];
  editable: boolean;
  board?: boolean; // entry fees and notes (the administration)
  busy?: boolean;
  search?: (q: string) => Promise<PersonRef[]>;
  saveEntry: (entry: EntryInput) => Promise<boolean>;
  deleteEntry: (id: number) => Promise<boolean>;
  saveTeam: (team: TeamInput) => Promise<boolean>;
  deleteTeam: (id: number) => Promise<boolean>;
}>();
const { t, locale } = useI18n();

interface Form {
  id?: number;
  who: string; // "m<id>" or "t<id>"
  whoName: string;
  discipline_id: number | null;
  category: string;
  byHand: boolean;
  age_class: string;
  state: Entry["state"];
  place: string;
  result: string;
  fee: string;
  note: string;
}

const blank = (): Form => ({
  who: "", whoName: "", discipline_id: props.disciplines.find((d) => d.active)?.id ?? null, category: "",
  byHand: false, age_class: "", state: "started", place: "", result: "", fee: "", note: "",
});
const form = ref<Form | null>(null);
const query = ref("");
const found = ref<PersonRef[]>([]);
const confirmDelete = ref(false);

const discipline = computed(() => props.disciplines.find((d) => d.id === form.value?.discipline_id) ?? null);
const usable = computed(() => props.disciplines.filter((d) => d.active || d.id === form.value?.discipline_id));
const resultHint = computed(() => {
  const d = discipline.value;
  if (!d || d.measure === "place") return "";
  return d.measure === "time" ? t("competitions.timeHint") : t("competitions.numberHint", [d.unit || ""]);
});
const people = computed(() => {
  const listed = new Map(props.detail.roster.map((p) => [p.member_id, p.name]));
  for (const p of found.value) listed.set(p.member_id, p.name);
  return [...listed].map(([member_id, name]) => ({ member_id, name }));
});

function edit(entry: Entry): void {
  if (!props.editable) return;
  confirmDelete.value = false;
  form.value = {
    id: entry.id, who: entry.member_id ? `m${entry.member_id}` : entry.team_id ? `t${entry.team_id}` : "",
    whoName: entry.name || t("competitions.deletedPerson"), discipline_id: entry.discipline_id, category: entry.category,
    byHand: entry.age_class_by_hand, age_class: entry.age_class, state: entry.state,
    place: entry.place === null ? "" : String(entry.place), result: entry.result,
    fee: entry.fee === null || entry.fee === undefined ? "" : fromMinor(entry.fee), note: entry.note ?? "",
  };
}

async function find(): Promise<void> {
  if (!props.search || query.value.trim().length < 2) return;
  found.value = await props.search(query.value.trim());
  const first = found.value[0];
  if (first && form.value) form.value.who = `m${first.member_id}`;
}

async function submit(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const who = f.who;
  const done = await props.saveEntry({
    id: f.id, member_id: who.startsWith("m") ? Number(who.slice(1)) : null,
    team_id: who.startsWith("t") ? Number(who.slice(1)) : null, discipline_id: f.discipline_id,
    category: f.category.trim(), age_class: f.byHand ? f.age_class.trim() : null, state: f.state,
    place: String(f.place ?? "").trim() ? Number(f.place) : null, result: String(f.result ?? "").trim(),
    ...(props.board ? { fee: String(f.fee ?? "").trim() ? toMinor(String(f.fee)) : null, note: f.note } : {}),
  });
  if (done) form.value = null;
}

async function remove(): Promise<void> {
  if (form.value?.id !== undefined && (await props.deleteEntry(form.value.id))) form.value = null;
}

// teams
const team = ref<{ id?: number; name: string; members: number[]; from_group: boolean } | null>(null);
async function submitTeam(): Promise<void> {
  const x = team.value;
  if (!x) return;
  if (await props.saveTeam({ id: x.id, name: x.name.trim(), member_ids: x.members, from_group: x.from_group })) team.value = null;
}
async function removeTeam(): Promise<void> {
  if (team.value?.id !== undefined && (await props.deleteTeam(team.value.id))) team.value = null;
}

watch(() => props.detail.id, () => {
  form.value = null;
  team.value = null;
});
const groups = computed(() => {
  const out: { key: string; items: Entry[] }[] = [];
  for (const e of props.detail.items) {
    const key = [e.discipline_name, e.category].filter(Boolean).join(" · ");
    const last = out[out.length - 1];
    if (last && last.key === key) last.items.push(e);
    else out.push({ key, items: [e] });
  }
  return out;
});
</script>

<template>
  <section class="card stack">
    <div class="head">
      <h2>{{ t("competitions.results") }}</h2>
      <button v-if="editable && !form" type="button" class="primary" @click="form = blank()">{{ t("competitions.addEntry") }}</button>
    </div>
    <p v-if="!detail.items.length" class="muted">{{ t("competitions.noEntries") }}</p>
    <div v-for="g in groups" :key="g.key" class="block">
      <h3 v-if="g.key">{{ g.key }}</h3>
      <ul class="entries">
        <li v-for="e in g.items" :key="e.id">
          <button type="button" class="entry" :disabled="!editable" :aria-label="t('competitions.editEntry', [e.name || t('competitions.deletedPerson')])" @click="edit(e)">
            <span class="place" :class="e.medal ? `medal m${e.medal}` : ''">{{ e.place ?? "" }}</span>
            <span class="who">
              <strong>{{ e.name || t("competitions.deletedPerson") }}</strong>
              <span class="muted small">
                {{ [e.age_class, t(`competitions.states.${e.state}`), e.note].filter(Boolean).join(" · ") }}
              </span>
            </span>
            <span class="res">
              {{ e.result && e.unit ? `${e.result} ${e.unit}` : e.result }}
              <span v-if="e.pb" class="pb" :title="t('competitions.pbTitle')">{{ t("competitions.pb") }}</span>
            </span>
          </button>
        </li>
      </ul>
    </div>
    <p v-if="board && detail.fees" class="muted small">{{ t("competitions.feesTotal", [money(detail.fees, locale)]) }}</p>

    <form v-if="form" class="card stack entry-form" @submit.prevent="submit">
      <h3>{{ form.id ? form.whoName : t("competitions.addEntry") }}</h3>
      <div v-if="!form.id" class="fields">
        <label v-if="search" class="field">
          <span>{{ t("competitions.findMember") }}</span>
          <input v-model="query" type="search" autocomplete="off" @keydown.enter.prevent="find" @change="find" />
        </label>
        <label class="field">
          <span>{{ t("competitions.who") }}</span>
          <select v-model="form.who" required>
            <option value="" disabled>{{ t("competitions.choose") }}</option>
            <optgroup v-if="people.length" :label="t('competitions.people')">
              <option v-for="p in people" :key="p.member_id" :value="`m${p.member_id}`">{{ p.name }}</option>
            </optgroup>
            <optgroup v-if="detail.teams.length" :label="t('competitions.teams')">
              <option v-for="x in detail.teams" :key="x.id" :value="`t${x.id}`">{{ x.name }}</option>
            </optgroup>
          </select>
        </label>
      </div>
      <div class="fields">
        <label class="field">
          <span>{{ t("competitions.discipline") }}</span>
          <select v-model="form.discipline_id">
            <option :value="null">{{ t("competitions.noDiscipline") }}</option>
            <option v-for="d in usable" :key="d.id" :value="d.id">{{ d.name }}{{ d.team ? ` (${t("competitions.team")})` : "" }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("competitions.category") }}</span><input v-model="form.category" maxlength="200" list="comp-categories" /></label>
        <label class="field">
          <span>{{ t("competitions.state") }}</span>
          <select v-model="form.state"><option v-for="s in STATES" :key="s" :value="s">{{ t(`competitions.states.${s}`) }}</option></select>
        </label>
        <template v-if="form.state === 'started'">
          <label class="field"><span>{{ t("competitions.place") }}</span><input v-model="form.place" type="number" min="1" inputmode="numeric" /></label>
          <label v-if="discipline && discipline.measure !== 'place'" class="field">
            <span>{{ t("competitions.result") }}{{ discipline.unit ? ` (${discipline.unit})` : "" }}</span>
            <input v-model="form.result" inputmode="decimal" autocomplete="off" :placeholder="resultHint" />
          </label>
        </template>
        <label v-if="board" class="field"><span>{{ t("competitions.fee") }}</span><input v-model="form.fee" inputmode="decimal" /></label>
      </div>
      <label class="check"><input v-model="form.byHand" type="checkbox" /> {{ t("competitions.ageByHand") }}</label>
      <label v-if="form.byHand" class="field age"><span>{{ t("competitions.ageClass") }}</span><input v-model="form.age_class" maxlength="40" list="comp-classes" /></label>
      <label v-if="board" class="field"><span>{{ t("competitions.note") }}</span><input v-model="form.note" maxlength="1000" /></label>
      <datalist id="comp-categories"><option v-for="c in detail.categories" :key="c" :value="c" /></datalist>
      <datalist id="comp-classes"><option v-for="c in detail.age_classes" :key="c" :value="c" /></datalist>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <template v-if="form.id">
          <button v-if="!confirmDelete" type="button" class="danger" @click="confirmDelete = true">{{ t("competitions.removeEntry") }}</button>
          <button v-else type="button" class="primary danger" @click="remove">{{ t("competitions.removeEntrySure") }}</button>
        </template>
      </div>
    </form>
  </section>

  <section class="card stack">
    <div class="head">
      <h2>{{ t("competitions.teams") }}</h2>
      <button v-if="editable && !team" type="button" @click="team = { name: '', members: [], from_group: false }">{{ t("competitions.addTeam") }}</button>
    </div>
    <p v-if="!detail.teams.length" class="muted">{{ t("competitions.noTeams") }}</p>
    <ul class="teams">
      <li v-for="x in detail.teams" :key="x.id">
        <button type="button" class="link" :disabled="!editable" @click="team = { id: x.id, name: x.name, members: x.members.map((m) => m.member_id), from_group: false }">{{ x.name }}</button>
        <span class="muted small">{{ x.members.map((m) => m.name).join(", ") }}</span>
      </li>
    </ul>
    <form v-if="team" class="stack" @submit.prevent="submitTeam">
      <label class="field"><span>{{ t("competitions.teamName") }}</span><input v-model="team.name" required maxlength="200" /></label>
      <label v-if="detail.group_id" class="check"><input v-model="team.from_group" type="checkbox" /> {{ t("competitions.fromGroup", [detail.group_name]) }}</label>
      <fieldset v-if="detail.roster.length" class="pick">
        <legend>{{ t("competitions.teamMembers") }}</legend>
        <label v-for="p in detail.roster" :key="p.member_id" class="check"><input v-model="team.members" type="checkbox" :value="p.member_id" /> {{ p.name }}</label>
      </fieldset>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="team = null">{{ t("common.cancel") }}</button>
        <button v-if="team.id" type="button" class="danger" @click="removeTeam">{{ t("competitions.removeTeam") }}</button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.entries,
.teams {
  list-style: none;
  margin: 0;
  padding: 0;
}
.entry {
  display: grid;
  grid-template-columns: minmax(2.2em, auto) minmax(0, 1fr) auto;
  gap: 8px;
  width: 100%;
  text-align: left;
  white-space: normal;
  justify-content: stretch;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
  padding: 6px 2px;
}
.entry:disabled {
  opacity: 1;
}
.who {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow-wrap: anywhere;
}
.res {
  text-align: right;
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}
.place {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 1.9em;
  padding: 0 4px;
  height: 1.9em;
  border-radius: 50%;
  font-weight: 600;
}
.medal.m1 {
  background: #e8c33c;
  color: #3a2c00;
}
.medal.m2 {
  background: #c9ccd1;
  color: #22252a;
}
.medal.m3 {
  background: #d39a6a;
  color: #331a05;
}
.pb {
  display: block;
  font-size: 0.75rem;
  color: var(--ok);
  font-weight: 600;
}
.small {
  font-size: 0.85rem;
}
.teams li {
  display: flex;
  flex-direction: column;
  padding: 4px 0;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  justify-content: flex-start;
  color: var(--accent-text);
  text-decoration: underline;
  white-space: normal;
  text-align: left;
}
.pick {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 6px;
}
.age {
  max-width: 220px;
}
h3,
h2 {
  overflow-wrap: anywhere;
}
h3 {
  margin: 8px 0 4px;
  font-size: 1rem;
}
.teams li,
.pick label {
  overflow-wrap: anywhere;
  min-width: 0;
}
</style>
