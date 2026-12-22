<script setup lang="ts">
// The agenda (items with their kind, majority, secret ballot, office for elections, attachments) and the motions with
// the day they came in (late ones marked). Editable until the minutes are signed.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import WbIcon from "../../components/WbIcon.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import type { Attachment, Body, Item, Meeting, Motion } from "./types";
import { ITEM_KINDS, MAJORITIES, searchPeople } from "./types";

const props = defineProps<{ meeting: Meeting; bodies: Body[] }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();

type ItemForm = Omit<Item, "id" | "number" | "pos" | "counts_abstentions" | "office_name" | "yes" | "no" | "abstain" | "invalid" | "ballots" | "present_votes" | "quorum_met" | "outcome" | "resolution" | "notes" | "rounds" | "voted_at" | "applied_at" | "candidates" | "attachments"> & { id?: number };
type MotionForm = { id?: number; member_id: number | null; name: string; title: string; text: string; received_on: string; status: string };
const itemForm = ref<ItemForm | null>(null);
const motionForm = ref<MotionForm | null>(null);
const locked = computed(() => props.meeting.locked || props.meeting.status === "cancelled");
const offices = computed(() => props.bodies.flatMap((b) => b.offices.filter((o) => o.active).map((o) => ({ ...o, body: b.name }))));

const freshItem = (): ItemForm => ({ title: "", description: "", kind: "info", majority: "simple", abstentions_count: null, secret: false, office_id: null, seats: 1, motion_id: null });
const editItem = (i: Item) => (itemForm.value = { id: i.id, title: i.title, description: i.description, kind: i.kind, majority: i.majority, abstentions_count: i.abstentions_count, secret: i.secret, office_id: i.office_id, seats: i.seats, motion_id: i.motion_id });

/** A change of the statutes needs three quarters by law unless the statutes say otherwise (§ 33 BGB). */
function chooseKind(f: ItemForm, kind: ItemForm["kind"]): void {
  if (kind === "statute") f.majority = "three_quarters";
  else if (f.kind === "statute" && f.majority === "three_quarters") f.majority = "simple";
  f.kind = kind;
}
async function apply(work: () => Promise<Meeting>): Promise<boolean> {
  const got = await run(work);
  if (got) emit("update", got);
  return !!got;
}
async function saveItem(): Promise<void> {
  const f = itemForm.value;
  if (!f) return;
  const body = { ...f, meeting_id: props.meeting.id, office_id: f.kind === "election" ? f.office_id : null };
  if (await apply(() => api.post<Meeting>("/assembly/items", body))) itemForm.value = null;
}
const removeItem = (id: number) => apply(() => api.del<Meeting>(`/assembly/items/${id}`));
const move = (i: Item, by: number) =>
  apply(() => api.post<Meeting>("/assembly/items", { id: i.id, meeting_id: props.meeting.id, title: i.title, description: i.description, kind: i.kind, majority: i.majority, abstentions_count: i.abstentions_count, secret: i.secret, office_id: i.office_id, seats: i.seats, motion_id: i.motion_id, pos: Math.max(i.number - 1 + by + (by > 0 ? 1 : 0), 0) }));

function attach(event: Event, itemId: number | null): void {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.addEventListener(
    "load",
    () => {
      void apply(() => api.post<Meeting>("/assembly/attachments", { meeting_id: props.meeting.id, item_id: itemId, file: String(reader.result), name: file.name }));
      input.value = "";
    },
    { once: true },
  );
  reader.readAsDataURL(file);
}
const removeAttachment = (a: Attachment) => apply(() => api.del<Meeting>(`/assembly/attachments/${a.id}`));
const fetchAttachment = (a: Attachment) => run(() => download(`/assembly/attachments/${a.id}/file`));

const freshMotion = (): MotionForm => ({ member_id: null, name: "", title: "", text: "", received_on: todayIso(), status: "received" });
const editMotion = (m: Motion) => (motionForm.value = { id: m.id, member_id: m.member_id, name: m.name, title: m.title, text: m.text, received_on: m.received_on, status: m.status });
async function saveMotion(): Promise<void> {
  const f = motionForm.value;
  if (!f) return;
  if (await apply(() => api.post<Meeting>("/assembly/motions", { ...f, meeting_id: props.meeting.id }))) motionForm.value = null;
}
const removeMotion = (id: number) => apply(() => api.del<Meeting>(`/assembly/motions/${id}`));
const kb = (n: number) => `${Math.max(1, Math.round(n / 1024))} KB`;
</script>

<template>
  <section class="card stack">
    <h2>{{ t("assembly.agenda") }}</h2>
    <ErrorNote :error="error" />
    <p v-if="!meeting.items.length" class="muted">{{ t("assembly.noItems") }}</p>
    <ol class="agenda">
      <li v-for="(i, n) in meeting.items" :key="i.id">
        <div class="item-head">
          <strong>{{ i.title }}</strong>
          <span class="muted small">
            {{ [t(`assembly.itemKinds.${i.kind}`), i.kind !== "info" ? t(`assembly.majorities.${i.majority}`) : "", i.secret ? t("assembly.secret") : "", i.office_name ? `${i.office_name} (${i.seats})` : ""].filter(Boolean).join(" · ") }}
          </span>
          <span v-if="!locked" class="order">
            <button type="button" :disabled="n === 0 || busy" :aria-label="t('assembly.up')" @click="move(i, -1)"><WbIcon name="chevLeft" class="turn" /></button>
            <button type="button" :disabled="n === meeting.items.length - 1 || busy" :aria-label="t('assembly.down')" @click="move(i, 1)"><WbIcon name="chevRight" class="turn" /></button>
          </span>
        </div>
        <p v-if="i.description" class="pre">{{ i.description }}</p>
        <ul v-if="i.attachments.length" class="files">
          <li v-for="a in i.attachments" :key="a.id">
            <button type="button" class="link" @click="fetchAttachment(a)">{{ a.name }}</button>
            <span class="muted small">{{ kb(a.size) }}</span>
            <DeleteButton v-if="!locked" :label="t('common.remove')" :question="t('assembly.sure.attachment', [a.name])" tone="link" :busy="busy" @confirm="removeAttachment(a)" />
          </li>
        </ul>
        <div v-if="!locked" class="actions">
          <button type="button" @click="editItem(i)">{{ t("common.change") }}</button>
          <label class="button file">{{ t("assembly.attach") }}<input type="file" class="sr-only" accept="application/pdf,image/*" @change="attach($event, i.id)" /></label>
          <DeleteButton :label="t('common.remove')" :question="t(i.voted_at || i.notes ? 'assembly.sure.itemDone' : 'assembly.sure.item', [i.title])" :busy="busy" @confirm="removeItem(i.id)" />
        </div>
      </li>
    </ol>
    <form v-if="itemForm" v-reveal="itemForm" class="inline-box stack" @submit.prevent="saveItem">
      <div class="fields">
        <label class="field"><span>{{ t("assembly.itemTitle") }}</span><input v-model="itemForm.title" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("assembly.kind") }}</span>
          <select :value="itemForm.kind" @change="chooseKind(itemForm, ($event.target as HTMLSelectElement).value as ItemForm['kind'])"><option v-for="k in ITEM_KINDS" :key="k" :value="k">{{ t(`assembly.itemKinds.${k}`) }}</option></select>
        </label>
        <label v-if="itemForm.kind !== 'info'" class="field">
          <span>{{ t("assembly.majority") }}</span>
          <select v-model="itemForm.majority"><option v-for="k in MAJORITIES" :key="k" :value="k">{{ t(`assembly.majorities.${k}`) }}</option></select>
        </label>
        <label v-if="itemForm.kind !== 'info'" class="field">
          <span>{{ t("assembly.abstentions") }}</span>
          <select v-model="itemForm.abstentions_count">
            <option :value="null">{{ t("assembly.abstentionsBody") }}</option>
            <option :value="false">{{ t("assembly.abstentionsNot") }}</option>
            <option :value="true">{{ t("assembly.abstentionsCount") }}</option>
          </select>
        </label>
        <template v-if="itemForm.kind === 'election'">
          <label class="field">
            <span>{{ t("assembly.office") }}</span>
            <select v-model.number="itemForm.office_id" required>
              <option v-for="o in offices" :key="o.id" :value="o.id">{{ o.body }}: {{ o.name }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("assembly.seats") }}</span><input v-model.number="itemForm.seats" type="number" min="1" max="50" /></label>
        </template>
        <label v-if="meeting.motions.length" class="field">
          <span>{{ t("assembly.motion") }}</span>
          <select v-model="itemForm.motion_id">
            <option :value="null">–</option>
            <option v-for="m in meeting.motions" :key="m.id" :value="m.id">{{ m.title }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>{{ t("assembly.itemText") }}</span><textarea v-model="itemForm.description" rows="3" /></label>
      <label v-if="itemForm.kind !== 'info'" class="check"><input v-model="itemForm.secret" type="checkbox" /> {{ t("assembly.secretBallot") }}</label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="itemForm = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div v-if="!locked && !itemForm" class="actions">
      <button type="button" class="primary" @click="itemForm = freshItem()">{{ t("assembly.addItem") }}</button>
      <label class="button file">{{ t("assembly.attachMeeting") }}<input type="file" class="sr-only" accept="application/pdf,image/*" @change="attach($event, null)" /></label>
    </div>
    <ul v-if="meeting.attachments.length" class="files">
      <li v-for="a in meeting.attachments" :key="a.id">
        <button type="button" class="link" @click="fetchAttachment(a)">{{ a.name }}</button>
        <span class="muted small">{{ kb(a.size) }}</span>
        <DeleteButton v-if="!locked" :label="t('common.remove')" :question="t('assembly.sure.attachment', [a.name])" tone="link" :busy="busy" @confirm="removeAttachment(a)" />
      </li>
    </ul>
  </section>

  <section class="card stack">
    <h2>{{ t("assembly.motions") }}</h2>
    <p class="muted">{{ meeting.motion_deadline ? t("assembly.motionDeadline", [formatDay(meeting.motion_deadline, locale)]) : t("assembly.noMotionDeadline") }}</p>
    <ul class="plain">
      <li v-for="m in meeting.motions" :key="m.id">
        <strong>{{ m.title }}</strong>
        <span class="muted"> · {{ m.name }} · {{ formatDay(m.received_on, locale) }} · {{ t(`assembly.motionStatus.${m.status}`) }}</span>
        <span v-if="m.late" class="state returned">{{ t("assembly.lateMotion") }}</span>
        <p v-if="m.text" class="pre">{{ m.text }}</p>
        <div v-if="!locked" class="actions">
          <button type="button" @click="editMotion(m)">{{ t("common.change") }}</button>
          <DeleteButton :label="t('common.remove')" :question="t('assembly.sure.motion', [m.title])" :busy="busy" @confirm="removeMotion(m.id)" />
        </div>
      </li>
    </ul>
    <form v-if="motionForm" v-reveal="motionForm" class="inline-box stack" @submit.prevent="saveMotion">
      <MemberPicker :label="t('assembly.motionBy')" :search="searchPeople" :detail="() => ''" @pick="(p) => motionForm && ((motionForm.member_id = p.id), (motionForm.name = `${p.first_name} ${p.last_name}`))" />
      <div class="fields">
        <label class="field"><span>{{ t("assembly.motionByName") }}</span><input v-model="motionForm.name" maxlength="200" @input="motionForm.member_id = null" /></label>
        <label class="field"><span>{{ t("assembly.motionTitle") }}</span><input v-model="motionForm.title" required maxlength="200" /></label>
        <label class="field"><span>{{ t("assembly.receivedOn") }}</span><input v-model="motionForm.received_on" type="date" required /></label>
        <label class="field">
          <span>{{ t("assembly.state") }}</span>
          <select v-model="motionForm.status">
            <option v-for="s in ['received', 'admitted', 'rejected', 'withdrawn']" :key="s" :value="s">{{ t(`assembly.motionStatus.${s}`) }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>{{ t("assembly.motionText") }}</span><textarea v-model="motionForm.text" rows="3" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="motionForm = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div v-else-if="!locked" class="actions"><button type="button" @click="motionForm = freshMotion()">{{ t("assembly.addMotion") }}</button></div>
  </section>
</template>

<style scoped>
.agenda {
  margin: 0;
  padding-left: 1.4em;
  display: grid;
  gap: 12px;
}
.item-head {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
}
.order {
  display: flex;
  gap: 4px;
  margin-left: auto;
}
.order button {
  min-height: 30px;
  padding: 0 10px;
}
@media (pointer: coarse) {
  .order button {
    min-height: 40px;
  }
}
.item-head strong,
.plain strong {
  overflow-wrap: anywhere;
}
.pre {
  white-space: pre-wrap;
  margin: 4px 0;
  overflow-wrap: anywhere;
}
.files,
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.files li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.file {
  position: relative;
}
.file input {
  width: 1px; /* fields are as wide as their line otherwise, also hidden ones */
  min-height: 0;
}
.file:focus-within {
  outline: 2px solid var(--accent-text);
  outline-offset: 1px;
}
.small {
  font-size: 0.85rem;
}
button.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
  overflow-wrap: anywhere;
  white-space: normal;
  text-align: left;
}
</style>
