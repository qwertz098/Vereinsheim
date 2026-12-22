<script setup lang="ts">
// The facilities with their parts (thirds of a hall, a part spanning others), opening hours, owner and capacity,
// whether the website shows their occupancy; the calendar link; closures and school holidays; and which facility
// each group's weekly training uses (linked, or found by the place text of the attendance plan).
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { look, publicBase } from "../../theme";
import { facilityBody, facilityForm, NEW_WINDOW, type FacilityForm } from "./forms";
import type { Facility } from "./types";

interface Closure {
  id: number;
  facility_id: number | null;
  kind: string;
  state: string;
  first_day: string;
  last_day: string;
  label: string;
}
interface ScheduleRow {
  schedule_id: number;
  group_name: string;
  weekday: number;
  start_time: string;
  end_time: string;
  place: string;
  facility_id: number | null;
  matched_id: number | null;
}

const { t, locale } = useI18n();
const facilities = ref<Facility[]>([]);
const closures = ref<Closure[]>([]);
const state = ref("");
const schedules = ref<ScheduleRow[]>([]);
const attendance = ref(false);
const form = ref<FacilityForm | null>(null);
const closure = ref<Omit<Closure, "id"> & { id: number | null } | null>(null);
const feed = ref<{ id: number; path: string } | null>(null);
const matched = ref<{ linked: number; unmatched: number } | null>(null);
const { error, busy, run } = useAction();
const KINDS = ["hall", "pitch", "room", "lane", "part", "other"];
const weekday = (n: number) =>
  new Intl.DateTimeFormat(locale.value, { weekday: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + n)));
const name = (id: number | null) => facilities.value.find((f) => f.id === id)?.full_name ?? "";
const mains = computed(() => facilities.value.filter((f) => f.parent_id === null));
const siblings = computed(() =>
  form.value?.parent_id ? facilities.value.filter((f) => f.parent_id === form.value!.parent_id && f.id !== form.value!.id && !f.covers.length) : [],
);

const load = () =>
  run(async () => {
    const [f, c, s] = await Promise.all([
      api.get<{ items: Facility[] }>("/facilities"),
      api.get<{ items: Closure[]; state: string }>("/facilities/closures"),
      api.get<{ items: ScheduleRow[]; attendance: boolean }>("/facilities/schedules"),
    ]);
    facilities.value = f.items;
    closures.value = c.items;
    state.value = c.state;
    schedules.value = s.items;
    attendance.value = s.attendance;
  });

const NEW: Facility = {
  id: 0, parent_id: null, name: "", full_name: "", kind: "hall", owner: "own", capacity: null, address: "", covers: [], hours: {}, holiday_closed: false, public: false, note: "", sort: 0, active: true, feed: false,
};
function openForm(f: Facility | null, parent: number | null = null): void {
  form.value = f ? facilityForm(f) : { ...facilityForm({ ...NEW, parent_id: parent, kind: parent ? "part" : "hall" }), id: null };
}

const save = () =>
  run(async () => {
    await api.post("/facilities", facilityBody(form.value!));
    form.value = null;
    await load();
  });

const remove = (f: Facility) =>
  run(async () => {
    await api.del(`/facilities/${f.id}`);
    await load();
  });

const makeFeed = (f: Facility) =>
  run(async () => {
    const out = await api.post<{ path: string }>(`/facilities/${f.id}/feed`, {});
    feed.value = { id: f.id, path: `${publicBase()}${out.path}` };
    await load();
  });

const stopFeed = (f: Facility) =>
  run(async () => {
    await api.del(`/facilities/${f.id}/feed`);
    feed.value = null;
    await load();
  });

const saveClosure = () =>
  run(async () => {
    const { id, ...rest } = closure.value!;
    await api.post("/facilities/closures", { ...rest, id: id ?? undefined });
    closure.value = null;
    await load();
  });

const removeClosure = (c: Closure) =>
  run(async () => {
    await api.del(`/facilities/closures/${c.id}`);
    await load();
  });

const link = (row: ScheduleRow, value: number | null) =>
  run(async () => {
    await api.put(`/facilities/schedules/${row.schedule_id}`, { facility_id: value });
    await load();
  });

const matchAll = () =>
  run(async () => {
    matched.value = await api.post("/facilities/schedules/match", {});
    await load();
  });

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="actions"><button type="button" class="primary" @click="openForm(null)">{{ t("facilities.newFacility") }}</button></div>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <h2>{{ form.parent_id ? t("facilities.partOf", [name(form.parent_id)]) : t("facilities.facility") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("facilities.name") }}</span><input v-model="form.name" required maxlength="120" /></label>
        <label class="field">
          <span>{{ t("facilities.kind") }}</span>
          <select v-model="form.kind"><option v-for="k in KINDS" :key="k" :value="k">{{ t(`facilities.facilityKinds.${k}`) }}</option></select>
        </label>
        <label v-if="!form.parent_id" class="field">
          <span>{{ t("facilities.owner") }}</span>
          <select v-model="form.owner">
            <option value="own">{{ t("facilities.owners.own") }}</option>
            <option value="municipal">{{ t("facilities.owners.municipal") }}</option>
            <option value="other">{{ t("facilities.owners.other") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.capacity") }}</span><input v-model.number="form.capacity" type="number" min="0" /></label>
      </div>
      <fieldset v-if="siblings.length" class="stack">
        <legend>{{ t("facilities.covers") }}</legend>
        <label v-for="s in siblings" :key="s.id" class="check"><input v-model="form.covers" type="checkbox" :value="s.id" /> {{ s.name }}</label>
      </fieldset>
      <template v-if="!form.parent_id">
        <label class="field"><span>{{ t("facilities.address") }}</span><input v-model="form.address" maxlength="300" /></label>
        <fieldset class="stack">
          <legend>{{ t("facilities.hours") }}</legend>
          <label class="check"><input v-model="form.always" type="checkbox" /> {{ t("facilities.alwaysOpen") }}</label>
          <div v-if="!form.always" class="hours">
            <div v-for="(o, d) in form.open" :key="d" class="hour">
              <label class="check"><input type="checkbox" :checked="!!o.length" @change="form.open[d] = o.length ? [] : [{ ...NEW_WINDOW }]" /> {{ weekday(d) }}</label>
              <span v-if="!o.length" class="muted">{{ t("facilities.closed") }}</span>
              <div v-else class="windows">
                <div v-for="(w, i) in o" :key="i" class="window">
                  <input v-model="w.from" type="time" required :aria-label="`${weekday(d)} ${t('coachApp.from')}`" />
                  <input v-model="w.to" type="time" required :aria-label="`${weekday(d)} ${t('coachApp.to')}`" />
                  <button v-if="i" type="button" :aria-label="`${weekday(d)}: ${t('facilities.removeWindow')}`" :title="t('facilities.removeWindow')" @click="o.splice(i, 1)">−</button>
                  <button v-else type="button" :aria-label="`${weekday(d)}: ${t('facilities.addWindow')}`" :title="t('facilities.addWindow')" @click="o.push({ from: '', to: '' })">+</button>
                </div>
              </div>
            </div>
          </div>
        </fieldset>
        <label class="check"><input v-model="form.holiday_closed" type="checkbox" /> {{ t("facilities.holidayClosed", [state || "–"]) }}</label>
        <label v-if="!look.local" class="check"><input v-model="form.public" type="checkbox" /> {{ t("facilities.publicOccupancy") }}</label>
      </template>
      <label class="check"><input v-model="form.active" type="checkbox" /> {{ t("facilities.active") }}</label>
      <label class="field"><span>{{ t("facilities.note") }}</span><textarea v-model="form.note" rows="2" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <p v-if="!facilities.length" class="muted">{{ t("facilities.none") }}</p>
    <section v-for="m in mains" :key="m.id" class="card stack" :class="{ gone: !m.active }">
      <div class="head">
        <h2>{{ m.name }}</h2>
      </div>
      <p class="muted">
        {{ t(`facilities.facilityKinds.${m.kind}`) }} · {{ t(`facilities.owners.${m.owner}`) }}<template v-if="m.capacity !== null"> · {{ t("facilities.capacityN", [m.capacity]) }}</template><template v-if="m.address"> · {{ m.address }}</template>
        <template v-if="m.holiday_closed"> · {{ t("facilities.closedInHolidays") }}</template><template v-if="m.public && !look.local"> · {{ t("facilities.onWebsite") }}</template><template v-if="!m.active"> · {{ t("facilities.inactive") }}</template>
      </p>
      <p v-if="Object.keys(m.hours).length" class="muted small">
        <span v-for="d in 7" :key="d">{{ weekday(d - 1) }} {{ (m.hours[String(d - 1)] ?? []).map((w) => `${w[0]}–${w[1]}`).join(", ") || t("facilities.closed") }}<template v-if="d < 7"> · </template></span>
      </p>
      <div v-for="p in facilities.filter((f) => f.parent_id === m.id)" :key="p.id" class="row">
        <span class="grow">{{ p.name }}<small v-if="p.covers.length" class="muted"> · {{ t("facilities.spans", [p.covers.map(name).join(", ")]) }}</small></span>
        <button type="button" @click="openForm(p)">{{ t("common.edit") }}</button>
        <DeleteButton :label="t('common.delete')" :question="t('facilities.confirmDelete', [p.name])" :busy="busy" @confirm="remove(p)" />
      </div>
      <div class="actions">
        <button type="button" @click="openForm(m)">{{ t("common.edit") }}</button>
        <button type="button" @click="openForm(null, m.id)">{{ t("facilities.addPart") }}</button>
        <button v-if="!look.local" type="button" @click="makeFeed(m)">{{ m.feed ? t("facilities.newFeed") : t("facilities.makeFeed") }}</button>
        <DeleteButton v-if="m.feed" :label="t('facilities.stopFeed')" :question="t('facilities.confirmStopFeed')" :busy="busy" @confirm="stopFeed(m)" />
        <span class="spacer" />
        <DeleteButton :label="t('common.delete')" :question="t('facilities.confirmDelete', [m.name])" :busy="busy" @confirm="remove(m)" />
      </div>
      <CopyLink v-if="feed?.id === m.id" :link="feed.path" :intro="t('facilities.feedShownOnce')" />
    </section>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("facilities.closuresTitle") }}</h2>
        <div class="actions">
          <button type="button" @click="closure = { id: null, facility_id: null, kind: 'closure', state: '', first_day: todayIso(), last_day: todayIso(), label: '' }">{{ t("facilities.addClosure") }}</button>
          <button type="button" @click="closure = { id: null, facility_id: null, kind: 'holiday', state: state, first_day: todayIso(), last_day: todayIso(), label: '' }">{{ t("facilities.addHolidays") }}</button>
        </div>
      </div>
      <p class="muted">{{ t("facilities.closuresIntro", [state || "–"]) }}</p>
      <form v-if="closure" v-reveal="closure" class="stack" @submit.prevent="saveClosure">
        <div class="fields">
          <label v-if="closure.kind === 'closure'" class="field">
            <span>{{ t("facilities.facility") }}</span>
            <select v-model="closure.facility_id">
              <option :value="null">{{ t("facilities.allFacilities") }}</option>
              <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
            </select>
          </label>
          <label v-else class="field"><span>{{ t("facilities.state") }}</span><input v-model="closure.state" required maxlength="20" /></label>
          <label class="field"><span>{{ t("facilities.firstDay") }}</span><input v-model="closure.first_day" type="date" required /></label>
          <label class="field"><span>{{ t("facilities.lastDay") }}</span><input v-model="closure.last_day" type="date" required /></label>
        </div>
        <label class="field"><span>{{ t("facilities.label") }}</span><input v-model="closure.label" maxlength="200" /></label>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button type="button" @click="closure = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <p v-if="!closures.length" class="muted">{{ t("facilities.noClosures") }}</p>
      <div v-for="c in closures" :key="c.id" class="row">
        <span class="grow">
          {{ formatDay(c.first_day, locale) }} – {{ formatDay(c.last_day, locale) }} ·
          {{ c.kind === "holiday" ? t("facilities.holidaysOf", [c.state]) : c.facility_id ? name(c.facility_id) : t("facilities.allFacilities") }}<template v-if="c.label"> · {{ c.label }}</template>
          <small v-if="c.kind === 'holiday' && c.state !== state" class="muted"> · {{ t("facilities.otherState") }}</small>
        </span>
        <button type="button" @click="closure = { ...c }">{{ t("common.edit") }}</button>
        <DeleteButton :label="t('common.delete')" :question="t('facilities.confirmDeleteClosure')" :busy="busy" @confirm="removeClosure(c)" />
      </div>
    </section>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("facilities.trainingsTitle") }}</h2>
        <button v-if="schedules.some((s) => !s.facility_id && s.matched_id)" type="button" @click="matchAll">{{ t("facilities.linkMatching") }}</button>
      </div>
      <p class="muted">{{ attendance ? t("facilities.trainingsIntro") : t("facilities.attendanceOff") }}</p>
      <p v-if="matched" class="note">{{ t("facilities.matched", [matched.linked, matched.unmatched]) }}</p>
      <div v-for="s in schedules" :key="s.schedule_id" class="row">
        <span class="grow">
          <strong>{{ s.group_name }}</strong> · {{ weekday(s.weekday) }} {{ s.start_time }}–{{ s.end_time }}<template v-if="s.place"> · „{{ s.place }}“</template>
          <small v-if="!s.facility_id" class="muted"> · {{ s.matched_id ? t("facilities.foundByPlace", [name(s.matched_id)]) : t("facilities.noFacility") }}</small>
        </span>
        <select :value="s.facility_id ?? ''" :aria-label="t('facilities.facilityOf', [s.group_name])" @change="link(s, ($event.target as HTMLSelectElement).value ? Number(($event.target as HTMLSelectElement).value) : null)">
          <option value="">{{ t("facilities.byPlaceText") }}</option>
          <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
        </select>
      </div>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.row select {
  max-width: 100%;
}
.grow {
  flex: 1;
  min-width: 200px;
  overflow-wrap: anywhere;
}
@media (max-width: 719px) {
  .grow {
    flex-basis: 100%; /* the buttons together below the text */
  }
}
.gone {
  opacity: 0.7;
}
.hours {
  display: grid;
  gap: 6px;
}
.hour {
  display: grid;
  grid-template-columns: 70px minmax(0, 1fr);
  gap: 8px;
  align-items: center;
}
.windows {
  display: grid;
  gap: 6px;
}
.window {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 36px;
  gap: 8px;
  align-items: center;
}
/* on a phone the times stand below their weekday, else they are cut off */
@media (max-width: 480px) {
  .hour {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
  .window {
    gap: 6px;
  }
  .window input {
    padding: 0 6px;
  }
}
fieldset {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 10px;
}
.small {
  font-size: 0.85rem;
}
</style>
