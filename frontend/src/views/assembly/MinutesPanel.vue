<script setup lang="ts">
// The minutes: chair and minute taker, opening and closing, the notes and the wording decided per item (attendance and
// results come from the app), the PDF; once closed the signatures (drawn or typed) of both, which lock the meeting;
// then sending to the members and a summary for the website (the board's).
import { computed, ref, toRaw, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction } from "../../composables";
import { modules } from "../../modules";
import { can } from "../../session";
import MeetingText from "./MeetingText.vue";
import { minutesChange, textsOf } from "./minutes";
import ReadText from "./ReadText.vue";
import type { Meeting } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t, d } = useI18n();
const { error, busy, done, run } = useAction();
const fresh = () => textsOf(props.meeting);
const base = ref(fresh()); // what the server has
const form = ref(fresh());
const signing = ref<"chair" | "taker" | null>(null);
const signName = ref("");
const signature = ref<Signature | null>(null);
const sendTo = ref<"present" | "entitled">("present");
const sent = ref<{ emails: number; without_email: number; opted_out: number } | null>(null);
const sendAgain = ref(false); // they went out before: asked once more
const withNames = ref(false);

/** After an answer of the server: its texts where nothing was typed here, else what was typed stays. */
watch(
  () => props.meeting,
  () => {
    const old = base.value;
    const mine = form.value;
    const next = fresh();
    base.value = fresh();
    for (const k of ["chair_name", "taker_name", "intro", "end"] as const) if (mine[k] !== old[k]) next[k] = mine[k];
    for (const [id, x] of Object.entries(next.items)) {
      const typed = mine.items[Number(id)];
      const had = old.items[Number(id)];
      if (typed && had && typed.notes !== had.notes) x.notes = typed.notes;
      if (typed && had && typed.resolution !== had.resolution) x.resolution = typed.resolution;
    }
    form.value = next;
  },
);
const unsaved = computed(() => JSON.stringify(form.value) !== JSON.stringify(base.value));
const editable = computed(() => ["open", "closed"].includes(props.meeting.status) && !props.meeting.locked);

async function apply(work: () => Promise<Meeting>): Promise<boolean> {
  const got = await run(work);
  if (got) emit("update", got);
  return !!got;
}
async function save(): Promise<void> {
  const was = base.value;
  base.value = structuredClone(toRaw(form.value)); // saved now: the answer's texts are taken as they are
  const change = minutesChange(was, form.value);
  if (!(await apply(() => api.post<Meeting>(`/assembly/meetings/${props.meeting.id}/minutes`, change)))) base.value = was;
}
function startSign(role: "chair" | "taker"): void {
  signing.value = role;
  signName.value = role === "chair" ? props.meeting.chair_name : props.meeting.taker_name;
  signature.value = null;
}
async function sign(): Promise<void> {
  if (!signing.value || !signature.value) return;
  if (await apply(() => api.post<Meeting>(`/assembly/meetings/${props.meeting.id}/sign`, { role: signing.value, name: signName.value, signature: signature.value }))) {
    signing.value = null;
  }
}
const pdf = () => run(() => download(`/assembly/meetings/${props.meeting.id}/minutes.pdf`));
async function send(): Promise<void> {
  if (props.meeting.minutes_sent_at && !sendAgain.value) {
    sendAgain.value = true;
    return;
  }
  const got = await run(() => api.post<{ emails: number; without_email: number; opted_out: number; meeting: Meeting }>(`/assembly/meetings/${props.meeting.id}/send`, { to: sendTo.value, again: sendAgain.value }));
  if (!got) return;
  sendAgain.value = false;
  sent.value = got;
  emit("update", got.meeting);
}
const website = () => apply(() => api.post<Meeting>(`/assembly/meetings/${props.meeting.id}/website`, { with_names: withNames.value }));
</script>

<template>
  <section class="stack">
    <ErrorNote :error="error" />
    <p v-if="!['open', 'closed'].includes(meeting.status)" class="note warn">{{ t("assembly.openFirst") }}</p>
    <form v-if="['open', 'closed'].includes(meeting.status)" class="card stack" @submit.prevent="save">
      <h2>{{ t("assembly.minutes") }}</h2>
      <p class="muted">{{ t("assembly.minutesIntro") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("assembly.chair") }}</span><input v-model="form.chair_name" maxlength="200" :disabled="!editable" /></label>
        <label class="field"><span>{{ t("assembly.taker") }}</span><input v-model="form.taker_name" maxlength="200" :disabled="!editable" /></label>
      </div>
      <MeetingText v-if="editable" v-model="form.intro" :label="t('assembly.opening')" :meeting="meeting" :rows="2" @update="emit('update', $event)" />
      <ReadText v-else :label="t('assembly.opening')" :html="meeting.minutes_intro_html" />
      <div v-for="i in meeting.items" :key="i.id" class="stack item">
        <h3>{{ i.number }}. {{ i.title }}</h3>
        <p v-if="i.outcome" class="muted small">{{ t(`assembly.outcome.${i.outcome}`) }}<template v-if="i.kind !== 'election'"> · {{ t("assembly.result", [i.yes, i.no, i.abstain]) }}</template></p>
        <MeetingText v-if="editable" v-model="form.items[i.id]!.notes" hint="" :label="t('assembly.notes')" :meeting="meeting" :item-id="i.id" :rows="3" @update="emit('update', $event)" />
        <ReadText v-else :label="t('assembly.notes')" :html="i.notes_html" />
        <template v-if="i.kind !== 'info' && i.kind !== 'election'">
          <MeetingText v-if="editable" v-model="form.items[i.id]!.resolution" hint="" :label="t('assembly.resolution')" :meeting="meeting" :item-id="i.id" :rows="2" @update="emit('update', $event)" />
          <ReadText v-else :label="t('assembly.resolution')" :html="i.resolution_html" />
        </template>
      </div>
      <MeetingText v-if="editable" v-model="form.end" hint="" :label="t('assembly.closing')" :meeting="meeting" :rows="2" @update="emit('update', $event)" />
      <ReadText v-else :label="t('assembly.closing')" :html="meeting.minutes_end_html" />
      <p v-if="editable && (meeting.chair_signed || meeting.taker_signed)" class="muted small">{{ t("assembly.changeUnsigns") }}</p>
      <div class="actions">
        <button v-if="editable" type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="done && editable && !unsaved" class="muted" role="status">{{ t("common.saved") }}</span>
        <button type="button" :disabled="busy" @click="pdf">{{ meeting.locked ? t("assembly.finalPdf") : t("assembly.draftPdf") }}</button>
      </div>
    </form>

    <section v-if="['open', 'closed'].includes(meeting.status)" class="card stack">
      <h2>{{ t("assembly.signatures") }}</h2>
      <p v-if="meeting.status === 'open'" class="muted">{{ t("assembly.closeToSign") }}</p>
      <ul class="plain">
        <li v-for="role in ['chair', 'taker'] as const" :key="role">
          <strong>{{ t(`assembly.${role}`) }}:</strong>
          <template v-if="meeting[`${role}_signed`]">
            {{ meeting[`${role}_signed`]!.by }} <span class="muted">({{ meeting[`${role}_signed`]!.typed ? t("assembly.typed") : t("assembly.drawn") }})</span>
          </template>
          <span v-else class="muted">{{ t("assembly.notSigned") }}</span>
          <button v-if="meeting.status === 'closed' && !meeting.locked" type="button" :disabled="busy || unsaved" @click="startSign(role)">{{ t("assembly.sign") }}</button>
        </li>
      </ul>
      <p v-if="unsaved && editable" class="note warn">{{ t("assembly.saveFirst") }}</p>
      <form v-if="signing" class="inline-box stack" @submit.prevent="sign">
        <label class="field"><span>{{ t("assembly.signedBy") }}</span><input v-model="signName" required maxlength="200" /></label>
        <SignaturePad v-model="signature" :label="t(`assembly.signAs.${signing}`)" :name="signName" />
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || unsaved || !signature">{{ t("assembly.sign") }}</button>
          <button type="button" @click="signing = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <p v-if="meeting.locked" class="note ok">{{ t("assembly.locked") }}</p>
    </section>

    <section v-if="meeting.locked && can('assembly')" class="card stack">
      <h2>{{ t("assembly.afterwards") }}</h2>
      <form v-if="modules.messages && can('messages')" class="actions" @submit.prevent="send">
        <label class="field">
          <span>{{ t("assembly.sendTo") }}</span>
          <select v-model="sendTo">
            <option value="present">{{ t("assembly.sendPresent") }}</option>
            <option value="entitled">{{ t("assembly.sendEntitled") }}</option>
          </select>
        </label>
        <button type="submit" :disabled="busy">{{ sendAgain ? t("assembly.sendAgain") : t("assembly.send") }}</button>
        <button v-if="sendAgain" type="button" @click="sendAgain = false">{{ t("common.cancel") }}</button>
      </form>
      <p v-if="meeting.minutes_sent_at" :class="sendAgain ? 'note warn' : 'muted'">{{ t(sendAgain ? "assembly.sentAsk" : "assembly.sentOn", [d(new Date(meeting.minutes_sent_at), 'datetime')]) }}</p>
      <p v-if="sent" class="note ok" role="status">{{ t("assembly.sent", [sent.emails, sent.without_email]) }}<template v-if="sent.opted_out"> {{ t("assembly.optedOut", [sent.opted_out]) }}</template></p>
      <form v-if="modules.homepage" class="stack" @submit.prevent="website">
        <label class="check"><input v-model="withNames" type="checkbox" /> {{ t("assembly.withNames") }}</label>
        <div class="actions">
          <button type="submit" :disabled="busy">{{ meeting.post_id ? t("assembly.websiteAgain") : t("assembly.website") }}</button>
          <span v-if="meeting.post_id" class="muted">{{ t("assembly.websiteDraft") }}</span>
        </div>
      </form>
    </section>
  </section>
</template>

<style scoped>
.item h3 {
  margin: 8px 0 0;
  overflow-wrap: anywhere;
}
.plain {
  display: grid;
  gap: 6px;
}
.plain li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
</style>
