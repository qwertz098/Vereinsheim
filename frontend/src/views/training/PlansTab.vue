<script setup lang="ts">
// Plans of a week: the sessions of one group or all (from the attendance lists while they are on) with the state of
// their plans; a session opens its plan. A plan for a time that is not in the attendance lists is made with group,
// day and times.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { loadGroups, type GroupChoice } from "../attendance/groups";
import { adminPlanApi, pictureUrl } from "./adminApi";
import DeleteButton from "../../components/DeleteButton.vue";
import { addDays, monday, weekdayName } from "./labels";
import PlanEditor from "./PlanEditor.vue";
import type { Plan, SessionRow, Settings, Template } from "./types";
import { useUnsaved } from "./unsaved";
import WbIcon from "../../components/WbIcon.vue";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const groups = ref<GroupChoice[]>([]);
const groupId = ref<number | null>(null);
const week = ref(monday(todayIso()));
const rows = ref<SessionRow[]>([]);
const settings = ref<Settings | null>(null);
const templates = ref<Template[]>([]);
const plan = ref<Plan | null>(null);
const editor = ref<InstanceType<typeof PlanEditor> | null>(null);
const { mayLeave } = useUnsaved(() => editor.value?.unsaved ?? false);
const keepName = ref<string | null>(null);
const free = ref<{ group_id: number | null; day: string; start_time: string; end_time: string } | null>(null);

const days = computed(() => Array.from({ length: 7 }, (_, n) => addDays(week.value, n)));
const load = () =>
  run(async () => {
    rows.value = (await api.get<{ items: SessionRow[] }>("/training/sessions", { first: week.value, last: addDays(week.value, 6), group_id: groupId.value ?? undefined })).items;
  });
onMounted(() =>
  run(async () => {
    groups.value = await loadGroups();
    settings.value = await api.get<Settings>("/training/settings");
    templates.value = (await api.get<{ items: Template[] }>("/training/templates")).items;
    await load();
  }),
);
function shift(by: number): void {
  week.value = addDays(week.value, by * 7);
  void load();
}
async function open(r: SessionRow): Promise<void> {
  const got = await run(() =>
    r.plan && !r.schedule_id && !r.session_id
      ? api.get<Plan>(`/training/plans/${r.plan.id}`)
      : api.get<Plan>("/training/plan", { group_id: r.group_id, day: r.day, schedule_id: r.schedule_id ?? undefined, session_id: r.session_id ?? undefined }),
  );
  if (got) plan.value = got;
}
function startFree(): void {
  free.value = { group_id: groupId.value ?? groups.value[0]?.id ?? null, day: todayIso(), start_time: "18:00", end_time: "19:00" };
}
function openFree(): void {
  const f = free.value;
  if (!f || f.group_id === null) return;
  const name = groups.value.find((g) => g.id === f.group_id)?.name ?? "";
  plan.value = {
    id: null, group_id: f.group_id, group_name: name, day: f.day, schedule_id: null, session_id: null, start_time: f.start_time, end_time: f.end_time,
    place: "", session_minutes: 0, cancelled: false, linked: false, note: "", coach_member_id: null, coach_name: "", leaders: [], items: [], minutes: 0,
    reported: false, rating: null, feedback_note: "", feedback_worked: "", feedback_at: null, feedback_link: null, answers: null, cycles: [], slot_template_id: null, shared: false, can_share: false,
  };
  free.value = null;
}
// feedback and answers cannot be asked again: say what goes with the plan
const deleteQuestion = computed(() => {
  const answers = plan.value?.answers?.count ?? 0;
  return [t("training.confirmDeletePlan"), plan.value?.reported ? t("training.confirmDeleteFeedback") : "", answers ? t("training.confirmDeleteAnswers", answers) : ""].filter(Boolean).join(" ");
});
async function remove(): Promise<void> {
  const id = plan.value?.id;
  if (!id) return;
  if ((await run(() => api.del(`/training/plans/${id}`))) !== undefined) {
    plan.value = null;
    await load();
  }
}
async function keep(): Promise<void> {
  const id = plan.value?.id;
  if (!id || !keepName.value) return;
  const got = await run(() => api.post<Template>("/training/templates/from-plan", { plan_id: id, name: keepName.value }));
  if (got) {
    templates.value = [...templates.value, got];
    keepName.value = null;
  }
}
async function back(): Promise<void> {
  if (!mayLeave()) return;
  plan.value = null;
  await load();
}
const status = (r: SessionRow) =>
  r.cancelled ? t("training.cancelled") : !r.plan ? t("training.noPlan")
    : [t("training.parts", r.plan.items), t("training.minutesShort", [r.plan.minutes]), r.plan.reported ? t("training.reported", [r.plan.rating ?? "–"]) : ""].filter(Boolean).join(" · ");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="plan && settings">
      <div class="actions">
        <button type="button" class="link" @click="back">{{ t("training.backToWeek") }}</button>
        <button v-if="plan.id && keepName === null" type="button" :disabled="busy" @click="keepName = ''">{{ t("training.keepAsTemplate") }}</button>
        <DeleteButton v-if="plan.id" :label="t('training.deletePlan')" :question="deleteQuestion" :busy="busy" @confirm="remove" />
      </div>
      <form v-if="keepName !== null" class="actions" @submit.prevent="keep">
        <label class="field"><span>{{ t("training.templateName") }}</span><input v-model="keepName" required maxlength="200" /></label>
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="keepName = null">{{ t("common.cancel") }}</button>
      </form>
      <PlanEditor ref="editor" :plan="plan" :api="adminPlanApi" :phases="settings.phases" :templates="templates" :today="todayIso()"
        :participant-feedback="settings.participant_feedback" :feedback-who="settings.feedback_who" :feedback-min-age="settings.feedback_min_age"
        :picture-url="pictureUrl" choose-coach @changed="plan = $event" />
    </template>
    <template v-else>
      <div class="fields">
        <label class="field">
          <span>{{ t("training.group") }}</span>
          <select v-model="groupId" @change="load">
            <option :value="null">{{ t("training.allGroups") }}</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
        </label>
      </div>
      <div class="actions week">
        <button type="button" :aria-label="t('training.weekBefore')" @click="shift(-1)"><WbIcon name="chevLeft" /></button>
        <strong>{{ t("training.weekOf", [formatDay(week, locale)]) }}</strong>
        <button type="button" :aria-label="t('training.weekAfter')" @click="shift(1)"><WbIcon name="chevRight" /></button>
        <button type="button" @click="startFree">{{ t("training.freePlan") }}</button>
      </div>
      <form v-if="free" class="card stack" @submit.prevent="openFree">
        <p class="muted">{{ t("training.freeIntro") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("training.group") }}</span>
            <select v-model="free.group_id" required><option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option></select>
          </label>
          <label class="field"><span>{{ t("training.day") }}</span><input v-model="free.day" type="date" required /></label>
          <label class="field"><span>{{ t("training.from") }}</span><input v-model="free.start_time" type="time" required /></label>
          <label class="field"><span>{{ t("training.to") }}</span><input v-model="free.end_time" type="time" required /></label>
        </div>
        <div class="actions"><button class="primary" type="submit">{{ t("training.planIt") }}</button><button type="button" @click="free = null">{{ t("common.cancel") }}</button></div>
      </form>
      <section v-for="d in days" :key="d" class="card day">
        <h3>{{ weekdayName((new Date(`${d}T00:00:00Z`).getUTCDay() + 6) % 7, locale) }}, {{ formatDay(d, locale) }}</h3>
        <ul class="list">
          <li v-for="r in rows.filter((x) => x.day === d)" :key="r.key">
            <button type="button" class="row" :class="{ off: r.cancelled }" @click="open(r)">
              <strong>{{ r.group_name }} · {{ r.start_time }}–{{ r.end_time }}</strong>
              <span class="muted">{{ status(r) }}</span>
            </button>
          </li>
        </ul>
        <p v-if="!rows.some((x) => x.day === d)" class="muted small">{{ t("training.noSessions") }}</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.week {
  align-items: center;
}
.day h3 {
  margin: 0 0 4px;
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  white-space: normal;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
  padding: 8px 2px;
}
.row strong,
.row span {
  overflow-wrap: anywhere;
}
.off {
  opacity: 0.6;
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
</style>
