<script setup lang="ts">
// The bodies with the rules of the statutes (invitation, who may vote, proxies, quorum), their offices with today's
// holders and the history; terms that end soon on top. Changing is the board's.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { can } from "../../session";
import { departmentOptions } from "../../structure";
import type { Structure } from "../../types";
import type { Body, Office, Term } from "./types";
import { BODY_KINDS, FORMS, OFFICE_KINDS, searchPeople } from "./types";

type BodyForm = Omit<Body, "id" | "offices" | "meetings" | "department_name"> & { id?: number };
type OfficeForm = Omit<Office, "id" | "holders" | "vacant"> & { id?: number };
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const bodies = ref<Body[]>([]);
const expiring = ref<Term[]>([]);
const structure = ref<Structure | null>(null);
const departments = departmentOptions(structure);
const bodyForm = ref<BodyForm | null>(null);
const officeForm = ref<OfficeForm | null>(null);
const holderFor = ref<{ office: Office; member_id: number | null; name: string; start_on: string } | null>(null);
const ending = ref<{ term: Term; ended_on: string; reason: string } | null>(null);
const history = ref<Record<number, Term[]>>({});

const load = () =>
  run(async () => {
    const needs = !structure.value && can("members.read");
    const [b, s] = await Promise.all([api.get<{ items: Body[]; expiring: Term[] }>("/assembly/bodies"), needs ? api.get<Structure>("/departments") : Promise.resolve(structure.value)]);
    bodies.value = b.items;
    expiring.value = b.expiring;
    structure.value = s;
  });
onMounted(load);

const freshBody = (): BodyForm => ({
  name: "", kind: "general", department_id: null, invite_days: 14, invite_forms: ["email", "post"], motion_days: 7, voters: "members", min_age: 16,
  max_age: null, min_months: 0, active_only: false, minors: "none", proxies: false, proxy_limit: 1, quorum_kind: "none", quorum_value: 0,
  abstentions_count: false, calendar: true, active: true, sort: 0,
});
const editBody = (b: Body) => {
  const { offices, meetings, department_name, ...rest } = b;
  void offices;
  void meetings;
  void department_name;
  bodyForm.value = { ...rest };
};
const num = (v: unknown) => (v === null || v === undefined || String(v) === "" ? null : Number(v));
async function saveBody(): Promise<void> {
  const f = bodyForm.value;
  if (!f) return;
  if ((await run(() => api.post("/assembly/bodies", { ...f, min_age: num(f.min_age), max_age: num(f.max_age) }))) !== undefined) {
    bodyForm.value = null;
    await load();
  }
}
async function removeBody(id: number): Promise<void> {
  if ((await run(() => api.del(`/assembly/bodies/${id}`))) !== undefined) {
    bodyForm.value = null;
    await load();
  }
}
const freshOffice = (body: Body): OfficeForm => ({ body_id: body.id, name: "", kind: "other", seats: 1, term_years: 2, until_successor: true, active: true, sort: body.offices.length + 1 });
const editOffice = (o: Office) => {
  const { holders, vacant, ...rest } = o;
  void holders;
  void vacant;
  officeForm.value = { ...rest };
};
async function saveOffice(): Promise<void> {
  if ((await run(() => api.post("/assembly/offices", officeForm.value))) !== undefined) {
    officeForm.value = null;
    await load();
  }
}
async function removeOffice(id: number): Promise<void> {
  if ((await run(() => api.del(`/assembly/offices/${id}`))) !== undefined) {
    officeForm.value = null;
    await load();
  }
}
async function addHolder(): Promise<void> {
  const h = holderFor.value;
  if (!h || h.member_id === null) return;
  if ((await run(() => api.post("/assembly/terms", { office_id: h.office.id, member_id: h.member_id, start_on: h.start_on }))) !== undefined) {
    holderFor.value = null;
    await load();
  }
}
async function endTerm(): Promise<void> {
  const e = ending.value;
  if (!e) return;
  if ((await run(() => api.post(`/assembly/terms/${e.term.id}/end`, { ended_on: e.ended_on, reason: e.reason }))) !== undefined) {
    ending.value = null;
    await load();
  }
}
async function showHistory(o: Office): Promise<void> {
  if (history.value[o.id]) {
    delete history.value[o.id];
    return;
  }
  const got = await run(() => api.get<{ items: Term[] }>("/assembly/terms", { office_id: o.id }));
  if (got) history.value[o.id] = got.items;
}
const period = (x: Term) => `${formatDay(x.start_on, locale.value)} – ${x.ended_on ? formatDay(x.ended_on, locale.value) : x.end_on ? formatDay(x.end_on, locale.value) : t("assembly.open")}`;
const rules = (b: Body) =>
  [
    t(`assembly.voters.${b.voters}`) + (b.department_name ? ` (${b.department_name})` : ""),
    b.min_age !== null ? t("assembly.fromAge", [b.min_age]) : "",
    b.max_age !== null ? t("assembly.toAge", [b.max_age]) : "",
    b.minors !== "none" ? t(`assembly.minors.${b.minors}`) : "",
    t("assembly.inviteDays", [b.invite_days]),
    b.invite_forms.map((f) => t(`assembly.forms.${f}`)).join("/"),
    b.proxies ? t("assembly.proxies", [b.proxy_limit]) : "",
    b.quorum_kind === "count" ? t("assembly.quorumCount", [b.quorum_value]) : b.quorum_kind === "percent" ? t("assembly.quorumPercent", [b.quorum_value]) : "",
  ].filter(Boolean).join(" · ");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="expiring.length" class="card stack">
      <h2>{{ t("assembly.expiring") }}</h2>
      <ul class="plain">
        <li v-for="x in expiring" :key="x.id">
          <strong>{{ x.name }}</strong> · {{ bodies.flatMap((b) => b.offices).find((o) => o.id === x.office_id)?.name }} ·
          <span :class="x.state === 'overdue' ? 'warn' : 'muted'">{{ x.state === "overdue" ? t("assembly.overdue", [formatDay(x.end_on, locale)]) : t("assembly.endsOn", [formatDay(x.end_on, locale)]) }}</span>
        </li>
      </ul>
    </section>
    <div v-if="can('assembly') && !bodyForm" class="actions"><button type="button" class="primary" @click="bodyForm = freshBody()">{{ t("assembly.newBody") }}</button></div>
    <form v-if="bodyForm" class="card stack" @submit.prevent="saveBody">
      <div class="fields">
        <label class="field"><span>{{ t("assembly.bodyName") }}</span><input v-model="bodyForm.name" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("assembly.kind") }}</span>
          <select v-model="bodyForm.kind"><option v-for="k in BODY_KINDS" :key="k" :value="k">{{ t(`assembly.bodyKinds.${k}`) }}</option></select>
        </label>
        <label class="field">
          <span>{{ t("assembly.department") }}</span>
          <select v-model="bodyForm.department_id"><option :value="null">–</option><option v-for="d in departments" :key="d.id" :value="d.id">{{ d.label }}</option></select>
        </label>
        <label class="field">
          <span>{{ t("assembly.whoVotes") }}</span>
          <select v-model="bodyForm.voters"><option v-for="v in ['members', 'department', 'offices']" :key="v" :value="v">{{ t(`assembly.voters.${v}`) }}</option></select>
        </label>
        <label class="field"><span>{{ t("assembly.minAge") }}</span><input v-model="bodyForm.min_age" type="number" min="0" max="120" /></label>
        <label class="field"><span>{{ t("assembly.maxAge") }}</span><input v-model="bodyForm.max_age" type="number" min="0" max="120" /></label>
        <label class="field"><span>{{ t("assembly.minMonths") }}</span><input v-model.number="bodyForm.min_months" type="number" min="0" max="600" /></label>
        <label class="field">
          <span>{{ t("assembly.minorsLabel") }}</span>
          <select v-model="bodyForm.minors"><option v-for="v in ['none', 'guardians_invited', 'guardians_vote']" :key="v" :value="v">{{ t(`assembly.minors.${v}`) }}</option></select>
        </label>
        <label class="field"><span>{{ t("assembly.inviteDaysLabel") }}</span><input v-model.number="bodyForm.invite_days" type="number" min="0" max="365" /></label>
        <label class="field"><span>{{ t("assembly.motionDays") }}</span><input v-model.number="bodyForm.motion_days" type="number" min="0" max="365" /></label>
        <label class="field">
          <span>{{ t("assembly.quorum") }}</span>
          <select v-model="bodyForm.quorum_kind"><option v-for="v in ['none', 'count', 'percent']" :key="v" :value="v">{{ t(`assembly.quorumKinds.${v}`) }}</option></select>
        </label>
        <label v-if="bodyForm.quorum_kind !== 'none'" class="field"><span>{{ t("assembly.quorumValue") }}</span><input v-model.number="bodyForm.quorum_value" type="number" min="0" /></label>
        <label v-if="bodyForm.proxies" class="field"><span>{{ t("assembly.proxyLimit") }}</span><input v-model.number="bodyForm.proxy_limit" type="number" min="1" max="50" /></label>
      </div>
      <fieldset class="checks">
        <legend>{{ t("assembly.inviteForms") }}</legend>
        <label v-for="f in FORMS" :key="f" class="check"><input v-model="bodyForm.invite_forms" type="checkbox" :value="f" /> {{ t(`assembly.forms.${f}`) }}</label>
      </fieldset>
      <label class="check"><input v-model="bodyForm.active_only" type="checkbox" /> {{ t("assembly.activeOnly") }}</label>
      <label class="check"><input v-model="bodyForm.proxies" type="checkbox" /> {{ t("assembly.proxiesAllowed") }}</label>
      <label class="check"><input v-model="bodyForm.abstentions_count" type="checkbox" /> {{ t("assembly.abstentionsCountBody") }}</label>
      <label class="check"><input v-model="bodyForm.calendar" type="checkbox" /> {{ t("assembly.inCalendar") }}</label>
      <label class="check"><input v-model="bodyForm.active" type="checkbox" /> {{ t("assembly.active") }}</label>
      <p class="muted small">{{ t("assembly.noLegalAdvice") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="bodyForm = null">{{ t("common.cancel") }}</button>
        <button v-if="bodyForm.id" type="button" class="danger" @click="removeBody(bodyForm.id)">{{ t("common.delete") }}</button>
      </div>
    </form>

    <section v-for="b in bodies" :key="b.id" class="card stack">
      <div class="head">
        <h2>{{ b.name }}</h2>
        <span v-if="!b.active" class="state">{{ t("assembly.inactive") }}</span>
        <button v-if="can('assembly')" type="button" @click="editBody(b)">{{ t("common.change") }}</button>
      </div>
      <p class="muted small">{{ rules(b) }}</p>
      <ul class="offices">
        <li v-for="o in b.offices" :key="o.id">
          <div class="head">
            <strong>{{ o.name }}</strong>
            <span class="muted small">{{ t("assembly.officeInfo", [o.seats, o.term_years || "–"]) }}</span>
            <span v-if="o.vacant" class="state returned">{{ t("assembly.vacant", [o.vacant]) }}</span>
          </div>
          <ul class="plain">
            <li v-for="h in o.holders" :key="h.id">
              {{ h.name }} <span class="muted">· {{ period(h) }}</span>
              <span v-if="h.state !== 'current'" class="state" :class="{ returned: h.state === 'overdue', expected: h.state === 'future' }">{{ t(`assembly.termState.${h.state}`) }}</span>
              <span v-if="h.meeting_title" class="muted small"> · {{ t("assembly.electedAt", [h.meeting_title]) }}</span>
              <button v-if="can('assembly') && !h.ended_on" type="button" class="quiet" @click="ending = { term: h, ended_on: todayIso(), reason: 'resigned' }">{{ t("assembly.endTerm") }}</button>
            </li>
          </ul>
          <form v-if="ending && o.holders.some((h) => h.id === ending?.term.id)" class="inline-box stack" @submit.prevent="endTerm">
            <div class="fields">
              <label class="field"><span>{{ t("assembly.endedOn") }}</span><input v-model="ending.ended_on" type="date" required /></label>
              <label class="field">
                <span>{{ t("assembly.reason") }}</span>
                <select v-model="ending.reason"><option v-for="r in ['resigned', 'removed', 'term']" :key="r" :value="r">{{ t(`assembly.endReason.${r}`) }}</option></select>
              </label>
            </div>
            <div class="actions">
              <button type="submit" class="primary" :disabled="busy">{{ t("assembly.endTerm") }}</button>
              <button type="button" @click="ending = null">{{ t("common.cancel") }}</button>
            </div>
          </form>
          <div class="actions">
            <button v-if="can('assembly')" type="button" @click="holderFor = { office: o, member_id: null, name: '', start_on: todayIso() }">{{ t("assembly.addHolder") }}</button>
            <button type="button" @click="showHistory(o)">{{ t("assembly.history") }}</button>
            <button v-if="can('assembly')" type="button" class="quiet" @click="editOffice(o)">{{ t("common.change") }}</button>
          </div>
          <form v-if="holderFor?.office.id === o.id" class="inline-box stack" @submit.prevent="addHolder">
            <MemberPicker :label="t('assembly.holder')" :search="searchPeople" :detail="() => ''" @pick="(p) => holderFor && ((holderFor.member_id = p.id), (holderFor.name = `${p.first_name} ${p.last_name}`))" />
            <p v-if="holderFor.name">{{ holderFor.name }}</p>
            <label class="field"><span>{{ t("assembly.startOn") }}</span><input v-model="holderFor.start_on" type="date" required /></label>
            <div class="actions">
              <button type="submit" class="primary" :disabled="busy || holderFor.member_id === null">{{ t("common.save") }}</button>
              <button type="button" @click="holderFor = null">{{ t("common.cancel") }}</button>
            </div>
          </form>
          <ul v-if="history[o.id]" class="plain hist">
            <li v-for="h in history[o.id]" :key="h.id">
              {{ h.name || t("assembly.deletedPerson") }} <span class="muted">· {{ period(h) }}<template v-if="h.end_reason"> · {{ t(`assembly.endReason.${h.end_reason}`) }}</template></span>
            </li>
          </ul>
        </li>
      </ul>
      <form v-if="officeForm && officeForm.body_id === b.id" class="inline-box stack" @submit.prevent="saveOffice">
        <div class="fields">
          <label class="field"><span>{{ t("assembly.officeName") }}</span><input v-model="officeForm.name" required maxlength="200" /></label>
          <label class="field">
            <span>{{ t("assembly.kind") }}</span>
            <select v-model="officeForm.kind"><option v-for="k in OFFICE_KINDS" :key="k" :value="k">{{ t(`assembly.officeKinds.${k}`) }}</option></select>
          </label>
          <label class="field"><span>{{ t("assembly.seats") }}</span><input v-model.number="officeForm.seats" type="number" min="1" max="50" /></label>
          <label class="field"><span>{{ t("assembly.termYears") }}</span><input v-model.number="officeForm.term_years" type="number" min="0" max="10" /></label>
        </div>
        <label class="check"><input v-model="officeForm.until_successor" type="checkbox" /> {{ t("assembly.untilSuccessor") }}</label>
        <label class="check"><input v-model="officeForm.active" type="checkbox" /> {{ t("assembly.active") }}</label>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button type="button" @click="officeForm = null">{{ t("common.cancel") }}</button>
          <button v-if="officeForm.id" type="button" class="danger" @click="removeOffice(officeForm.id)">{{ t("common.delete") }}</button>
        </div>
      </form>
      <div v-else-if="can('assembly')" class="actions"><button type="button" @click="officeForm = freshOffice(b)">{{ t("assembly.addOffice") }}</button></div>
    </section>
    <p v-if="!bodies.length" class="muted">{{ t("assembly.noBodies") }}</p>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.head h2 {
  margin: 0;
  overflow-wrap: anywhere;
}
.offices,
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 10px;
}
.plain {
  gap: 4px;
}
.offices > li {
  border-top: 1px solid var(--line);
  padding-top: 8px;
}
.checks {
  border: 0;
  padding: 0;
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.small {
  font-size: 0.85rem;
}
.warn {
  color: var(--warn);
}
.quiet {
  background: none;
}
.hist {
  font-size: 0.9rem;
}
</style>
