<script setup lang="ts">
// Keys: who holds which key, handing one out (the member signs on the screen, the deposit is noted), taking it back
// (signed again), a lost key, the receipt as PDF, and the keys of members who leave the club.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money } from "../../money";
import type { MemberHit } from "../../types";
import FileButton from "../pettycash/FileButton.vue";
import { readAmount } from "./forms";
import { loadFacilityNotices } from "./notices";
import type { DueKey, Facility, Key, KeyIssue } from "./types";

const { t, locale } = useI18n();
const keys = ref<Key[]>([]);
const due = ref<DueKey[]>([]);
const facilities = ref<Facility[]>([]);
const currency = ref("EUR");
const usualDeposit = ref<number | null>(null);
const loaded = ref(false); // a new key starts with the usual deposit, so the form waits for it
const amountWrong = ref(false);
const form = ref<{ id: number | null; number: string; doors: string; facility_id: number | null; deposit: string; state: string; note: string } | null>(null);
const issue = ref<{ key: Key; member: MemberHit | null; issued_on: string; deposit: string; deposit_paid: boolean; note: string; signature: Signature | null } | null>(null);
const back = ref<{ key: Key; returned_on: string; deposit_back: boolean; note: string; signature: Signature | null } | null>(null);
const history = ref<{ key: Key; issues: KeyIssue[] } | null>(null);
const sent = ref<{ emails: number; without_email: number } | null>(null);
const { error, busy, run } = useAction();
const searchMembers = (text: string) => api.get<{ items: MemberHit[] }>("/facilities/members", { q: text, limit: 8 });
const amount = (v: number | null) => (v === null ? "" : money(v, locale.value, currency.value));

const load = () =>
  run(async () => {
    const [k, d, f] = await Promise.all([
      api.get<{ items: Key[]; currency: string; key_deposit: number | null }>("/facilities/keys"),
      api.get<{ items: DueKey[] }>("/facilities/keys/due"),
      api.get<{ items: Facility[] }>("/facilities"),
    ]);
    keys.value = k.items;
    currency.value = k.currency;
    usualDeposit.value = k.key_deposit;
    loaded.value = true;
    due.value = d.items;
    facilities.value = f.items;
    await loadFacilityNotices();
  });

const typed = (deposit: number | null) => (deposit === null ? "" : fromMinor(deposit));
function newKey(): void {
  amountWrong.value = false;
  form.value = { id: null, number: "", doors: "", facility_id: null, deposit: typed(usualDeposit.value), state: "active", note: "" };
}
function editKey(k: Key): void {
  amountWrong.value = false;
  form.value = { id: k.id, number: k.number, doors: k.doors, facility_id: k.facility_id, deposit: typed(k.deposit), state: k.state === "issued" || k.state === "available" ? "active" : k.state, note: k.note };
}
function newIssue(k: Key): void {
  amountWrong.value = false;
  issue.value = { key: k, member: null, issued_on: todayIso(), deposit: typed(k.deposit), deposit_paid: false, note: "", signature: null };
}

const saveKey = () =>
  run(async () => {
    const f = form.value!;
    const { value, wrong } = readAmount(f.deposit);
    amountWrong.value = wrong;
    if (wrong) return;
    await api.post("/facilities/keys", { ...f, id: f.id ?? undefined, deposit: value });
    form.value = null;
    await load();
  });

const removeKey = (id: number) =>
  run(async () => {
    await api.del(`/facilities/keys/${id}`);
    form.value = null;
    if (history.value?.key.id === id) history.value = null;
    await load();
  });

const doIssue = () =>
  run(async () => {
    const i = issue.value!;
    const { value, wrong } = readAmount(i.deposit);
    amountWrong.value = wrong;
    if (wrong) return;
    // an emptied field is no deposit (null), not the key's usual one
    await api.post(`/facilities/keys/${i.key.id}/issue`, {
      member_id: i.member!.id, issued_on: i.issued_on, signature: i.signature, deposit: value,
      deposit_paid: i.deposit_paid, note: i.note,
    });
    issue.value = null;
    await load();
  });

const doReturn = () =>
  run(async () => {
    const b = back.value!;
    await api.post(`/facilities/key-issues/${b.key.issue_id}/return`, { returned_on: b.returned_on, signature: b.signature, deposit_back: b.deposit_back, note: b.note });
    back.value = null;
    await load();
  });

const lost = (k: Key) =>
  run(async () => {
    await api.post(`/facilities/key-issues/${k.issue_id}/lost`, {});
    await load();
  });

const openHistory = (k: Key) =>
  run(async () => {
    history.value = await api.get(`/facilities/keys/${k.id}`);
  });

const receipt = (id: number) => run(() => download(`/facilities/key-issues/${id}/receipt`));

const remind = () =>
  run(async () => {
    sent.value = await api.post("/facilities/keys/remind", {});
    await load();
  });

const about = (k: Key) =>
  [k.doors, k.facility_name, k.issue_deposit === null ? "" : t("facilities.depositShort", [amount(k.issue_deposit), k.deposit_paid ? t("facilities.paid") : t("facilities.notPaid")])]
    .filter(Boolean)
    .join(" · ");
const leaving = (value: string | null) => (value === "archived" ? t("facilities.archived") : t("facilities.leavesOn", [formatDay(value, locale.value)]));

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="due.length" class="card stack">
      <h2>{{ t("facilities.keysDue", [due.length]) }}</h2>
      <p class="muted">{{ t("facilities.keysDueIntro") }}</p>
      <div v-for="d in due" :key="d.issue_id" class="row">
        <span class="grow"><strong>{{ d.number }}</strong> · {{ d.holder }} · <span class="warn">{{ leaving(d.leaving) }}</span><small v-if="d.reminded_on" class="muted"> · {{ t("facilities.remindedOn", [formatDay(d.reminded_on, locale)]) }}</small></span>
      </div>
      <div class="actions"><button type="button" :disabled="busy" @click="remind">{{ t("facilities.remindKeys") }}</button></div>
      <p v-if="sent" class="note">{{ t("facilities.remindSent", [sent.emails, sent.without_email]) }}</p>
    </section>
    <div class="actions">
      <button type="button" class="primary" :disabled="!loaded" @click="newKey">{{ t("facilities.newKey") }}</button>
      <FileButton path="/facilities/export" download="/facilities/downloads" :body="{ what: 'keys', format: 'pdf' }" :label="t('facilities.keyListPdf')" @error="error = $event" />
      <FileButton path="/facilities/export" download="/facilities/downloads" :body="{ what: 'keys', format: 'xlsx' }" :label="t('facilities.asExcel')" @error="error = $event" />
    </div>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="saveKey">
      <h2>{{ t("facilities.key") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("facilities.keyNumber") }}</span><input v-model="form.number" required maxlength="40" /></label>
        <label class="field">
          <span>{{ t("facilities.facility") }}</span>
          <select v-model="form.facility_id">
            <option :value="null">–</option>
            <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.deposit", [currency]) }}</span><input v-model="form.deposit" inputmode="decimal" :aria-invalid="amountWrong" /></label>
      </div>
      <p v-if="amountWrong" class="note error" role="alert">{{ t("fees.rates.amountWrong") }}</p>
      <label class="field"><span>{{ t("facilities.doors") }}</span><input v-model="form.doors" maxlength="2000" /></label>
      <div class="fields">
        <label class="field">
          <span>{{ t("facilities.keyState") }}</span>
          <select v-model="form.state">
            <option value="active">{{ t("facilities.keyStates.active") }}</option>
            <option value="lost">{{ t("facilities.keyStates.lost") }}</option>
            <option value="retired">{{ t("facilities.keyStates.retired") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="form.note" maxlength="2000" /></label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id" :label="t('facilities.deleteKey')" :question="t('facilities.confirmDeleteKey')" :busy="busy" @confirm="removeKey(form.id)" />
      </div>
    </form>
    <form v-if="issue" v-reveal="issue.key.id" class="card stack" @submit.prevent="doIssue">
      <h2>{{ t("facilities.issueTitle", [issue.key.number]) }}</h2>
      <p v-if="issue.member" class="row">
        <span class="grow">{{ issue.member.first_name }} {{ issue.member.last_name }}</span>
        <button type="button" @click="issue.member = null">{{ t("common.change") }}</button>
      </p>
      <MemberPicker v-else :label="t('facilities.toMember')" :search="searchMembers" @pick="issue.member = $event" />
      <div class="fields">
        <label class="field"><span>{{ t("facilities.issuedOn") }}</span><input v-model="issue.issued_on" type="date" :max="todayIso()" required /></label>
        <label class="field"><span>{{ t("facilities.deposit", [currency]) }}</span><input v-model="issue.deposit" inputmode="decimal" :aria-invalid="amountWrong" /></label>
      </div>
      <p v-if="amountWrong" class="note error" role="alert">{{ t("fees.rates.amountWrong") }}</p>
      <label class="check"><input v-model="issue.deposit_paid" type="checkbox" /> {{ t("facilities.depositPaid") }}</label>
      <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="issue.note" maxlength="2000" /></label>
      <p class="muted">{{ t("facilities.keyTerms") }}</p>
      <SignaturePad v-model="issue.signature" :label="t('facilities.signIssue')" :name="issue.member ? `${issue.member.first_name} ${issue.member.last_name}` : ''" />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || !issue.member || !issue.signature">{{ t("facilities.issue") }}</button>
        <button type="button" @click="issue = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <form v-if="back" v-reveal="back.key.id" class="card stack" @submit.prevent="doReturn">
      <h2>{{ t("facilities.returnTitle", [back.key.number, back.key.holder]) }}</h2>
      <label class="field narrow"><span>{{ t("facilities.returnedOn") }}</span><input v-model="back.returned_on" type="date" :min="back.key.issued_on" :max="todayIso()" required /></label>
      <label v-if="back.key.issue_deposit !== null" class="check"><input v-model="back.deposit_back" type="checkbox" /> {{ t("facilities.depositBack", [amount(back.key.issue_deposit)]) }}</label>
      <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="back.note" maxlength="2000" /></label>
      <SignaturePad v-model="back.signature" :label="t('facilities.signReturn')" :name="back.key.holder" />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || !back.signature">{{ t("facilities.takeBack") }}</button>
        <button type="button" @click="back = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <section v-if="history" v-reveal="history.key.id" class="card stack">
      <div class="head">
        <h2>{{ t("facilities.keyHistory", [history.key.number]) }}</h2>
        <button type="button" @click="history = null">{{ t("common.close") }}</button>
      </div>
      <p v-if="!history.issues.length" class="muted">{{ t("facilities.neverIssued") }}</p>
      <div v-for="i in history.issues" :key="i.id" class="row">
        <span class="grow">
          {{ i.holder }} · {{ formatDay(i.issued_on, locale) }} –
          {{ i.returned_on ? formatDay(i.returned_on, locale) : i.lost_on ? t("facilities.lostOn", [formatDay(i.lost_on, locale)]) : "…" }}
          <template v-if="i.deposit !== null"> · {{ amount(i.deposit) }}</template>
        </span>
        <button type="button" @click="receipt(i.id)">{{ t("facilities.receipt") }}</button>
      </div>
    </section>
    <p v-if="!keys.length" class="muted">{{ t("facilities.noKeys") }}</p>
    <section v-if="keys.length" class="card rows">
      <div v-for="k in keys" :key="k.id" class="row">
        <span class="grow">
          <strong>{{ k.number }}</strong> <span class="tag" :class="k.state">{{ t(`facilities.keyStates.${k.state}`) }}</span>
          <template v-if="k.holder"> · {{ k.holder }} {{ t("facilities.since", [formatDay(k.issued_on, locale)]) }}</template>
          <span v-if="k.leaving" class="warn"> · {{ leaving(k.leaving) }}</span>
          <br />
          <small class="muted">{{ about(k) }}</small>
        </span>
        <template v-if="k.state === 'available'">
          <button type="button" class="primary" @click="newIssue(k)">{{ t("facilities.issue") }}</button>
        </template>
        <template v-if="k.state === 'issued'">
          <button type="button" class="primary" @click="back = { key: k, returned_on: todayIso(), deposit_back: false, note: '', signature: null }">{{ t("facilities.takeBack") }}</button>
          <DeleteButton :label="t('facilities.reportLost')" :question="t('facilities.confirmLost', [k.number])" :busy="busy" @confirm="lost(k)" />
        </template>
        <button type="button" @click="openHistory(k)">{{ t("facilities.history") }}</button>
        <button type="button" @click="editKey(k)">{{ t("common.edit") }}</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.rows .row:last-child {
  border-bottom: 0;
}
.grow {
  flex: 1;
  min-width: 200px;
  overflow-wrap: anywhere;
}
@media (max-width: 719px) {
  .grow {
    flex-basis: 100%; /* the buttons together below the text */
  }
}
.tag {
  border: 1px solid var(--line);
  border-radius: 4px;
  padding: 0 4px;
  font-size: 0.8rem;
}
.tag.lost {
  color: var(--warn);
  border-color: var(--warn);
}
.warn {
  color: var(--warn);
}
</style>
