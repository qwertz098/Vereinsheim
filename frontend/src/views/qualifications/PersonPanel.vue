<script setup lang="ts">
// One person: their qualifications with history (add, change, renew, delete, scans), the groups they lead and, for the
// board and the child protection officer, what they need, the police certificate notes (only what § 72a (5) SGB VIII
// allows: seen, date of issue, by whom, relevant entries or not) and the letter asking for a certificate.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, fetchFile, saveFile } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { me } from "../../session";
import StateChip from "./StateChip.vue";
import { LEVELS, readFile, type PersonDetail, type QualRecord, type QualType } from "./types";

const props = defineProps<{ memberId: number; embedded?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const data = ref<PersonDetail | null>(null);
const types = ref<QualType[]>([]);
const showHistory = ref(false);

interface RecordForm {
  mode: "add" | "edit" | "renew";
  id: number | null;
  type_id: number | null;
  obtained_on: string;
  auto_until: boolean;
  valid_until: string;
  number: string;
  issuer: string;
  hours: string;
  note: string;
  scan: string;
  scan_name: string;
  remove_scan: boolean;
  has_scan: boolean;
  chained: boolean; // part of a history of renewals: its kind stays
}
const form = ref<RecordForm | null>(null);
const certForm = ref<{ kind: "certificate" | "declaration"; issued_on: string; seen_on: string; seen_by: string; clear: boolean } | null>(null);
const volunteer = ref(true);

const load = () =>
  run(async () => {
    data.value = await api.get<PersonDetail>(`/qualifications/people/${props.memberId}`);
    types.value = (await api.get<{ items: QualType[] }>("/qualifications/types")).items;
  });
onMounted(load);

const day = (iso: string | null) => formatDay(iso, locale.value);
const current = computed(() => data.value?.records.filter((r) => r.current) ?? []);
const history = computed(() => data.value?.records.filter((r) => !r.current) ?? []);
const chosenType = computed(() => types.value.find((x) => x.id === form.value?.type_id) ?? null);

function blank(): RecordForm {
  return { mode: "add", id: null, type_id: types.value.find((x) => x.active)?.id ?? null, obtained_on: todayIso(), auto_until: true, valid_until: "", number: "", issuer: "", hours: "", note: "", scan: "", scan_name: "", remove_scan: false, has_scan: false, chained: false };
}
function edit(r: QualRecord): void {
  form.value = { mode: "edit", id: r.id, type_id: r.type_id, obtained_on: r.obtained_on, auto_until: false, valid_until: r.valid_until ?? "", number: r.number, issuer: r.issuer, hours: r.hours === null ? "" : String(r.hours), note: r.note, scan: "", scan_name: "", remove_scan: false, has_scan: Boolean(r.scan), chained: !r.current || r.renews_id !== null };
}
function renew(r: QualRecord): void {
  form.value = { mode: "renew", id: r.id, type_id: r.type_id, obtained_on: todayIso(), auto_until: true, valid_until: "", number: r.number, issuer: r.issuer, hours: "", note: "", scan: "", scan_name: "", remove_scan: false, has_scan: false, chained: true };
}
async function pickScan(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file || !form.value) return;
  form.value.scan = await readFile(file);
  form.value.scan_name = file.name;
}
async function saveRecord(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const until = f.auto_until ? {} : { valid_until: f.valid_until || null };
  const scan = f.scan ? { scan: f.scan, scan_name: f.scan_name } : {};
  const hours = f.hours === "" ? null : Number(f.hours);
  const done =
    f.mode === "renew"
      ? await run(() => api.post(`/qualifications/records/${f.id}/renew`, { obtained_on: f.obtained_on, number: f.number, issuer: f.issuer, hours, note: f.note, ...until, ...scan }))
      : await run(() =>
          api.post("/qualifications/records", {
            ...(f.id ? { id: f.id } : {}),
            member_id: props.memberId,
            type_id: f.type_id,
            obtained_on: f.obtained_on,
            number: f.number,
            issuer: f.issuer,
            hours,
            note: f.note,
            remove_scan: f.remove_scan,
            ...until,
            ...scan,
          }),
        );
  if (done !== undefined) {
    form.value = null;
    await load();
  }
}
async function removeRecord(id: number): Promise<void> {
  if ((await run(() => api.del(`/qualifications/records/${id}`))) !== undefined) {
    await load();
  }
}
const scan = (r: QualRecord) => run(async () => saveFile(await fetchFile(`/qualifications/records/${r.id}/scan`)));

function newCertificate(): void {
  certForm.value = { kind: "certificate", issued_on: "", seen_on: todayIso(), seen_by: me.value?.name || me.value?.login || "", clear: true };
}
async function saveCertificate(): Promise<void> {
  const c = certForm.value;
  if (!c) return;
  const body = { member_id: props.memberId, kind: c.kind, seen_on: c.seen_on, seen_by: c.seen_by, clear: c.clear, ...(c.kind === "certificate" ? { issued_on: c.issued_on || null } : {}) };
  if ((await run(() => api.post("/qualifications/certificates", body))) !== undefined) {
    certForm.value = null;
    await load();
  }
}
async function removeCertificate(id: number): Promise<void> {
  if ((await run(() => api.del(`/qualifications/certificates/${id}`))) !== undefined) {
    await load();
  }
}
async function setRequirement(value: string): Promise<void> {
  const answer = await run(() => api.patch<PersonDetail>(`/qualifications/people/${props.memberId}/requirement`, { requirement: value }));
  if (answer) data.value = answer;
}
async function letter(): Promise<void> {
  await run(async () => saveFile(await fetchFile(`/qualifications/people/${props.memberId}/letter`, { volunteer: String(volunteer.value) })));
  await load();
}
function recordLabel(r: QualRecord): string {
  return r.valid_until ? t("qualifications.until", [r.type_name, day(r.valid_until)]) : t("qualifications.unlimited", [r.type_name]);
}
</script>

<template>
  <div class="stack">
    <div v-if="!embedded"><button type="button" @click="emit('close')">{{ t("qualifications.back") }}</button></div>
    <ErrorNote :error="error" />
    <template v-if="data">
      <h2 class="name">{{ data.name }}</h2>
      <p v-if="data.leads.length" class="muted">
        {{ data.leads.map((l) => `${t(`qualifications.role.${l.role}`)} ${l.name}${l.minors ? ` (${t("qualifications.minors")})` : ""}`).join(" · ") }}
      </p>
      <p v-if="data.archived" class="note">{{ t("qualifications.archived") }}</p>

      <section class="card stack">
        <h3>{{ t("qualifications.records") }}</h3>
        <p v-if="!current.length" class="muted">{{ t("qualifications.noRecords") }}</p>
        <ul class="plain">
          <li v-for="r in current" :key="r.id" class="stack tight">
            <StateChip :state="r.state" :label="recordLabel(r)" />
            <span class="muted small">
              {{ [t("qualifications.obtained", [day(r.obtained_on)]), r.number, r.issuer, r.hours !== null ? t("qualifications.hoursDone", [r.hours, r.renewal_hours ?? "–"]) : "", r.note].filter(Boolean).join(" · ") }}
            </span>
            <div v-if="r.scan || !data.archived" class="actions">
              <button v-if="r.scan" type="button" @click="scan(r)">{{ t("qualifications.scan") }}</button>
              <template v-if="!data.archived">
                <button type="button" @click="edit(r)">{{ t("common.change") }}</button>
                <button type="button" @click="renew(r)">{{ t("qualifications.renew") }}</button>
                <DeleteButton :label="t('common.delete')" :question="t('qualifications.deleteAsk')" :busy="busy" @confirm="removeRecord(r.id)" />
              </template>
            </div>
          </li>
        </ul>
        <div v-if="history.length">
          <button type="button" class="link" @click="showHistory = !showHistory">{{ t("qualifications.history", [history.length]) }}</button>
          <ul v-if="showHistory" class="plain muted small">
            <li v-for="r in history" :key="r.id">
              {{ recordLabel(r) }} · {{ t("qualifications.obtained", [day(r.obtained_on)]) }}
              <div class="actions">
                <button v-if="r.scan" type="button" @click="scan(r)">{{ t("qualifications.scan") }}</button>
                <template v-if="!data.archived">
                  <button type="button" @click="edit(r)">{{ t("common.change") }}</button>
                  <DeleteButton :label="t('common.delete')" :question="t('qualifications.deleteAsk')" :busy="busy" @confirm="removeRecord(r.id)" />
                </template>
              </div>
            </li>
          </ul>
        </div>
        <div v-if="!form && !data.archived" class="actions">
          <button type="button" class="primary" :disabled="!types.some((x) => x.active)" @click="form = blank()">{{ t("qualifications.addRecord") }}</button>
          <span v-if="!types.length" class="muted small">{{ t("qualifications.noTypes") }}</span>
        </div>
        <form v-if="form" class="stack sub" @submit.prevent="saveRecord">
          <h4>{{ t(`qualifications.form.${form.mode}`) }}</h4>
          <div class="fields">
            <label class="field">
              <span>{{ t("qualifications.type") }}</span>
              <select v-model.number="form.type_id" :disabled="form.chained" required>
                <option v-for="x in types.filter((x) => x.active || x.id === form?.type_id)" :key="x.id" :value="x.id">{{ x.name }}</option>
              </select>
            </label>
            <label class="field"><span>{{ form.mode === "renew" ? t("qualifications.renewedOn") : t("qualifications.obtainedOn") }}</span><input v-model="form.obtained_on" type="date" required /></label>
            <label class="field"><span>{{ t("qualifications.number") }}</span><input v-model="form.number" maxlength="200" /></label>
            <label class="field"><span>{{ t("qualifications.issuer") }}</span><input v-model="form.issuer" maxlength="200" /></label>
            <label class="field"><span>{{ t("qualifications.hours") }}</span><input v-model="form.hours" type="number" min="0" max="10000" /></label>
          </div>
          <label v-if="form.mode !== 'edit'" class="check"><input v-model="form.auto_until" type="checkbox" /> {{ chosenType?.validity_years ? t("qualifications.autoUntil", [chosenType.validity_years]) : t("qualifications.autoUnlimited") }}</label>
          <p v-if="form.mode === 'renew' && form.auto_until && chosenType?.kind === 'licence' && chosenType.validity_years" class="muted small">{{ t("qualifications.licenceCap") }}</p>
          <label v-if="!form.auto_until" class="field narrow"><span>{{ t("qualifications.validUntil") }}</span><input v-model="form.valid_until" type="date" /></label>
          <label class="field"><span>{{ t("qualifications.note") }}</span><textarea v-model="form.note" rows="2" maxlength="2000" /></label>
          <label class="field">
            <span>{{ t("qualifications.scanFile") }}</span>
            <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" @change="pickScan" />
          </label>
          <label v-if="form.has_scan && !form.scan" class="check"><input v-model="form.remove_scan" type="checkbox" /> {{ t("qualifications.removeScan") }}</label>
          <p class="muted small">{{ t("qualifications.scanHint") }}</p>
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
            <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
      </section>

      <section v-if="data.proof && data.certificates" class="card stack">
        <h3>{{ t("qualifications.certificateTitle") }}</h3>
        <StateChip :state="data.proof.state" :label="`${t(`qualifications.proof.${data.proof.state}`)}${data.proof.until && data.proof.state !== 'missing' ? ` · ${t('qualifications.countsUntil', [day(data.proof.until)])}` : ''}`" />
        <p class="muted small">{{ t(`qualifications.needs.${data.proof.needed}`) }}</p>
        <label class="field narrow">
          <span>{{ t("qualifications.requirement") }}</span>
          <select :value="data.proof.requirement" :disabled="busy || data.archived" @change="setRequirement(($event.target as HTMLSelectElement).value)">
            <option value="auto">{{ t("qualifications.requirementAuto") }}</option>
            <option v-for="l in LEVELS" :key="l" :value="l">{{ t(`qualifications.level.${l}`) }}</option>
          </select>
        </label>
        <ul class="plain">
          <li v-for="c in data.certificates" :key="c.id" class="line">
            <span>
              {{ c.kind === "certificate" ? t("qualifications.certSeen", [day(c.issued_on), day(c.seen_on), c.seen_by]) : t("qualifications.declSigned", [day(c.seen_on), c.seen_by]) }}
              <strong v-if="!c.clear" class="bad">{{ t("qualifications.entries") }}</strong>
            </span>
            <DeleteButton :label="t('qualifications.deleteNote')" :question="t('qualifications.deleteNoteAsk')" :busy="busy" @confirm="removeCertificate(c.id)" />
          </li>
        </ul>
        <div v-if="!certForm && !data.archived" class="actions">
          <button type="button" class="primary" @click="newCertificate">{{ t("qualifications.addCertificate") }}</button>
        </div>
        <form v-if="certForm" class="stack sub" @submit.prevent="saveCertificate">
          <div class="fields">
            <label class="field">
              <span>{{ t("qualifications.certKind") }}</span>
              <select v-model="certForm.kind">
                <option value="certificate">{{ t("qualifications.kindCertificate") }}</option>
                <option value="declaration">{{ t("qualifications.kindDeclaration") }}</option>
              </select>
            </label>
            <label v-if="certForm.kind === 'certificate'" class="field"><span>{{ t("qualifications.issuedOn") }}</span><input v-model="certForm.issued_on" type="date" required /></label>
            <label class="field"><span>{{ certForm.kind === "certificate" ? t("qualifications.seenOn") : t("qualifications.signedOn") }}</span><input v-model="certForm.seen_on" type="date" required /></label>
            <label class="field"><span>{{ certForm.kind === "certificate" ? t("qualifications.seenBy") : t("qualifications.receivedBy") }}</span><input v-model="certForm.seen_by" required maxlength="200" /></label>
          </div>
          <label v-if="certForm.kind === 'certificate'" class="check"><input v-model="certForm.clear" type="checkbox" /> {{ t("qualifications.clear") }}</label>
          <p v-if="certForm.kind === 'certificate'" class="muted small">{{ t("qualifications.lawHint") }} {{ t("qualifications.maxAgeHint", data.max_age_months) }}</p>
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
            <button type="button" @click="certForm = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
        <div v-if="!data.archived" class="stack tight">
          <label class="check"><input v-model="volunteer" type="checkbox" data-not-saved /> {{ t("qualifications.volunteer") }}</label>
          <div class="actions">
            <button type="button" :disabled="busy" @click="letter">{{ t("qualifications.letter") }}</button>
            <span v-if="data.proof.invited_on" class="muted small">{{ t("qualifications.invitedOn", [day(data.proof.invited_on)]) }}</span>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.tight > span.small {
  display: block;
}
.name {
  overflow-wrap: anywhere;
}
.plain {
  list-style: none;
  margin: 0;
  padding: 0;
}
.plain > li {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
  min-width: 0;
  overflow-wrap: anywhere;
}
.tight {
  gap: 6px;
}
.line {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  align-items: center;
  justify-content: space-between;
}
.small {
  font-size: 0.85rem;
}
.sub {
  border-top: 1px solid var(--line);
  padding-top: 12px;
}
.bad {
  color: var(--danger);
}
button.link {
  border: 0;
  background: none;
  padding: 0;
  color: var(--accent);
  text-decoration: underline;
}
.actions {
  flex-wrap: wrap;
}
</style>
