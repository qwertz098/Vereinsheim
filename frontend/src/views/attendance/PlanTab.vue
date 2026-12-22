<script setup lang="ts">
// The training plan: weekly sessions per group (weekday, time, place, from – until) and breaks (holidays, hall
// closed) for one group or all. Sessions already recorded keep their times when the plan changes.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { loadGroups, type GroupChoice } from "./groups";

interface Schedule {
  id: number;
  group_id: number;
  weekday: number;
  start_time: string;
  end_time: string;
  place: string;
  valid_from: string;
  valid_until: string | null;
}
interface Break {
  id: number;
  group_id: number | null;
  first_day: string;
  last_day: string;
  label: string;
}

const { t, locale } = useI18n();
const groups = ref<GroupChoice[]>([]);
const schedules = ref<Schedule[]>([]);
const breaks = ref<Break[]>([]);
const form = ref<Omit<Schedule, "id"> & { id: number | null } | null>(null);
const pause = ref<Omit<Break, "id"> & { id: number | null } | null>(null);
const { error, busy, run } = useAction();
const groupName = (id: number | null) => (id === null ? t("attendance.allGroups") : groups.value.find((g) => g.id === id)?.name ?? "");
const weekday = (n: number) =>
  new Intl.DateTimeFormat(locale.value, { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + n)));
const byGroup = computed(() => groups.value.map((g) => ({ ...g, items: schedules.value.filter((s) => s.group_id === g.id) })));

const load = () =>
  run(async () => {
    const [g, s, b] = await Promise.all([
      loadGroups(),
      api.get<{ items: Schedule[] }>("/attendance/schedules"),
      api.get<{ items: Break[] }>("/attendance/breaks"),
    ]);
    groups.value = g;
    schedules.value = s.items;
    breaks.value = b.items;
  });

function newSchedule(groupId: number): void {
  form.value = { id: null, group_id: groupId, weekday: 0, start_time: "17:00", end_time: "18:30", place: "", valid_from: todayIso(), valid_until: null };
}

const saveSchedule = () =>
  run(async () => {
    if (!form.value) return;
    const { id, ...rest } = form.value;
    await api.post("/attendance/schedules", { ...(id ? { id } : {}), ...rest, valid_until: rest.valid_until || null });
    form.value = null;
    await load();
  });

const removeSchedule = (id: number) =>
  run(async () => {
    await api.del(`/attendance/schedules/${id}`);
    await load();
  });

const saveBreak = () =>
  run(async () => {
    if (!pause.value) return;
    const { id, ...rest } = pause.value;
    await api.post("/attendance/breaks", { ...(id ? { id } : {}), ...rest });
    pause.value = null;
    await load();
  });

const removeBreak = (id: number) =>
  run(async () => {
    await api.del(`/attendance/breaks/${id}`);
    await load();
  });

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("attendance.planIntro") }}</p>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="saveSchedule">
      <h2>{{ groupName(form.group_id) }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("attendance.weekday") }}</span>
          <select v-model.number="form.weekday"><option v-for="n in 7" :key="n" :value="n - 1">{{ weekday(n - 1) }}</option></select>
        </label>
        <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="form.start_time" type="time" required /></label>
        <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="form.end_time" type="time" required /></label>
      </div>
      <label class="field"><span>{{ t("coachApp.place") }}</span><input v-model="form.place" maxlength="200" /></label>
      <div class="fields">
        <label class="field"><span>{{ t("attendance.validFrom") }}</span><input v-model="form.valid_from" type="date" required /></label>
        <label class="field"><span>{{ t("attendance.validUntil") }}</span><input v-model="form.valid_until" type="date" /></label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <section v-for="g in byGroup" :key="g.id" class="card stack">
      <div class="head">
        <h2>{{ g.name }}</h2>
        <button type="button" @click="newSchedule(g.id)">{{ t("attendance.addWeekly") }}</button>
      </div>
      <p v-if="!g.items.length" class="muted">{{ t("attendance.noPlan") }}</p>
      <div v-for="s in g.items" :key="s.id" class="row">
        <span class="grow">
          <strong>{{ weekday(s.weekday) }}</strong> {{ s.start_time }}–{{ s.end_time }}<template v-if="s.place"> · {{ s.place }}</template>
          <small class="muted"> · {{ t("attendance.fromUntil", [formatDay(s.valid_from, locale), s.valid_until ? formatDay(s.valid_until, locale) : "…"]) }}</small>
        </span>
        <button type="button" @click="form = { ...s }">{{ t("common.edit") }}</button>
        <DeleteButton :label="t('common.delete')" :question="t('attendance.confirmDeleteWeekly')" :busy="busy" @confirm="removeSchedule(s.id)" />
      </div>
    </section>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("attendance.breaks") }}</h2>
        <button type="button" @click="pause = { id: null, group_id: null, first_day: todayIso(), last_day: todayIso(), label: '' }">{{ t("attendance.addBreak") }}</button>
      </div>
      <p class="muted">{{ t("attendance.breaksIntro") }}</p>
      <form v-if="pause" class="stack" @submit.prevent="saveBreak">
        <label class="field">
          <span>{{ t("attendance.group") }}</span>
          <select v-model="pause.group_id">
            <option :value="null">{{ t("attendance.allGroups") }}</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
        </label>
        <div class="fields">
          <label class="field"><span>{{ t("attendance.firstDay") }}</span><input v-model="pause.first_day" type="date" required /></label>
          <label class="field"><span>{{ t("attendance.lastDay") }}</span><input v-model="pause.last_day" type="date" required /></label>
        </div>
        <label class="field"><span>{{ t("attendance.label") }}</span><input v-model="pause.label" maxlength="200" /></label>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button type="button" @click="pause = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <p v-if="!breaks.length" class="muted">{{ t("attendance.noBreaks") }}</p>
      <div v-for="b in breaks" :key="b.id" class="row">
        <span class="grow">{{ formatDay(b.first_day, locale) }} – {{ formatDay(b.last_day, locale) }} · {{ groupName(b.group_id) }}<template v-if="b.label"> · {{ b.label }}</template></span>
        <button type="button" @click="pause = { ...b }">{{ t("common.edit") }}</button>
        <DeleteButton :label="t('common.delete')" :question="t('attendance.confirmDeleteBreak')" :busy="busy" @confirm="removeBreak(b.id)" />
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
.head,
.row {
  overflow-wrap: anywhere;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.grow {
  flex: 1;
  min-width: 200px;
}
</style>
