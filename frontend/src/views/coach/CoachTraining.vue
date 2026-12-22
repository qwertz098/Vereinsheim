<script setup lang="ts">
// The training part of the coach's link: the sessions of the own groups (the club's days back and ahead) with their
// plans; a session opens its plan (the same editor as in the administration), with feedback after the session and,
// where the club allows it, the participants' link. Online only: a plan that cannot be saved stays on the screen.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import PlanEditor from "../training/PlanEditor.vue";
import { PICKED } from "../training/adminApi";
import { addDays, weekdayName } from "../training/labels";
import { useUnsaved } from "../training/unsaved";
import type { Exercise, ExerciseRow, FeedbackInput, ItemInput, Plan, PlanApi, SessionRow, TemplateChoice } from "../training/types";
import type { CoachAuth, CoachStart } from "./types";

interface Listing {
  items: SessionRow[];
  templates: TemplateChoice[];
  phases: string[];
  days_back: number;
  days_ahead: number;
  participant_feedback: boolean;
  feedback_who: string;
  feedback_min_age: number;
}
const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const { error, run } = useAction();
const list = ref<Listing | null>(null);
const plan = ref<Plan | null>(null);
const editor = ref<InstanceType<typeof PlanEditor> | null>(null);
const { mayLeave } = useUnsaved(() => editor.value?.unsaved ?? false);
defineExpose({ mayLeave }); // the page asks before it shows another part
const free = ref<{ group_id: number | null; day: string; start_time: string; end_time: string } | null>(null);

const post = <T,>(path: string, body: Record<string, unknown> = {}) => api.post<T>(`/public/coach/${path}`, { ...props.auth, ...body });
const where = (p: Plan) => ({ group_id: p.group_id, day: p.day, schedule_id: p.schedule_id, session_id: p.session_id, plan_id: p.id ?? undefined });
const coachApi: PlanApi = {
  searchExercises: async (q: string) => (await post<{ items: ExerciseRow[] }>("training/exercises", { q, limit: PICKED })).items,
  exercise: (id: number) => post<Exercise>("training/exercise", { id }),
  save: (p: Plan, items: ItemInput[], note: string) =>
    post<Plan>("training/plan/save", { ...where(p), note, items, ...(p.linked ? {} : { start_time: p.start_time, end_time: p.end_time }) }),
  copy: (p: Plan, source, templateId, replace) =>
    post<Plan>("training/plan/copy", {
      group_id: p.group_id, day: p.day, schedule_id: p.schedule_id, session_id: p.session_id, source, template_id: templateId ?? undefined, replace,
      target_id: p.id ?? undefined, ...(p.linked ? {} : { start_time: p.start_time, end_time: p.end_time }),
    }),
  feedback: (p: Plan, input: FeedbackInput) => post<Plan>("training/feedback", { plan_id: p.id, ...input }),
  share: (p: Plan, shared: boolean) => post<Plan>("training/plan/share", { plan_id: p.id, shared }),
  link: (p: Plan, close: boolean) => post<{ path: string; plan: Plan }>("training/feedback-link", { plan_id: p.id, close }),
};

const load = () =>
  run(async () => {
    list.value = await post<Listing>("training");
  });
onMounted(load);
// a new day: other sessions; an open plan stays as it is
watch(() => props.start.today, () => {
  if (!plan.value) void load();
});
async function open(r: SessionRow): Promise<void> {
  const got = await run(() => post<Plan>("training/plan", { group_id: r.group_id, day: r.day, schedule_id: r.schedule_id ?? undefined, session_id: r.session_id ?? undefined, plan_id: !r.schedule_id && !r.session_id ? r.plan?.id : undefined }));
  if (got) plan.value = got;
}
function openFree(): void {
  const f = free.value;
  if (!f || f.group_id === null) return;
  plan.value = {
    id: null, group_id: f.group_id, group_name: props.start.groups.find((g) => g.id === f.group_id)?.name ?? "", day: f.day, schedule_id: null, session_id: null,
    start_time: f.start_time, end_time: f.end_time, place: "", session_minutes: 0, cancelled: false, linked: false, note: "", coach_member_id: null, coach_name: "", leaders: [],
    items: [], minutes: 0, reported: false, rating: null, feedback_note: "", feedback_worked: "", feedback_at: null, feedback_link: null, answers: null, cycles: [], slot_template_id: null, shared: false, can_share: false,
  };
  free.value = null;
}
async function back(): Promise<void> {
  if (!mayLeave()) return;
  plan.value = null;
  await load();
}
const dayName = (d: string) => `${weekdayName((new Date(`${d}T00:00:00Z`).getUTCDay() + 6) % 7, locale.value)}, ${formatDay(d, locale.value)}`;
const status = (r: SessionRow) =>
  r.cancelled ? t("training.cancelled") : !r.plan ? t("training.noPlan")
    : [t("training.parts", r.plan.items), t("training.minutesShort", [r.plan.minutes]), r.plan.reported ? t("training.reported", [r.plan.rating ?? "–"]) : ""].filter(Boolean).join(" · ");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <template v-if="plan && list">
      <button type="button" class="link" @click="back">{{ t("training.backToSessions") }}</button>
      <PlanEditor ref="editor" :plan="plan" :api="coachApi" :phases="list.phases" :templates="list.templates" :today="start.today"
        :participant-feedback="list.participant_feedback" :feedback-who="list.feedback_who" :feedback-min-age="list.feedback_min_age" @changed="plan = $event" />
    </template>
    <template v-else-if="list">
      <p class="muted">{{ t("training.coachIntro") }}</p>
      <div class="actions"><button type="button" @click="free = { group_id: start.groups[0]?.id ?? null, day: start.today, start_time: '18:00', end_time: '19:00' }">{{ t("training.freePlan") }}</button></div>
      <form v-if="free" class="card stack" @submit.prevent="openFree">
        <div class="fields">
          <label class="field"><span>{{ t("training.group") }}</span>
            <select v-model="free.group_id" required><option v-for="g in start.groups" :key="g.id" :value="g.id">{{ g.name }}</option></select>
          </label>
          <label class="field"><span>{{ t("training.day") }}</span><input v-model="free.day" type="date" :min="addDays(start.today, -list.days_back)" :max="addDays(start.today, list.days_ahead)" required /></label>
          <label class="field"><span>{{ t("training.from") }}</span><input v-model="free.start_time" type="time" required /></label>
          <label class="field"><span>{{ t("training.to") }}</span><input v-model="free.end_time" type="time" required /></label>
        </div>
        <p class="muted small">{{ t("training.coachWindow", [formatDay(addDays(start.today, -list.days_back), locale), formatDay(addDays(start.today, list.days_ahead), locale)]) }}</p>
        <div class="actions"><button class="primary" type="submit">{{ t("training.planIt") }}</button><button type="button" @click="free = null">{{ t("common.cancel") }}</button></div>
      </form>
      <p v-if="!list.items.length" class="muted">{{ t("training.noSessions") }}</p>
      <button v-for="r in list.items" :key="r.key" type="button" class="session card" :class="{ off: r.cancelled }" @click="open(r)">
        <strong>{{ r.group_name }}</strong>
        <span>{{ dayName(r.day) }} · {{ r.start_time }}–{{ r.end_time }}</span>
        <span class="muted small">{{ status(r) }}</span>
      </button>
    </template>
  </div>
</template>

<style scoped>
.session {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  white-space: normal;
  text-align: left;
  gap: 2px;
}
.session strong,
.session span {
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
