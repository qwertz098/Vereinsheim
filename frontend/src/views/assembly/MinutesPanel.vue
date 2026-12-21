<script setup lang="ts">
// The minutes: chair and minute taker, opening and closing, the notes and the wording decided per item (attendance and
// results come from the app), the PDF; once closed the signatures (drawn or typed) of both, which lock the meeting;
// then sending to the members and a summary for the website (the board's).
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction } from "../../composables";
import { modules } from "../../modules";
import { can } from "../../session";
import type { Meeting } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t } = useI18n();
const { error, busy, done, run } = useAction();
const form = ref(fresh());
const signing = ref<"chair" | "taker" | null>(null);
const signName = ref("");
const signature = ref<Signature | null>(null);
const sendTo = ref<"present" | "entitled">("present");
const sent = ref<{ emails: number; without_email: number } | null>(null);
const withNames = ref(false);

function fresh() {
  const m = props.meeting;
  return {
    chair_name: m.chair_name, taker_name: m.taker_name, intro: m.minutes_intro, end: m.minutes_end,
    items: Object.fromEntries(m.items.map((i) => [i.id, { notes: i.notes, resolution: i.resolution }])) as Record<number, { notes: string; resolution: string }>,
  };
}
watch(() => props.meeting, () => (form.value = fresh()));
const editable = computed(() => ["open", "closed"].includes(props.meeting.status) && !props.meeting.locked);

async function apply(work: () => Promise<Meeting>): Promise<boolean> {
  const got = await run(work);
  if (got) emit("update", got);
  return !!got;
}
const save = () =>
  apply(() => api.post<Meeting>(`/assembly/meetings/${props.meeting.id}/minutes`, {
    chair_name: form.value.chair_name, taker_name: form.value.taker_name, intro: form.value.intro, end: form.value.end,
    items: Object.entries(form.value.items).map(([id, x]) => ({ id: Number(id), notes: x.notes, resolution: x.resolution })),
  }));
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
  const got = await run(() => api.post<{ emails: number; without_email: number }>(`/assembly/meetings/${props.meeting.id}/send`, { to: sendTo.value }));
  if (got) sent.value = got;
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
      <label class="field"><span>{{ t("assembly.opening") }}</span><textarea v-model="form.intro" rows="2" :disabled="!editable" /></label>
      <div v-for="i in meeting.items" :key="i.id" class="stack item">
        <h3>{{ i.number }}. {{ i.title }}</h3>
        <p v-if="i.outcome" class="muted small">{{ t(`assembly.outcome.${i.outcome}`) }}<template v-if="i.kind !== 'election'"> · {{ t("assembly.result", [i.yes, i.no, i.abstain]) }}</template></p>
        <label class="field"><span>{{ t("assembly.notes") }}</span><textarea v-model="form.items[i.id]!.notes" rows="3" :disabled="!editable" /></label>
        <label v-if="i.kind !== 'info' && i.kind !== 'election'" class="field"><span>{{ t("assembly.resolution") }}</span><textarea v-model="form.items[i.id]!.resolution" rows="2" :disabled="!editable" /></label>
      </div>
      <label class="field"><span>{{ t("assembly.closing") }}</span><textarea v-model="form.end" rows="2" :disabled="!editable" /></label>
      <p v-if="meeting.chair_signed || meeting.taker_signed" class="muted small">{{ t("assembly.changeUnsigns") }}</p>
      <div class="actions">
        <button v-if="editable" type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="done && editable" class="muted" role="status">{{ t("common.saved") }}</span>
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
          <button v-if="meeting.status === 'closed' && !meeting.locked" type="button" @click="startSign(role)">{{ t("assembly.sign") }}</button>
        </li>
      </ul>
      <form v-if="signing" class="inline-box stack" @submit.prevent="sign">
        <label class="field"><span>{{ t("assembly.signedBy") }}</span><input v-model="signName" required maxlength="200" /></label>
        <SignaturePad v-model="signature" :label="t(`assembly.signAs.${signing}`)" :name="signName" />
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || !signature">{{ t("assembly.sign") }}</button>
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
        <button type="submit" :disabled="busy">{{ t("assembly.send") }}</button>
      </form>
      <p v-if="sent" class="note ok" role="status">{{ t("assembly.sent", [sent.emails, sent.without_email]) }}</p>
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
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.plain li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.small {
  font-size: 0.85rem;
}
</style>
