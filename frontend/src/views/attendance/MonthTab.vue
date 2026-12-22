<script setup lang="ts">
// A group's month: the sessions (planned and recorded) as columns, people as rows, with sums and export; a session
// opens for corrections on any day (board), or to cancel it; single sessions can be added.
import { onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import type { SessionDetail, SessionOut, Status } from "../coach/types";
import { loadGroups, shiftMonth, type GroupChoice } from "./groups";
import WbIcon from "../../components/WbIcon.vue";

interface Row {
  member_id: number | null;
  name: string;
  role: string;
  cells: string[];
  present: number;
  excused: number;
  absent: number;
}
interface Table {
  group_name: string;
  sessions: SessionOut[];
  rows: Row[];
}

const { t, locale } = useI18n();
const groups = ref<GroupChoice[]>([]);
const groupId = ref<number | null>(null);
const month = ref(todayIso().slice(0, 7));
const table = ref<Table | null>(null);
const all = ref<SessionOut[]>([]);
const open = ref<SessionDetail | null>(null);
const marks = reactive(new Map<number, Status | null>());
const edit = reactive({ start_time: "", end_time: "", place: "", note: "" });
const adding = ref<{ day: string; start_time: string; end_time: string; place: string } | null>(null);
const { error, busy, run } = useAction();
const STATUSES: Status[] = ["present", "excused", "absent"];
const LETTER: Record<string, string> = { present: "✓", excused: "e", absent: "✗", "": "", "-": "–" };

const load = () =>
  run(async () => {
    if (!groupId.value) return;
    const q = { group_id: groupId.value, month: month.value };
    const [tab, list] = await Promise.all([
      api.get<Table>("/attendance/month", q),
      api.get<{ items: SessionOut[] }>("/attendance/sessions", q),
    ]);
    table.value = tab;
    all.value = list.items;
  });

function show(d: SessionDetail): void {
  open.value = d;
  adding.value = null;
  marks.clear();
  for (const p of d.people) if (p.member_id !== null) marks.set(p.member_id, p.status);
  Object.assign(edit, { start_time: d.session.start_time, end_time: d.session.end_time, place: d.session.place, note: d.session.note });
}

const opened = ref(0); // counts up with every session opened: saving one does not move the page
const choose = (s: SessionOut) =>
  run(async () => {
    opened.value++;
    show(await api.get<SessionDetail>("/attendance/session", {
      group_id: s.group_id, day: s.day, session_id: s.session_id, schedule_id: s.session_id ? null : s.schedule_id,
    }));
  });

function sessionRef(d: SessionDetail) {
  return { group_id: d.session.group_id, day: d.session.day, session_id: d.session.session_id,
    schedule_id: d.session.session_id ? null : d.session.schedule_id };
}

const save = (extra: Record<string, unknown> = {}) =>
  run(async () => {
    const d = open.value;
    if (!d) return;
    const entries = d.people
      .filter((p) => p.member_id !== null && marks.get(p.member_id) !== p.status)
      .map((p) => ({ member_id: p.member_id, status: marks.get(p.member_id as number) ?? null }));
    show(await api.post<SessionDetail>("/attendance/session", { ...sessionRef(d), ...edit, entries, ...extra }));
    await load();
  });

const remove = () =>
  run(async () => {
    const id = open.value?.session.session_id;
    if (!id) return;
    await api.del(`/attendance/session/${id}`);
    open.value = null;
    await load();
  });

const add = () =>
  run(async () => {
    const a = adding.value;
    if (!a || !groupId.value) return;
    show(await api.post<SessionDetail>("/attendance/session", { group_id: groupId.value, ...a }));
    await load();
  });

const exportFile = (format: "csv" | "xlsx") =>
  run(() => download("/attendance/export", { group_id: groupId.value, month: month.value, format }));

const monthLabel = () =>
  new Intl.DateTimeFormat(locale.value, { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${month.value}-01T00:00:00Z`));
const dayShort = (iso: string) =>
  new Intl.DateTimeFormat(locale.value, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));

watch([groupId, month], () => {
  open.value = null;
  void load();
});
onMounted(() =>
  run(async () => {
    groups.value = await loadGroups();
    groupId.value = groups.value[0]?.id ?? null;
  }),
);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="!groups.length" class="muted">{{ t("attendance.noGroups") }}</p>
    <div class="fields bar">
      <label class="field">
        <span>{{ t("attendance.group") }}</span>
        <select v-model.number="groupId"><option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option></select>
      </label>
      <div class="month">
        <button type="button" :aria-label="t('attendance.prevMonth')" @click="month = shiftMonth(month, -1)"><WbIcon name="chevLeft" /></button>
        <strong>{{ monthLabel() }}</strong>
        <button type="button" :aria-label="t('attendance.nextMonth')" @click="month = shiftMonth(month, 1)"><WbIcon name="chevRight" /></button>
      </div>
    </div>

    <section v-if="open" v-reveal="opened" class="card stack">
      <h2>{{ open.group_name }} · {{ formatDay(open.session.day, locale) }}</h2>
      <p v-if="open.session.added_by_coach" class="muted">{{ t("attendance.addedByCoach") }}</p>
      <p v-if="open.session.cancelled" class="note warn">{{ open.session.break_label ? t("coachApp.inBreak", [open.session.break_label]) : t("coachApp.cancelled") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="edit.start_time" type="time" /></label>
        <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="edit.end_time" type="time" /></label>
        <label class="field"><span>{{ t("coachApp.place") }}</span><input v-model="edit.place" maxlength="200" /></label>
      </div>
      <label class="field"><span>{{ t("coachApp.note") }}</span><input v-model="edit.note" maxlength="1000" /></label>
      <ul v-if="!open.session.cancelled" class="people">
        <li v-for="p in open.people" :key="p.member_id ?? p.name">
          <span>{{ p.name }} <small v-if="p.role !== 'participant'" class="muted">{{ t(`members.roles.${p.role}`) }}</small><small v-if="!p.in_group" class="muted"> · {{ t("attendance.notInGroup") }}</small> <span v-if="p.resting" class="pill">{{ t("coachApp.resting") }}</span> <span v-if="p.told" class="state open">{{ t("coachApp.told") }}</span></span>
          <span v-if="p.member_id !== null" class="marks">
            <button
              v-for="st in STATUSES"
              :key="st"
              type="button"
              :class="['mark', st, { on: marks.get(p.member_id) === st }]"
              :aria-pressed="marks.get(p.member_id) === st"
              :disabled="open.session.day > todayIso()"
              :title="t(`coachApp.status.${st}`)"
              @click="marks.set(p.member_id, marks.get(p.member_id) === st ? null : st)"
            >{{ t(`coachApp.short.${st}`) }}</button>
          </span>
          <span v-else class="muted">{{ p.status ? t(`coachApp.status.${p.status}`) : "" }}</span>
        </li>
      </ul>
      <div class="actions">
        <button class="primary" type="button" :disabled="busy" @click="save()">{{ t("common.save") }}</button>
        <button v-if="open.session.cancelled" type="button" :disabled="busy" @click="save({ cancelled: false })">{{ t("coachApp.held") }}</button>
        <button v-else type="button" :disabled="busy" @click="save({ cancelled: true })">{{ t("coachApp.cancel") }}</button>
        <button type="button" @click="open = null">{{ t("common.close") }}</button>
        <span class="spacer" />
        <DeleteButton :key="open.session.session_id" v-if="open.session.session_id" :label="t('common.delete')" :question="t('attendance.confirmDelete')" :busy="busy" @confirm="remove" />
      </div>
    </section>

    <form v-else-if="adding" v-reveal class="card stack" @submit.prevent="add">
      <h2>{{ t("coachApp.addTitle") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("attendance.day") }}</span><input v-model="adding.day" type="date" required /></label>
        <label class="field"><span>{{ t("coachApp.from") }}</span><input v-model="adding.start_time" type="time" required /></label>
        <label class="field"><span>{{ t("coachApp.to") }}</span><input v-model="adding.end_time" type="time" required /></label>
      </div>
      <label class="field"><span>{{ t("coachApp.place") }}</span><input v-model="adding.place" maxlength="200" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("coachApp.add") }}</button>
        <button type="button" @click="adding = null">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <section v-if="table && groupId" class="card stack">
      <div class="actions">
        <button type="button" @click="adding = { day: todayIso(), start_time: '17:00', end_time: '18:00', place: '' }; open = null">{{ t("coachApp.addTitle") }}</button>
        <button type="button" @click="exportFile('xlsx')">{{ t("attendance.exportXlsx") }}</button>
        <button type="button" @click="exportFile('csv')">{{ t("attendance.exportCsv") }}</button>
      </div>
      <p v-if="!all.length" class="muted">{{ t("attendance.noSessions") }}</p>
      <div v-else class="sessions">
        <button v-for="s in all" :key="s.key" type="button" :class="{ cancelled: s.cancelled }" @click="choose(s)">
          {{ dayShort(s.day) }} {{ s.start_time }}<small v-if="s.recorded" class="muted"> · {{ s.present }}/{{ s.recorded }}</small>
          <small v-if="s.added_by_coach" class="muted" :title="t('attendance.addedByCoach')"> ★</small>
        </button>
      </div>
      <div v-if="table.rows.length" class="scroll">
        <table class="plain grid">
          <thead>
            <tr>
              <th>{{ t("coachApp.name") }}</th>
              <th v-for="s in table.sessions" :key="s.key" class="num">{{ dayShort(s.day) }}</th>
              <th class="num" :title="t('coachApp.status.present')">{{ t("coachApp.short.present") }}</th>
              <th class="num" :title="t('coachApp.status.excused')">{{ t("coachApp.short.excused") }}</th>
              <th class="num" :title="t('coachApp.status.absent')">{{ t("coachApp.short.absent") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in table.rows" :key="`${r.member_id}-${r.name}`">
              <td class="name">{{ r.name }} <small v-if="r.role !== 'participant'" class="muted">{{ t(`members.roles.${r.role}`) }}</small></td>
              <td v-for="(c, i) in r.cells" :key="i" :class="['num', 'cell', c]">{{ LETTER[c] }}</td>
              <td class="num">{{ r.present }}</td>
              <td class="num">{{ r.excused }}</td>
              <td class="num">{{ r.absent }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted small">{{ t("attendance.legend") }}</p>
    </section>
  </div>
</template>

<style scoped>
.bar {
  align-items: end;
}
.month {
  display: flex;
  align-items: center;
  gap: 8px;
}
.sessions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sessions .cancelled {
  text-decoration: line-through;
  color: var(--muted);
}
.scroll {
  overflow-x: auto;
}
.grid .name {
  white-space: nowrap;
}
.cell.present {
  color: #1b7f3b;
}
.cell.absent {
  color: #b3261e;
}
.people {
  max-width: 560px;
  list-style: none;
  margin: 0;
  padding: 0;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.marks {
  display: flex;
  gap: 4px;
}
.mark {
  min-width: 40px;
}
.mark.on.present {
  background: #1b7f3b;
  border-color: #1b7f3b;
  color: #fff;
}
.mark.on.excused {
  background: #a86b00;
  border-color: #a86b00;
  color: #fff;
}
.mark.on.absent {
  background: #b3261e;
  border-color: #b3261e;
  color: #fff;
}
.small {
  font-size: 0.85rem;
}
</style>
