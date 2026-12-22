<script setup lang="ts">
// Tasks and festivals with their shift lists: places, who signed up (through their helper link or by the board), the
// waiting list, and after a shift who helped. A task opens with ?task=<id>.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { look } from "../../theme";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import type { MemberHit } from "../../types";
import { hm } from "./hours";
import ShiftConfirm from "./ShiftConfirm.vue";
import WbIcon from "../../components/WbIcon.vue";
import SlotForm from "./SlotForm.vue";
import type { Slot, Task } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const tasks = ref<Task[]>([]);
const year = ref<number | null>(null);
const task = ref<Task | null>(null);
const creating = ref(false);
type TaskForm = { name: string; day: string; end_day: string; place: string; note: string; lead_member_id: number | null; lead_name: string; open: boolean };
const blankTask = (): TaskForm => ({ name: "", day: todayIso(), end_day: "", place: "", note: "", lead_member_id: null, lead_name: "", open: true });
const taskForm = ref<TaskForm>(blankTask());
const editing = ref<number | null>(null);
const over = ref<Record<number, boolean>>({});
const openId = computed(() => Number(route.query.task) || null);
const pastShifts = computed(() => (task.value?.slots ?? []).filter((s) => s.begun).map((slot) => ({ slot, task_name: task.value?.name ?? "" })));
const years = computed(() => {
  const now = new Date().getFullYear();
  return [now + 1, now, now - 1, now - 2];
});

async function loadList(): Promise<void> {
  tasks.value = (await api.get<{ items: Task[] }>("/workhours/tasks", year.value ? { year: year.value } : undefined)).items;
}
async function loadTask(): Promise<void> {
  task.value = openId.value ? await api.get<Task>(`/workhours/tasks/${openId.value}`) : null;
  if (task.value) {
    const v = task.value;
    taskForm.value = { name: v.name, day: v.day, end_day: v.end_day ?? "", place: v.place, note: v.note, lead_member_id: v.lead_member_id, lead_name: v.lead_name, open: v.open };
  }
}
onMounted(() => run(async () => Promise.all([loadList(), loadTask()])));
watch(openId, () => run(loadTask));
watch(year, () => run(loadList));

function show(id: number | null): void {
  creating.value = false;
  editing.value = null;
  void router.push({ query: id ? { task: String(id) } : {} });
}
function startNew(): void {
  taskForm.value = blankTask();
  creating.value = true;
  void router.push({ query: {} });
}
function pickLead(m: MemberHit): void {
  taskForm.value.lead_member_id = m.id;
  taskForm.value.lead_name = `${m.first_name} ${m.last_name}`;
}
const taskBody = () => {
  const f = taskForm.value;
  return { name: f.name, day: f.day, end_day: f.end_day || null, place: f.place, note: f.note, lead_member_id: f.lead_member_id, open: f.open };
};
const saveTask = () =>
  run(async () => {
    if (task.value) task.value = await api.patch<Task>(`/workhours/tasks/${task.value.id}`, taskBody());
    else {
      const made = await api.post<Task>("/workhours/tasks", taskBody());
      creating.value = false;
      show(made.id);
    }
    await loadList();
  });
const deleteTask = () =>
  run(async () => {
    if (!task.value) return;
    await api.del(`/workhours/tasks/${task.value.id}`);
    show(null);
    await loadList();
  });
const slotSaved = () => {
  editing.value = null;
  return run(loadTask);
};
const deleteSlot = (s: Slot) =>
  run(async () => {
    await api.del(`/workhours/slots/${s.id}`);
    await loadTask();
  });
const addPerson = (s: Slot, m: MemberHit) =>
  run(async () => {
    await api.post(`/workhours/slots/${s.id}/signups`, { member_id: m.id, over: Boolean(over.value[s.id]) });
    await loadTask();
  });
const removePerson = (id: number) =>
  run(async () => {
    await api.del(`/workhours/signups/${id}`);
    await loadTask();
  });
const confirmShift = (slotId: number, outcomes: Record<number, string>) =>
  run(async () => {
    await api.post(`/workhours/slots/${slotId}/confirm`, { outcomes });
    await loadTask();
  });
const pdf = () => run(() => download(`/workhours/tasks/${task.value?.id}/pdf`));
const days = (x: { day: string; end_day: string | null }) => formatDay(x.day, locale.value) + (x.end_day ? ` – ${formatDay(x.end_day, locale.value)}` : "");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="!task && !creating">
      <p class="muted small">{{ t("workhours.tasks.intro") }}</p>
      <div class="bar">
        <label class="field narrow">
          <span>{{ t("workhours.tasks.show") }}</span>
          <select v-model="year">
            <option :value="null">{{ t("workhours.tasks.ahead") }}</option>
            <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
        <button type="button" class="primary" @click="startNew">{{ t("workhours.tasks.new") }}</button>
      </div>
      <ul class="tasks">
        <li v-for="x in tasks" :key="x.id">
          <button type="button" class="task-row" @click="show(x.id)">
            <strong class="wrap">{{ x.name }}</strong>
            <span class="muted">{{ days(x) }}<template v-if="x.place"> · {{ x.place }}</template></span>
            <span>
              {{ t("workhours.tasks.places", [x.signed, x.needed]) }}
              <span v-if="x.waiting" class="pill warn">{{ t("workhours.tasks.waiting", [x.waiting]) }}</span>
              <span v-if="!x.open && !look.local" class="pill">{{ t("workhours.tasks.closed") }}</span>
            </span>
            <WbIcon name="chevRight" class="go" />
          </button>
        </li>
        <li v-if="!tasks.length" class="muted">{{ t("workhours.tasks.none") }}</li>
      </ul>
    </template>

    <template v-else>
      <div><button type="button" @click="show(null)">‹ {{ t("workhours.tasks.all") }}</button></div>
      <form class="card stack" @submit.prevent="saveTask">
        <h2 class="wrap">{{ task ? task.name : t("workhours.tasks.new") }}</h2>
        <div class="fields">
          <label class="field"><span>{{ t("workhours.tasks.name") }}</span><input v-model="taskForm.name" maxlength="120" required /></label>
          <label class="field"><span>{{ t("workhours.tasks.day") }}</span><input v-model="taskForm.day" type="date" required /></label>
          <label class="field"><span>{{ t("workhours.tasks.endDay") }}</span><input v-model="taskForm.end_day" type="date" :min="taskForm.day" /></label>
          <label class="field"><span>{{ t("workhours.tasks.place") }}</span><input v-model="taskForm.place" maxlength="200" /></label>
        </div>
        <label class="field"><span>{{ t("workhours.tasks.note") }}</span><textarea v-model="taskForm.note" rows="2" maxlength="500" /></label>
        <MemberPicker :label="t('workhours.tasks.lead')" @pick="pickLead" />
        <p v-if="taskForm.lead_member_id" class="muted">
          {{ t("workhours.tasks.leadIs", [taskForm.lead_name]) }}
          <button type="button" @click="taskForm.lead_member_id = null">{{ t("common.remove") }}</button>
        </p>
        <p class="muted small">{{ t("workhours.tasks.leadHint") }}</p>
        <label v-if="!look.local" class="check"><input v-model="taskForm.open" type="checkbox" /> {{ t("workhours.tasks.open") }}</label>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
          <template v-if="task">
            <button type="button" @click="pdf">{{ t("workhours.tasks.pdf") }}</button>
            <DeleteButton :key="task.id" :label="t('common.delete')" :question="t('workhours.tasks.deleteQuestion', [task.slots.length])" :busy="busy" @confirm="deleteTask" />
          </template>
        </div>
      </form>

      <template v-if="task">
        <h2>{{ t("workhours.slots.title") }}</h2>
        <section v-for="s in task.slots" :key="s.id" :class="editing === s.id ? '' : 'card stack'">
          <SlotForm v-if="editing === s.id" :task="task" :slot-to-change="s" @saved="slotSaved" @cancel="editing = null" />
          <template v-else>
            <div class="slot-head">
              <h3 class="wrap">{{ formatDay(s.day, locale) }}, {{ s.start_time }}–{{ s.end_time }}<template v-if="s.label"> · {{ s.label }}</template></h3>
              <span :class="['pill', s.signed > s.needed ? 'warn' : s.signed === s.needed ? 'ok' : '']">
                {{ s.signed > s.needed ? t("workhours.slots.over", [s.signed, s.needed]) : t("workhours.tasks.places", [s.signed, s.needed]) }}
              </span>
            </div>
            <p class="muted small">{{ t("workhours.confirm.counts", [hm(s.minutes)]) }}<template v-if="s.lead_name"> · {{ t("workhours.tasks.leadIs", [s.lead_name]) }}</template></p>
            <ul class="people">
              <li v-for="p in s.signups" :key="p.id">
                <span class="wrap">{{ p.name }}</span>
                <span v-if="p.state === 'waiting'" class="pill warn">{{ t("workhours.slots.waitingOne") }}</span>
                <span v-if="p.outcome" class="pill">{{ t(`workhours.confirm.${p.outcome}`) }}</span>
                <span v-if="p.via === 'link'" class="muted small">{{ t("workhours.slots.viaLink") }}</span>
                <button v-if="!p.outcome" type="button" :aria-label="t('workhours.slots.remove', [p.name])" @click="removePerson(p.id)">{{ t("common.remove") }}</button>
              </li>
              <li v-if="!s.signups.length" class="muted">{{ t("workhours.slots.empty") }}</li>
            </ul>
            <div class="add-row">
              <MemberPicker :label="t('workhours.slots.add')" :exclude="s.signups.map((x) => x.member_id)" @pick="addPerson(s, $event)" />
              <label class="check"><input v-model="over[s.id]" type="checkbox" /> {{ t("workhours.slots.overAllowed") }}</label>
            </div>
            <div class="actions">
              <button type="button" @click="editing = s.id">{{ t("workhours.slots.change") }}</button>
              <DeleteButton :label="t('workhours.slots.delete')" :question="t('workhours.slots.deleteQuestion', [s.signups.length])" :busy="busy" @confirm="deleteSlot(s)" />
            </div>
          </template>
        </section>
        <p v-if="!task.slots.length" class="muted">{{ t("workhours.slots.none") }}</p>

        <SlotForm :task="task" @saved="slotSaved" />

        <template v-if="pastShifts.length">
          <h2>{{ t("workhours.confirm.title") }}</h2>
          <ShiftConfirm :shifts="pastShifts" :busy="busy" @confirm="confirmShift" />
        </template>
      </template>
    </template>
  </div>
</template>

<style scoped>
.task-row {
  position: relative;
  padding-right: 40px;
}
.go {
  position: absolute;
  right: 12px;
  top: calc(50% - 9px);
}
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.small {
  font-size: 0.88rem;
}
.tasks,
.people {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 8px;
}
.task-row {
  width: 100%;
  min-width: 0;
  overflow-wrap: anywhere;
  display: grid;
  gap: 4px;
  justify-content: stretch;
  justify-items: start;
  text-align: left;
  white-space: normal;
  padding: 12px;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.slot-head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: space-between;
  align-items: baseline;
}
.slot-head h3 {
  margin: 0;
}
.add-row {
  display: grid;
  gap: 8px;
}
.wrap {
  overflow-wrap: anywhere;
  min-width: 0;
}
.pill {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 0.82rem;
  background: var(--accent-soft);
  white-space: nowrap;
}
.pill.warn {
  background: rgba(214, 140, 0, 0.18);
}
.pill.ok {
  background: rgba(30, 150, 80, 0.16);
}
</style>
