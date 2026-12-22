<script setup lang="ts">
// The plan of one session, for the board and the coach's link alike (the page passes its API): the season's goals of
// the day, the parts in their phases (from the library, a template or the week before), the coach's feedback after
// the session with the minutes done, and the participants' anonymous link with their answers (from the set number on).
import { computed, ref, toRaw, watch } from "vue";
import { useI18n } from "vue-i18n";

import { ApiError } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { look, publicBase } from "../../theme";
import ExerciseDetail from "./ExerciseDetail.vue";
import ItemsEditor from "./ItemsEditor.vue";
import { phaseLabel } from "./labels";
import type { Exercise, FeedbackInput, ItemInput, Plan, PlanApi, TemplateChoice } from "./types";

const props = defineProps<{
  plan: Plan;
  api: PlanApi;
  phases: string[];
  templates: TemplateChoice[];
  today: string;
  participantFeedback: boolean;
  feedbackWho: string;
  feedbackMinAge: number;
  pictureUrl?: (e: Exercise) => string;
  chooseCoach?: boolean; // the board names who leads the session (coaches lead their own plans)
}>();
const emit = defineEmits<{ changed: [Plan] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const current = ref<Plan>(props.plan);
const items = ref<ItemInput[]>([]);
const note = ref("");
const dirty = ref(false); // the plan has changes that are not saved
const fbDirty = ref(false); // so has the feedback
const templateId = ref<number | null>(null);
const askReplace = ref<null | { source: "last_week" | "template" }>(null);
const shown = ref<Exercise | null>(null);
const link = ref("");
const fb = ref<FeedbackInput>({ rating: null, note: "", worked: "", done: [] });
const done = ref<Record<number, string>>({});
const saved = ref(false);
defineExpose({ unsaved: computed(() => dirty.value || fbDirty.value) }); // the page asks before it is left
const coachId = ref<number | null>(null);

/** Show the server's plan. What is typed but not saved in the part that was not sent stays: the plan while feedback
 * or the link is saved, the feedback while the plan is saved or copied (the minutes done go with their parts: a saved
 * plan has new parts in the same order as sent, `sent` holds their ids before). */
function fill(p: Plan, keep: { plan?: boolean; feedback?: boolean; sent?: (number | null | undefined)[] } = {}): void {
  current.value = p;
  if (!(keep.feedback && fbDirty.value)) {
    fb.value = { rating: p.rating, note: p.feedback_note, worked: p.feedback_worked, done: [] };
    done.value = doneOf(p);
    fbDirty.value = false;
  } else {
    const typed = done.value;
    done.value = doneOf(p);
    p.items.forEach((i, n) => {
      const before = keep.sent?.[n];
      if (before) done.value[i.id] = typed[before] ?? "";
    });
  }
  if (keep.plan && dirty.value) return;
  items.value = p.items.map((i) => ({ id: i.id, phase: i.phase, exercise_id: i.exercise_id, title: i.title, minutes: i.minutes, note: i.note }));
  note.value = p.note;
  coachId.value = p.coach_member_id;
  templateId.value = p.slot_template_id ?? props.templates[0]?.id ?? null;
  dirty.value = false;
}
const doneOf = (p: Plan) => Object.fromEntries(p.items.map((i) => [i.id, i.done_minutes === null ? "" : String(i.done_minutes)]));
fill(props.plan);
// another plan from the page (not the one this editor has just sent up itself)
watch(() => props.plan, (p) => {
  if (toRaw(p) !== toRaw(current.value)) fill(p);
});

const past = computed(() => current.value.day <= props.today);
const total = computed(() => items.value.reduce((sum, i) => sum + (Number(i.minutes) || 0), 0));
const over = computed(() => current.value.session_minutes > 0 && total.value > current.value.session_minutes);
const whoText = computed(() => t(`training.feedbackWho.${props.feedbackWho}`, [props.feedbackMinAge]));

async function act(work: () => Promise<Plan>, keep: Parameters<typeof fill>[1]): Promise<boolean> {
  const got = await run(work);
  if (!got) return false;
  fill(got, keep);
  emit("changed", got);
  return true;
}
function setItems(next: ItemInput[]): void {
  items.value = next;
  dirty.value = true;
  saved.value = false;
}
async function save(): Promise<void> {
  const sent = items.value.map((i) => i.id);
  saved.value = await act(() => props.api.save(current.value, items.value, note.value, props.chooseCoach ? coachId.value : undefined), { feedback: true, sent });
}
async function copy(source: "last_week" | "template", replace = false): Promise<void> {
  askReplace.value = null;
  if (!replace && dirty.value && items.value.length) {
    askReplace.value = { source }; // parts on the screen that are not saved would go
    return;
  }
  await run(async () => {
    try {
      const typedNote = dirty.value ? note.value : null;
      const got = await props.api.copy(current.value, source, templateId.value, replace);
      fill(got, { feedback: true });
      if (typedNote !== null && typedNote !== got.note) {
        note.value = typedNote || got.note;
        dirty.value = note.value !== got.note;
      }
      emit("changed", got);
    } catch (err) {
      if (err instanceof ApiError && err.code === "tr_plan_not_empty") {
        askReplace.value = { source };
        return;
      }
      throw err;
    }
  });
}
async function sendFeedback(clear = false): Promise<void> {
  const doneList = current.value.items.map((i) => {
    const raw = done.value[i.id] ?? "";
    return { item_id: i.id, done_minutes: raw === "" ? null : Math.round(Number(raw)) }; // whole minutes
  });
  await act(() => props.api.feedback(current.value, { ...fb.value, done: doneList, clear }), { plan: true });
}
async function toggleLink(close: boolean): Promise<void> {
  const got = await run(() => props.api.link(current.value, close));
  if (!got) return;
  link.value = got.path ? `${publicBase()}${got.path}` : "";
  fill(got.plan, { plan: true, feedback: true, sent: got.plan.items.map((i) => i.id) });
  emit("changed", got.plan);
}
const memberArea = computed(() => look.member_area ?? false);
async function share(box: HTMLInputElement): Promise<void> {
  const got = await run(() => props.api.share(current.value, box.checked));
  if (!got) {
    box.checked = current.value.shared; // refused: the box says what holds
    return;
  }
  fill(got, { plan: true, feedback: true, sent: got.items.map((i) => i.id) });
  emit("changed", got);
}
async function show(id: number): Promise<void> {
  shown.value = (await run(() => props.api.exercise(id))) ?? null;
}
</script>

<template>
  <div class="stack">
    <div>
      <h2>{{ current.group_name }}</h2>
      <p class="muted">
        {{ [formatDay(current.day, locale), current.start_time && `${current.start_time}–${current.end_time}`, current.place,
            current.coach_name && t("training.ledBy", [current.coach_name])].filter(Boolean).join(" · ") }}
      </p>
      <p v-if="current.cancelled" class="note warn">{{ t("training.cancelledNote") }}</p>
      <ul v-if="current.cycles.length" class="goals">
        <li v-for="c in current.cycles" :key="c.id">
          <strong>{{ c.name }}</strong> <span class="muted">({{ t(`training.kinds.${c.kind}`) }})</span><span v-if="c.goals">: {{ c.goals }}</span>
        </li>
      </ul>
    </div>
    <ErrorNote :error="error" />
    <ConfirmBox v-if="askReplace" :text="t('training.replaceAsk')" :yes="t('training.replace')" danger :busy="busy" @yes="copy(askReplace.source, true)" @no="askReplace = null" />
    <div v-if="!current.cancelled || current.id" class="actions tools">
      <button type="button" :disabled="busy" @click="copy('last_week')">{{ t("training.copyLastWeek") }}</button>
      <template v-if="templates.length">
        <select v-model="templateId" :aria-label="t('training.template')">
          <option v-for="tpl in templates" :key="tpl.id" :value="tpl.id">{{ tpl.name }}{{ tpl.id === current.slot_template_id ? ` (${t("training.slotTemplate")})` : "" }}</option>
        </select>
        <button type="button" :disabled="busy || templateId === null" @click="copy('template')">{{ t("training.useTemplate") }}</button>
      </template>
    </div>
    <ExerciseDetail v-if="shown" :exercise="shown" :picture="shown.picture_data || (shown.picture && pictureUrl ? pictureUrl(shown) : '')" @close="shown = null" />
    <ItemsEditor :items="items" :phases="phases" :search="api.searchExercises" :disabled="current.cancelled && !current.id" @update:items="setItems" @show="show" />
    <p v-if="over" class="note warn">{{ t("training.overTime", [total, current.session_minutes]) }}</p>
    <label v-if="chooseCoach" class="field">
      <span>{{ t("training.ledByLabel") }}</span>
      <select v-model="coachId" @change="dirty = true">
        <option :value="null">{{ t("training.noCoach") }}</option>
        <option v-if="current.coach_member_id !== null && !current.leaders.some((l) => l.member_id === current.coach_member_id)" :value="current.coach_member_id">{{ current.coach_name }}</option>
        <option v-for="l in current.leaders" :key="l.member_id" :value="l.member_id">{{ l.name }}</option>
      </select>
    </label>
    <label class="field">
      <span>{{ t("training.planNote") }}</span>
      <textarea v-model="note" rows="2" maxlength="2000" @input="dirty = true" />
    </label>
    <div class="actions">
      <button type="button" class="primary" :disabled="busy || (current.cancelled && !current.id)" @click="save">{{ t("training.savePlan") }}</button>
      <span v-if="saved && !dirty" class="muted">{{ t("common.saved") }}</span>
      <span v-else-if="dirty" class="muted">{{ t("common.unsaved") }}</span>
    </div>

    <!-- its own switch, not part of the plan: notes and feedback stay with coaches and board either way -->
    <label v-if="current.id && memberArea" class="check">
      <input type="checkbox" :checked="current.shared" :disabled="busy" @change="share($event.target as HTMLInputElement)" /> {{ t("training.share") }}
    </label>
    <p v-if="current.id && memberArea" class="muted small">{{ t("training.shareHint") }}</p>

    <section v-if="current.id && past && !current.cancelled" class="card stack" @input="fbDirty = true">
      <h3>{{ t("training.feedbackTitle") }}</h3>
      <p class="muted">{{ current.reported ? t("training.reportedAt", [formatDay(current.feedback_at?.slice(0, 10), locale)]) : t("training.feedbackIntro") }}</p>
      <fieldset class="rating">
        <legend>{{ t("training.rating") }}</legend>
        <label v-for="n in 5" :key="n" class="check"><input v-model="fb.rating" type="radio" :value="n" name="rating" /> {{ n }}</label>
      </fieldset>
      <label class="field"><span>{{ t("training.worked") }}</span><textarea v-model="fb.worked" rows="2" maxlength="2000" /></label>
      <label class="field"><span>{{ t("training.feedbackNote") }}</span><textarea v-model="fb.note" rows="2" maxlength="2000" /></label>
      <details v-if="current.items.length">
        <summary>{{ t("training.doneMinutes") }}</summary>
        <p class="muted small">{{ t("training.doneHint") }}</p>
        <label v-for="i in current.items" :key="i.id" class="field done">
          <span>{{ phaseLabel(t, i.phase) }} · {{ i.title }} ({{ t("training.minutesShort", [i.minutes]) }})</span>
          <input v-model="done[i.id]" type="number" min="0" max="600" :placeholder="String(i.minutes)" />
        </label>
      </details>
      <div class="actions">
        <button type="button" class="primary" :disabled="busy" @click="sendFeedback()">{{ t("training.saveFeedback") }}</button>
        <button v-if="current.reported" type="button" :disabled="busy" @click="sendFeedback(true)">{{ t("training.takeBack") }}</button>
      </div>
    </section>
    <p v-else-if="current.id && !past" class="muted">{{ t("training.feedbackLater") }}</p>

    <section v-if="current.id && past && participantFeedback && !current.cancelled" class="card stack">
      <h3>{{ t("training.participantsTitle") }}</h3>
      <p class="muted">{{ whoText }}</p>
      <CopyLink v-if="link" :link="link" :intro="t('training.linkIntro')" />
      <p v-else-if="current.feedback_link?.open" class="muted">{{ t("training.linkOpen", [formatDay(current.feedback_link.until?.slice(0, 10), locale)]) }}</p>
      <div class="actions">
        <button type="button" :disabled="busy" @click="toggleLink(false)">{{ current.feedback_link?.open ? t("training.newLink") : t("training.openLink") }}</button>
        <button v-if="current.feedback_link?.open" type="button" :disabled="busy" @click="toggleLink(true)">{{ t("training.closeLink") }}</button>
      </div>
      <template v-if="current.answers && current.answers.count">
        <p v-if="current.answers.shown">{{ t("training.answersAverage", [current.answers.count, current.answers.average ?? "–"]) }}</p>
        <p v-else class="muted">{{ t("training.answersHidden", { n: current.answers.count, needed: current.answers.needed }, current.answers.count) }}</p>
        <ul v-if="current.answers.comments.length" class="comments">
          <li v-for="(c, n) in current.answers.comments" :key="n">{{ c }}</li>
        </ul>
      </template>
    </section>
  </div>
</template>

<style scoped>
h2,
h3,
p,
li {
  overflow-wrap: anywhere;
}
.goals {
  margin: 4px 0 0;
  padding-left: 1.2em;
}
.tools select {
  max-width: 100%;
  min-width: 0;
}
.rating {
  display: flex;
  gap: 12px;
  border: 0;
  padding: 0;
  margin: 0;
  flex-wrap: wrap;
}
.done span {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.85rem;
}
.comments {
  margin: 0;
  padding-left: 1.2em;
}
</style>
