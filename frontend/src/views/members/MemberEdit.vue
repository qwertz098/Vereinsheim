<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from "vue-router";

import { api, ApiError, download, fetchFile, saveFile } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import SearchSelect from "../../components/SearchSelect.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import TypedConfirm from "../../components/TypedConfirm.vue";
import MemberAccount from "../fees/MemberAccount.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { LOCALES } from "../../i18n";
import { modules } from "../../modules";
import { fromMinor, money, toMinor } from "../../money";
import { EMAIL_PATTERN, PHONE_PATTERN } from "../../publicLink";
import { can, me } from "../../session";
import { groupOptions } from "../../structure";
import { look, publicBase } from "../../theme";
import type { Contact, ContactKind, Family, GroupRole, Member, Structure } from "../../types";

// In the form a date is "" when empty; the server gets null for it (null clears, a left-out field stays).
const DATES = ["birth_date", "joined_on", "notice_on", "left_on", "mandate_signed_on", "whatsapp_on"] as const;
const TEXTS = ["member_no", "first_name", "last_name", "gender", "street", "postcode", "city", "country", "phone",
  "email", "language", "account_holder", "bic", "mandate_ref", "notes"] as const;
// What the treasurer may change (backend members.BANK_FIELDS).
const BANK_FIELDS = new Set(["account_holder", "iban", "account_details", "bic", "mandate_ref", "mandate_signed_on", "mandate_change"]);
// Fields where "" means "none" on the server (null), not an empty text.
const NULLABLE_TEXTS = new Set(["member_no", "mandate_ref"]);
type ContactForm = Omit<Contact, "whatsapp_on"> & { whatsapp_on: string; consentWas: string };
type Form = Record<(typeof DATES)[number] | (typeof TEXTS)[number], string> & {
  family_id: number | null;
  info_opt_out: boolean;
  iban: string;
  removeIban: boolean;
  account_details: string;
  // a member with a mandate whose IBAN or mandate changes: the same mandate changed, or a newly signed one
  mandate_change: "" | "amend" | "new";
  departments: { id: number | null; department_id: number | null; joined_on: string; left_on: string }[];
  earlier: { id: number; joined_on: string; notice_on: string; left_on: string }[];
  pauses: { id: number | null; first_day: string; last_day: string }[];
  groups: { id: number | null; group_id: number; role: GroupRole; since: string; until: string }[];
  contacts: ContactForm[];
};

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const isNew = computed(() => route.params.id === "new");
const loaded = ref<Member | null>(null);
const form = ref<Form | null>(null);
const snapshot = ref("");
const structure = ref<Structure | null>(null);
const families = ref<{ id: number; label: string }[]>([]);
const familyList = ref<Family[]>([]);
const shownIban = ref("");
const addGroup = ref<number | null>(null);
const groups = groupOptions(structure);
// groups the member has left (ended rows), newest first
const groupHistory = computed(() =>
  (loaded.value?.groups ?? []).filter((g) => g.until && g.until < todayIso()).toSorted((a, b) => (b.until ?? "").localeCompare(a.until ?? "")),
);
const { error, busy, done, run } = useAction();
// Fee details (module "fees") are their own small record next to the member.
interface FeeInfo {
  category_id: number | null;
  exempt: boolean;
  payment_method: PaymentMethod;
  payment_method_set: boolean;
  fee_clause: boolean;
  category_now: number | null;
}
type PaymentMethod = "sepa" | "transfer" | "cash";
const fee = ref<FeeInfo | null>(null);
interface Admission {
  department_id: number | null;
  department: string;
  due_on: string;
  amount_cents: number;
  waived_all: boolean;
  waived_cents: number;
  waive_reason: string;
  to_pay_cents: number;
  charged_run_id: number | null;
}
const admissions = ref<Admission[]>([]);
const rejoinOn = ref("");
// joining again and taking it back are confirmed in small boxes in the form (no browser dialogs)
const rejoinAsk = ref(false);
const undoAsk = ref(false);
const editEarlier = ref(false);
interface ConsentAnswer {
  topic: string;
  title: string;
  agreed: boolean | null;
  version: number | null;
  current_version: number;
  at: string | null;
  via: string | null;
  recorded_by: string;
}
const consentAnswers = ref<ConsentAnswer[]>([]);
const paper = ref<Record<string, string>>({});
const paperBy = ref("");
const feeLoaded = ref("");
const feeCategories = ref<{ id: number; name: string }[]>([]);
const groupLabel = (id: number) => groups.value.find((g) => g.id === id)?.label ?? String(id);
const dirty = computed(
  () => (!!form.value && JSON.stringify(form.value) !== snapshot.value) || (!!fee.value && JSON.stringify(fee.value) !== feeLoaded.value),
);

function toForm(m: Member | null): Form {
  const f = {} as Form;
  for (const k of TEXTS) f[k] = m ? String(m[k] ?? "") : "";
  for (const k of DATES) f[k] = m ? (m[k] ?? "") : "";
  if (!m) {
    f.joined_on = todayIso();
    f.country = "DE";
  }
  f.family_id = m?.family?.id ?? null;
  f.info_opt_out = m?.info_opt_out ?? false;
  f.iban = "";
  f.removeIban = false;
  f.account_details = "";
  f.mandate_change = "";
  f.departments = (m?.departments ?? []).map((x) => ({ id: x.id, department_id: x.department_id, joined_on: x.joined_on, left_on: x.left_on ?? "" }));
  f.earlier = (m?.earlier ?? []).map((e) => ({ id: e.id, joined_on: e.joined_on, notice_on: e.notice_on ?? "", left_on: e.left_on }));
  f.pauses = (m?.pauses ?? []).map((x) => ({ id: x.id, first_day: x.first_day, last_day: x.last_day ?? "" }));
  // the groups now and planned ones; ended ones are the history (shown, sent back unchanged by leaving them out)
  f.groups = (m?.groups ?? [])
    .filter((g) => !g.until || g.until >= todayIso())
    .map((g) => ({ id: g.id, group_id: g.group_id, role: g.role, since: g.since, until: g.until ?? "" }));
  f.contacts = (m?.contacts ?? []).map((c) => ({ ...c, whatsapp_on: c.whatsapp_on ?? "", consentWas: c.whatsapp_on ?? "" }));
  return f;
}

function adopt(m: Member | null): void {
  loaded.value = m;
  form.value = toForm(m);
  snapshot.value = JSON.stringify(form.value);
  shownIban.value = "";
  rejoinAsk.value = false;
  undoAsk.value = false;
  editEarlier.value = false;
  deleteAsk.value = false;
}

async function load(): Promise<void> {
  const [s, f] = await Promise.all([api.get<Structure>("/departments"), api.get<{ items: Family[] }>("/families")]);
  structure.value = s;
  families.value = f.items.map((x) => ({ id: x.id, label: x.name }));
  familyList.value = f.items;
  adopt(isNew.value ? null : await api.get<Member>(`/members/${route.params.id}`));
  if (modules.fees && can("fees")) {
    feeCategories.value = (await api.get<{ items: { id: number; name: string }[] }>("/fees/categories")).items;
    fee.value = isNew.value ? { category_id: null, exempt: false, payment_method: look.sepa ? "sepa" : "transfer", payment_method_set: false, category_now: null, fee_clause: false } : await api.get<FeeInfo>(`/members/${route.params.id}/fee`);
    feeLoaded.value = JSON.stringify(fee.value);
  }
  await loadAround();
}

/** What belongs to a saved member besides the form: consents, documents, admission fees. Never touches the form. */
async function loadAround(): Promise<void> {
  if (isNew.value) return;
  if (can("members")) consentAnswers.value = (await api.get<{ items: ConsentAnswer[] }>(`/members/${route.params.id}/consents`)).items;
  if (can("members.read")) await loadDocs();
  if (can("members")) {
    proofSent.value = false;
    proofTo.value = await api.get<ProofTo>(`/members/${route.params.id}/proof/mail`);
  }
  await loadArchiveSettings();
  if (modules.fees && can("fees")) await loadAdmissions();
}

async function loadAdmissions(): Promise<void> {
  admissions.value = (await api.get<{ items: Admission[] }>("/fees/admissions", { member_id: String(route.params.id) })).items;
}

// The waiver of one admission fee, edited in a small form under its line (no browser prompts: they read badly on
// phones and cannot show the amount and the reason together).
interface Waiver {
  key: string;
  all: boolean;
  amount: string;
  reason: string;
  amountWrong: boolean;
}
const waiver = ref<Waiver | null>(null);
const admissionKey = (a: Admission) => `${a.department_id ?? 0}:${a.due_on}`;

function startWaiver(a: Admission): void {
  waiver.value = {
    key: admissionKey(a),
    all: a.waived_all || !a.waived_cents,
    amount: fromMinor(a.waived_cents || a.amount_cents),
    reason: a.waive_reason,
    amountWrong: false,
  };
}

async function saveWaiver(a: Admission, takeBack = false): Promise<void> {
  const w = waiver.value;
  let cents = 0;
  if (!takeBack && w && !w.all) {
    const value = toMinor(w.amount);
    w.amountWrong = value === null || value <= 0;
    if (w.amountWrong) return;
    cents = value ?? 0;
  }
  const waiverBody = {
    member_id: Number(route.params.id), department_id: a.department_id, due_on: a.due_on,
    waived_all: !takeBack && !!w?.all, waived_cents: cents, reason: takeBack ? "" : (w?.reason.trim() ?? ""),
  };
  await run(async () => {
    await api.put("/fees/admissions/waiver", waiverBody);
    waiver.value = null;
    await loadAdmissions();
  });
}

// The day after the leaving day: the first day a new membership can start.
const dayAfter = (iso: string | null | undefined) => {
  if (!iso) return undefined;
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
};

// In a family the payer decides about paying in cash (the family's fees go with the payer).
const family = computed(() => familyList.value.find((x) => x.id === loaded.value?.family?.id) ?? null);
const familyPayer = computed(() => family.value?.members.find((x) => x.id === family.value?.payer_member_id) ?? null);
const cashByPayer = computed(() => !!family.value && family.value.payer_member_id !== loaded.value?.id);

// open admission fees of the current membership: they go when joining again is taken back
const undoAdmissions = computed(() =>
  admissions.value.filter((a) => !a.charged_run_id && !!loaded.value && a.due_on >= loaded.value.joined_on),
);

async function rejoin(): Promise<void> {
  if (!rejoinOn.value) return;
  const m = await run(() => api.post<Member>(`/members/${route.params.id}/rejoin`, { joined_on: rejoinOn.value }));
  if (m) {
    adopt(m);
    rejoinOn.value = "";
    if (modules.fees) await run(loadAdmissions);
  }
}

async function undoRejoin(): Promise<void> {
  if (!loaded.value?.earlier.length) return;
  const m = await run(() => api.post<Member>(`/members/${route.params.id}/rejoin/undo`));
  if (m) {
    adopt(m);
    if (modules.fees) await run(loadAdmissions);
  }
}

onMounted(async () => {
  await run(load);
  done.value = false; // "saved" only after saving, not after opening
});

/** What to send: on create every filled field, on update only what changed (null clears). */
function body(): Record<string, unknown> {
  const f = form.value as Form;
  const before = isNew.value ? null : toForm(loaded.value);
  const out: Record<string, unknown> = {};
  const changed = (k: keyof Form) => !before || JSON.stringify(f[k]) !== JSON.stringify(before[k]);
  for (const k of TEXTS) {
    if (!changed(k) || (!before && !f[k])) continue;
    out[k] = f[k] === "" && NULLABLE_TEXTS.has(k) ? null : f[k];
  }
  for (const k of DATES) {
    if (!changed(k) || (!before && !f[k])) continue;
    out[k] = f[k] || null;
  }
  if (changed("family_id") && (before || f.family_id !== null)) out.family_id = f.family_id;
  if (changed("info_opt_out") && (before || f.info_opt_out)) out.info_opt_out = f.info_opt_out;
  if (mandateChoice.value && f.mandate_change) out.mandate_change = f.mandate_change;
  if (out.mandate_change === "new") out.mandate_signed_on = f.mandate_signed_on || null; // also when signed the same day
  if (f.iban) out.iban = f.iban;
  else if (f.account_details) out.account_details = f.account_details;
  else if (f.removeIban) {
    if (loaded.value?.has_iban) out.iban = null;
    if (loaded.value?.has_account_details) out.account_details = null;
  }
  if (changed("departments"))
    out.departments = f.departments.map((x) => ({ id: x.id ?? undefined, department_id: x.department_id, joined_on: x.joined_on, left_on: x.left_on || null }));
  if (before && changed("earlier")) // earlier memberships exist only on a saved member (made by rejoining)
    out.earlier = f.earlier.map((e) => ({ id: e.id, joined_on: e.joined_on, notice_on: e.notice_on || null, left_on: e.left_on }));
  if (changed("pauses"))
    out.pauses = f.pauses.map((x) => ({ id: x.id ?? undefined, first_day: x.first_day, last_day: x.last_day || null }));
  if (changed("groups"))
    out.groups = f.groups.map((g) => ({
      ...(g.id ? { id: g.id } : {}),
      group_id: g.group_id,
      role: g.role,
      ...(g.since ? { since: g.since } : {}),
      until: g.until || null,
    }));
  if (changed("contacts"))
    out.contacts = f.contacts.map(({ consentWas: _was, whatsapp_on, ...c }) => ({ ...c, whatsapp_on: whatsapp_on || null }));
  return out;
}

// A member with a mandate whose IBAN or reference changes, or that was signed later: the same mandate with other
// details (the next debit tells the bank, backend amendments.py) or a newly signed mandate; asked, never guessed. An
// earlier signature day alone is a correction: no new mandate, nothing to tell.
const mandateChoice = computed(() => {
  const m = loaded.value;
  const f = form.value;
  if (isNew.value || !m || !f || !look.sepa || !m.mandate_ref || !(m.has_iban || m.mandate_signed_on) || f.removeIban) return false;
  return !!f.iban || f.mandate_ref !== (m.mandate_ref ?? "") || f.mandate_signed_on > (m.mandate_signed_on ?? "");
});
const mandateChoiceMissing = ref(false);
// a new mandate with the signature day of the old one: rarely right, easily forgotten, so saving asks once
const mandateSameDay = computed(() => mandateChoice.value && form.value?.mandate_change === "new"
  && !!form.value.mandate_signed_on && form.value.mandate_signed_on === loaded.value?.mandate_signed_on);
const sameDayAsked = ref(false);
const sameDayConfirmed = ref(false);
watch(mandateSameDay, () => (sameDayAsked.value = sameDayConfirmed.value = false));

// Qualifications (module "qualifications"): before somebody becomes coach or helper of a group with minors without
// the proof it needs, the page asks (setting "warn"); with "block" the server refuses and says why.
const leadWarning = ref<string[]>([]);
const leadNeeds = ref("certificate"); // which proof the warning names
async function leadCheck(changes: Record<string, unknown>): Promise<boolean> {
  if (!modules.qualifications || !Array.isArray(changes.groups) || leadWarning.value.length) return true;
  const today = todayIso();
  const rows = (changes.groups as { group_id: number; role: string; until?: string | null }[])
    .filter((g) => !g.until || g.until >= today)
    .map((g) => ({ group_id: g.group_id, role: g.role }));
  const check = await run(() =>
    api.post<{ mode: string; needed: string; groups: string[] }>("/qualifications/lead-check", { member_id: isNew.value ? null : Number(route.params.id), groups: rows }),
  );
  if (check?.mode === "warn" && check.groups.length) {
    leadWarning.value = check.groups;
    leadNeeds.value = check.needed;
    return false;
  }
  return true;
}

watch(() => JSON.stringify(form.value?.groups ?? []), () => (leadWarning.value = []));

async function save(): Promise<void> {
  mandateChoiceMissing.value = mandateChoice.value && !form.value?.mandate_change;
  if (mandateChoiceMissing.value) {
    document.getElementById("mandate-change")?.scrollIntoView({ block: "center" });
    return;
  }
  if (mandateSameDay.value && !sameDayConfirmed.value) {
    sameDayAsked.value = true;
    document.getElementById("mandate-change")?.scrollIntoView({ block: "center" });
    return;
  }
  // the treasurer changes bank data and fees only (Kristian: "Bankdaten ändern, Rest lesen")
  const bankOnly = !can("members");
  const changes = bankOnly ? Object.fromEntries(Object.entries(body()).filter(([k]) => BANK_FIELDS.has(k))) : body();
  if (!bankOnly && !(await leadCheck(changes))) return;
  leadWarning.value = [];
  const saved =
    bankOnly && !Object.keys(changes).length
      ? loaded.value
      : await run(() =>
          isNew.value ? api.post<Member>("/members", changes) : api.patch<Member>(`/members/${route.params.id}`, changes),
        );
  if (!saved) return;
  if (fee.value && JSON.stringify(fee.value) !== feeLoaded.value) {
    const feeBody = { category_id: fee.value.category_id, exempt: fee.value.exempt, payment_method: fee.value.payment_method, fee_clause: fee.value.fee_clause };
    const updated = await run(() => api.patch<FeeInfo>(`/members/${saved.id}/fee`, feeBody));
    if (updated) {
      fee.value = updated;
      feeLoaded.value = JSON.stringify(updated);
    }
  }
  adopt(saved);
  if (isNew.value) await router.replace({ name: "member", params: { id: saved.id } });
}

// Archive and delete (backend archive.py): former members are archived; deleting for good is the board's, with the
// name typed again, unless the setting "always archive" makes the delete button archive.
const alwaysArchive = ref(false);
const deleteAsk = ref(false);
const readOnly = computed(() => !!loaded.value?.archived_on);
const archivable = computed(() => loaded.value?.status === "left" || loaded.value?.status === "withdrawn");
async function loadArchiveSettings(): Promise<void> {
  alwaysArchive.value = (await api.get<{ always_archive: boolean }>("/members/archive/settings")).always_archive;
}

async function archiveMember(): Promise<void> {
  const m = loaded.value;
  if (!m) return;
  const answered = await run(() => api.post(`/members/${m.id}/archive`));
  if (answered) adopt(await api.get<Member>(`/members/${m.id}`));
}

async function unarchive(): Promise<void> {
  const m = loaded.value;
  if (!m) return;
  const answered = await run(() => api.post(`/members/${m.id}/unarchive`));
  if (answered) adopt(await api.get<Member>(`/members/${m.id}`));
}

async function remove(typed: string): Promise<void> {
  const m = loaded.value;
  if (!m) return;
  const res = await run(() => api.del<{ archived: boolean }>(`/members/${m.id}`, { confirm: typed }));
  if (!res) return;
  snapshot.value = JSON.stringify(form.value); // nothing left to lose
  await router.replace({ name: "members" });
}

async function showIban(): Promise<void> {
  const bank = await run(() => api.get<{ iban: string; account_details: string }>(`/members/${route.params.id}/bank`));
  if (bank) shownIban.value = bank.iban || bank.account_details;
  done.value = false;
}

function addContact(kind: ContactKind): void {
  form.value?.contacts.push({ kind, name: "", relation: "", phone: "", email: "", whatsapp_on: "", consentWas: "", info_opt_out: false, receives_messages: true, notes: "" });
}

function pickGroup(id: number | null): void {
  if (id && form.value && !form.value.groups.some((g) => g.group_id === id))
    form.value.groups.push({ id: null, group_id: id, role: "participant", since: "", until: "" });
  addGroup.value = null;
}

/** Ticking keeps a consent date that was already there; a new consent is dated today. */
function setConsent(target: { whatsapp_on: string; consentWas?: string }, on: boolean, was = ""): void {
  target.whatsapp_on = on ? target.consentWas || was || todayIso() : "";
}

async function recordPaper(): Promise<void> {
  const r = await run(async () => {
    const texts = (await api.get<{ items: { id: number; topic: string; retired: boolean }[] }>("/consents/texts")).items;
    const answers = Object.fromEntries(
      texts.filter((x) => !x.retired && paper.value[x.topic]).map((x) => [x.id, paper.value[x.topic] === "yes"]),
    );
    return api.post<{ items: ConsentAnswer[] }>(`/members/${route.params.id}/consents`, { answers, via: "paper", recorded_by: paperBy.value });
  });
  if (r) {
    consentAnswers.value = r.items;
    paper.value = {};
  }
}

interface MemberDoc {
  id: number;
  kind: "application" | "cancellation" | "withdrawal"; // named in the reader's language here
  created_at: string;
  transliterated: boolean;
  withdrawn_at: string | null;
  withdrawn_by: string;
}
interface LinkState {
  open: boolean;
  created_at: string | null;
  expires_at: string | null;
}
const docs = ref<MemberDoc[]>([]);
const cancelForm = ref<{ notice_on: string; left_on: string; via: "letter" | "email" | "oral"; reason: string; confirm: boolean; send_mail: boolean } | null>(null);
const cancelMail = ref<{ name: string; email: string; on: boolean } | null>(null); // who gets the confirmation ("" nobody)
const cancelEarly = ref(""); // the earliest last day, when the one entered is earlier: confirm to keep it
const cancelLink = ref("");
const cancelUntil = ref("");
const linkState = ref<LinkState | null>(null);
const takeBackAsk = ref(false);

// the confirmation of the membership, on request: as PDF to sign, or by e-mail (backend app/membership_letter.py)
interface ProofTo {
  name: string; // who gets it by e-mail; "" nobody
  email: string;
}
const proofTo = ref<ProofTo | null>(null);
const proofSent = ref(false);
// signed on screen: for the PDF and the e-mail alike, until the page is left (nothing of it is kept)
const proofSign = ref<{ signature: Signature | null; signed_by: string } | null>(null);
const proofTyped = computed(() => (proofSign.value?.signature && "typed" in proofSign.value.signature ? proofSign.value.signature.typed : "")); // the name under it too
const proofReady = computed(() => !proofSign.value || !!(proofSign.value.signature && (proofTyped.value || proofSign.value.signed_by.trim())));
const proofBody = () => (proofSign.value ? { signature: proofSign.value.signature, signed_by: proofTyped.value || proofSign.value.signed_by.trim() } : {});
const proofPdf = () =>
  run(async () => {
    const path = `/members/${route.params.id}/proof`;
    if (proofSign.value) saveFile(await fetchFile(path, undefined, proofBody()));
    else await download(path);
  }).then(() => (done.value = false));
const proofMail = () =>
  run(async () => {
    proofTo.value = await api.post<ProofTo>(`/members/${route.params.id}/proof/mail`, proofBody());
    proofSent.value = true;
  }).then(() => (done.value = false)); // "saved" is for saving

async function loadDocs(): Promise<void> {
  docs.value = (await api.get<{ items: MemberDoc[] }>(`/members/${route.params.id}/documents`)).items;
  linkState.value = modules.portal ? await api.get<LinkState>(`/members/${route.params.id}/cancel-link`) : null;
}

function startCancel(): void {
  cancelForm.value = { notice_on: todayIso(), left_on: "", via: "letter", reason: "", confirm: false, send_mail: true };
  cancelMail.value = null;
  void run(async () => { cancelMail.value = await api.get(`/members/${route.params.id}/cancel-mail`); }).then(() => (done.value = false)); // "saved" is for saving
  cancelEarly.value = "";
  cancelLink.value = "";
}

async function cancelEntered(): Promise<void> {
  const f = cancelForm.value;
  if (!f) return;
  const ok = await run(async () => {
    await api.post(`/members/${route.params.id}/cancel`, { ...f, left_on: f.left_on || null });
    return true;
  });
  if (ok) {
    cancelForm.value = null;
    await run(load);
  } else if (error.value instanceof ApiError && error.value.code === "cancel_early") {
    cancelEarly.value = error.value.args[1] ?? "";
  }
}

async function takeBackCancellation(): Promise<void> {
  const ok = await run(async () => {
    await api.post(`/members/${route.params.id}/cancel/withdraw`);
    return true;
  });
  if (ok) {
    takeBackAsk.value = false;
    await run(load);
  }
}

async function makeCancelLink(): Promise<void> {
  const r = await run(() => api.post<{ path: string; expires_at: string }>(`/members/${route.params.id}/cancel-link`));
  done.value = false; // a link is no saved change
  if (r) {
    cancelLink.value = `${publicBase()}${r.path}`;
    cancelUntil.value = r.expires_at?.slice(0, 10) ?? "";
    await run(loadDocs);
    done.value = false;
  }
}

async function revokeCancelLink(): Promise<void> {
  const r = await run(() => api.post<LinkState>(`/members/${route.params.id}/cancel-link/revoke`));
  done.value = false;
  if (r) {
    linkState.value = r;
    cancelLink.value = "";
  }
}

async function suggestLeaving(): Promise<void> {
  const f = form.value;
  if (!f?.notice_on) return;
  const r = await run(() => api.get<{ left_on: string }>("/members/leaving-date", { notice_on: f.notice_on }));
  if (r) f.left_on = r.left_on;
  done.value = false;
}

function warnOnLeave(event: BeforeUnloadEvent): void {
  if (dirty.value) event.preventDefault();
}
window.addEventListener("beforeunload", warnOnLeave);
onBeforeUnmount(() => window.removeEventListener("beforeunload", warnOnLeave));
onBeforeRouteLeave(() => !dirty.value || confirm(t("common.discardChanges")));
onBeforeRouteUpdate(() => !dirty.value || confirm(t("common.discardChanges")));
// another member opened from here (the family payer): the same view, so load the new one
watch(
  () => route.params.id,
  (id, before) => {
    if (!id || id === before || route.name !== "member") return;
    proofSign.value = null; // it was meant for the one before
    // just created here: the form already holds the saved member (and maybe what was typed since), so keep it
    if (before === "new" && loaded.value && String(loaded.value.id) === id) void run(loadAround);
    else void run(load);
  },
);
</script>

<template>
  <div class="head">
    <h1>
      <template v-if="isNew">{{ t("members.new") }}</template>
      <template v-else-if="loaded">{{ loaded.first_name }} {{ loaded.last_name }}</template>
      <span v-if="loaded?.paused" class="pill">{{ t("members.badge.paused") }}</span>
    </h1>
    <RouterLink :to="{ name: 'members' }">{{ t("members.back") }}</RouterLink>
  </div>
  <ErrorNote v-if="!form" :error="error" />
  <form v-if="form" class="stack" @submit.prevent="save">
    <section v-if="loaded?.archived_on" class="card archived-note" role="status">
      <p>{{ t("archive.archivedNote", [formatDay(loaded.archived_on, locale)]) }}</p>
      <p v-if="loaded.retention_due" class="warn">{{ t("archive.dueNote") }}</p>
      <div class="actions">
        <button v-if="can('members')" type="button" :disabled="busy" @click="unarchive">{{ t("archive.unarchive") }}</button>
        <RouterLink v-if="can('members')" :to="{ name: 'member-archive' }">{{ t("archive.open") }}</RouterLink>
      </div>
      <div v-if="can('members') && loaded.status === 'left'" class="actions rejoin">
        <label class="field">
          <span>{{ t("members.rejoinOn") }}</span>
          <input v-model="rejoinOn" type="date" :min="dayAfter(loaded.left_on)" />
        </label>
        <button type="button" :disabled="busy || !rejoinOn" @click="rejoin">{{ t("members.rejoin") }}</button>
      </div>
      <p v-if="can('members') && loaded.status === 'left'" class="muted small">{{ t("archive.rejoinHint") }}</p>
    </section>
    <!-- an archived record is read only: everything below is shown, nothing can be changed -->
    <fieldset class="plain stack" :disabled="readOnly">
    <!-- without the right "members" (the treasurer) only bank and fee data are saved: the rest is read -->
    <fieldset class="plain stack" :disabled="!can('members')">
    <section class="card stack">
      <h2>{{ t("members.person") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.firstName") }}</span><input v-model="form.first_name" required maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.lastName") }}</span><input v-model="form.last_name" required maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.birthDate") }}</span><input v-model="form.birth_date" type="date" min="1900-01-01" max="2100-12-31" /></label>
        <label class="field">
          <span>{{ t("members.gender") }}</span>
          <select v-model="form.gender">
            <option value="">–</option>
            <option value="f">{{ t("members.genders.f") }}</option>
            <option value="m">{{ t("members.genders.m") }}</option>
            <option value="d">{{ t("members.genders.d") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("members.no") }}</span>
          <input v-model="form.member_no" maxlength="20" pattern="[A-Za-z0-9.\/\-]+" :placeholder="t('members.noAuto')" />
        </label>
      </div>
    </section>

    <section class="card stack">
      <h2>{{ t("members.addressContact") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.street") }}</span><input v-model="form.street" maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.postcode") }}</span><input v-model="form.postcode" maxlength="12" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.city") }}</span><input v-model="form.city" maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.country") }}</span><input v-model="form.country" maxlength="2" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.phone") }}</span><input v-model="form.phone" type="tel" maxlength="40" :pattern="PHONE_PATTERN" :title="t('join.phoneHint')" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.email") }}</span><input v-model="form.email" type="email" :pattern="EMAIL_PATTERN" autocomplete="off" /></label>
        <label class="field">
          <span>{{ t("common.language") }}</span>
          <select v-model="form.language">
            <option value="">–</option>
            <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <label class="check">
        <input type="checkbox" :checked="!!form.whatsapp_on" @change="setConsent(form, ($event.target as HTMLInputElement).checked, loaded?.whatsapp_on ?? '')" />
        {{ t("members.whatsappConsent") }}<span v-if="form.whatsapp_on" class="muted"> ({{ formatDay(form.whatsapp_on, locale) }})</span>
      </label>
      <label class="check"><input v-model="form.info_opt_out" type="checkbox" /> {{ t("members.infoOptOut") }}</label>
    </section>

    <section class="card stack">
      <h2>{{ t("members.membership") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.joinedOn") }}</span><input v-model="form.joined_on" type="date" required /></label>
        <label class="field"><span>{{ t("members.noticeOn") }}</span><input v-model="form.notice_on" type="date" :readonly="!!loaded?.cancellation_id" /></label>
        <label class="field"><span>{{ t("members.leftOn") }}</span><input v-model="form.left_on" type="date" :readonly="!!loaded?.cancellation_id" /></label>
        <label class="field">
          <span>{{ t("families.family") }}</span>
          <SearchSelect v-model="form.family_id" :options="families" :label="t('families.family')" placeholder="–" :clear-text="t('families.noFamily')" />
        </label>
      </div>
      <p v-if="loaded?.withdrawn_on" class="note warn">{{ t("members.withdrawnNote", [formatDay(loaded.joined_on, locale), formatDay(loaded.withdrawn_on, locale)]) }}</p>
      <p v-if="loaded?.cancellation_id" class="muted small">{{ t("members.cancellationOnFile") }}</p>
      <div v-if="!loaded?.cancellation_id && form.notice_on && !form.left_on" class="actions">
        <button type="button" @click="suggestLeaving">{{ t("members.suggestLeaving") }}</button>
      </div>
      <p v-if="form.left_on && !loaded?.cancellation_id" class="muted">{{ t("members.leavingHint") }}</p>
      <div v-if="loaded?.status === 'left' && !readOnly" class="actions rejoin">
        <label class="field">
          <span>{{ t("members.rejoinOn") }}</span>
          <input v-model="rejoinOn" type="date" :min="dayAfter(loaded.left_on)" @input="rejoinAsk = false" />
        </label>
        <button v-if="!rejoinAsk" type="button" :disabled="busy || !rejoinOn || dirty" @click="rejoinAsk = true">{{ t("members.rejoin") }}</button>
        <span v-if="dirty" class="muted">{{ t("members.rejoinSaveFirst") }}</span>
      </div>
      <div v-if="rejoinAsk && rejoinOn" class="inline-box">
        <p>{{ t("members.rejoinHint", [formatDay(rejoinOn, locale)]) }}</p>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy || dirty" @click="rejoin">{{ t("members.rejoinConfirm") }}</button>
          <button type="button" @click="rejoinAsk = false">{{ t("common.cancel") }}</button>
        </div>
      </div>
      <div v-if="loaded?.earlier.length" class="earlier">
        <span class="muted">
          {{ t("members.earlier") }}:
          {{ loaded.earlier.map((e) => `${formatDay(e.joined_on, locale)} – ${formatDay(e.left_on, locale)}`).join(", ") }}
        </span>
        <button v-if="!editEarlier" type="button" class="link" :disabled="busy" @click="editEarlier = true">{{ t("members.earlierCorrect") }}</button>
        <button v-if="!undoAsk" type="button" class="link" :disabled="busy || dirty" @click="undoAsk = true">{{ t("members.rejoinUndo") }}</button>
      </div>
      <div v-if="editEarlier" class="inline-box stack">
        <p class="muted small">{{ t("members.earlierHint") }}</p>
        <div v-for="e in form.earlier" :key="e.id" class="fields row-line">
          <label class="field"><span>{{ t("members.joinedOn") }}</span><input v-model="e.joined_on" type="date" required /></label>
          <label class="field"><span>{{ t("members.noticeOn") }}</span><input v-model="e.notice_on" type="date" /></label>
          <label class="field"><span>{{ t("members.leftOn") }}</span><input v-model="e.left_on" type="date" required /></label>
        </div>
      </div>
      <div v-if="undoAsk && loaded?.earlier.length" class="inline-box">
        <p>
          {{ t("members.rejoinUndoHint", [formatDay(loaded.joined_on, locale), formatDay(loaded.earlier.at(-1)?.joined_on ?? null, locale), formatDay(loaded.earlier.at(-1)?.left_on ?? null, locale)]) }}
        </p>
        <template v-if="undoAdmissions.length">
          <p>{{ t("members.rejoinUndoFees") }}</p>
          <ul>
            <li v-for="a in undoAdmissions" :key="admissionKey(a)">{{ a.department || t("fees.runs.club") }} · {{ formatDay(a.due_on, locale) }} · {{ money(a.to_pay_cents, locale) }}</li>
          </ul>
        </template>
        <div class="actions">
          <button type="button" class="danger" :disabled="busy || dirty" @click="undoRejoin">{{ t("members.rejoinUndoConfirm") }}</button>
          <button type="button" @click="undoAsk = false">{{ t("common.cancel") }}</button>
        </div>
      </div>
      <div v-if="!isNew && !loaded?.left_on && !loaded?.withdrawn_on && !cancelForm" class="actions">
        <button type="button" @click="startCancel">{{ t("members.cancelEnter") }}</button>
        <button v-if="modules.portal" type="button" :disabled="busy" @click="makeCancelLink">{{ t(linkState?.open ? "members.cancelLinkNew" : "members.cancelLink") }}</button>
      </div>
      <CopyLink
        v-if="cancelLink"
        :link="cancelLink"
        :intro="t('members.cancelLinkMade')"
        :invite="{ code: 'own_invite_cancel', first_name: loaded?.first_name ?? '', lang: loaded?.language ?? '', valid_until: cancelUntil }"
      />
      <div v-if="linkState?.open && !loaded?.left_on && !loaded?.withdrawn_on" class="muted small">
        {{ t("members.cancelLinkOpen", [formatDay(linkState.created_at?.slice(0, 10), locale), formatDay(linkState.expires_at?.slice(0, 10), locale)]) }}
        <DeleteButton :label="t('members.cancelLinkRevoke')" :question="t('members.cancelLinkRevokeAsk')" tone="link" :busy="busy" @confirm="revokeCancelLink" />
      </div>
      <div v-if="loaded?.cancellation_id && !takeBackAsk" class="actions">
        <button type="button" :disabled="busy || dirty" @click="takeBackAsk = true">{{ t("members.takeBack") }}</button>
      </div>
      <div v-if="takeBackAsk" class="inline-box">
        <p>{{ t("members.takeBackHint") }}</p>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy || dirty" @click="takeBackCancellation">{{ t("members.takeBackConfirm") }}</button>
          <button type="button" @click="takeBackAsk = false">{{ t("common.cancel") }}</button>
        </div>
      </div>
      <div v-if="cancelForm" class="stack inline-form">
        <div class="fields">
          <label class="field"><span>{{ t("members.noticeOn") }}</span><input v-model="cancelForm.notice_on" type="date" required /></label>
          <label class="field"><span>{{ t("members.leftOn") }}</span><input v-model="cancelForm.left_on" type="date" :placeholder="t('members.cancelEarliest')" /></label>
          <label class="field">
            <span>{{ t("members.cancelVia") }}</span>
            <select v-model="cancelForm.via">
              <option value="letter">{{ t("members.via.letter") }}</option>
              <option value="email">{{ t("members.via.email") }}</option>
              <option value="oral">{{ t("members.via.oral") }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("cancel.reason") }}</span><input v-model="cancelForm.reason" maxlength="1000" /></label>
        </div>
        <p class="muted small">{{ t("members.cancelHint") }}</p>
        <p v-if="loaded && cancelForm.notice_on && cancelForm.notice_on < loaded.joined_on" class="note warn">{{ t("members.cancelWithdrawal", [formatDay(loaded.joined_on, locale)]) }}</p>
        <label v-if="cancelEarly" class="check"><input v-model="cancelForm.confirm" type="checkbox" /> {{ t("members.cancelEarlyConfirm", [formatDay(cancelEarly, locale)]) }}</label>
        <label v-if="cancelMail?.email" class="check"><input v-model="cancelForm.send_mail" type="checkbox" /> <span class="cancel-mail">{{ t("members.cancelMail", [cancelMail.name, cancelMail.email]) }}</span></label>
        <p v-else-if="cancelMail?.on" class="muted small">{{ t("members.cancelMailNobody") }}</p>
        <div class="actions">
          <button class="primary" type="button" :disabled="busy || dirty" @click="cancelEntered">{{ t("members.cancelSave") }}</button>
          <button type="button" @click="cancelForm = null">{{ t("common.cancel") }}</button>
          <span v-if="dirty" class="muted">{{ t("members.saveFirst") }}</span>
        </div>
      </div>
      <template v-if="docs.length">
        <h3>{{ t("members.documents") }}</h3>
        <ul class="docs">
          <li v-for="d in docs" :key="d.id">
            <a :href="`/api/v1/members/${route.params.id}/documents/${d.id}`" :class="{ struck: d.withdrawn_at }">{{ t(`members.docKind.${d.kind}`) }}</a>
            <span class="muted"> · {{ formatDay(d.created_at.slice(0, 10), locale) }}</span>
            <span v-if="d.withdrawn_at" class="muted"> · {{ t("members.docWithdrawn", [formatDay(d.withdrawn_at.slice(0, 10), locale), d.withdrawn_by]) }}</span>
            <span v-if="d.transliterated" class="warn-text"> · {{ t("members.docTransliterated") }}</span>
          </li>
        </ul>
      </template>

      <template v-if="!isNew && can('members') && !readOnly && loaded && !['upcoming', 'withdrawn'].includes(loaded.status)">
        <h3>{{ t("members.proof") }}</h3>
        <p class="muted small">{{ t("members.proofHint") }}</p>
        <div v-if="proofSign" class="stack inline-form proof-sign" @keydown.enter="($event.target as HTMLElement).tagName === 'INPUT' && $event.preventDefault()">
          <SignaturePad v-model="proofSign.signature" :label="t('members.proofSignature')" :name="proofSign.signed_by" />
          <label v-if="!proofTyped" class="field"><span>{{ t("members.proofSigner") }}</span><input v-model="proofSign.signed_by" maxlength="100" /></label>
          <p class="muted small">{{ t("members.proofSignNote") }}</p>
        </div>
        <div class="actions">
          <button v-if="!proofSign" type="button" @click="proofSign = { signature: null, signed_by: look.local ? '' : (me?.name ?? '') }">{{ t("members.proofSign") }}</button>
          <button v-else type="button" @click="proofSign = null">{{ t("members.proofUnsign") }}</button>
          <button type="button" :disabled="busy || dirty || !proofReady" @click="proofPdf">{{ t("members.proofDownload") }}</button>
          <button v-if="proofTo?.email" type="button" class="proof-mail" :disabled="busy || dirty || proofSent || !proofReady" @click="proofMail">{{ t("members.proofMail", [proofTo.name]) }}</button>
          <span v-if="dirty" class="muted">{{ t("members.saveFirst") }}</span>
        </div>
        <p v-if="proofSent && proofTo" class="cancel-mail" role="status">{{ t("members.proofSent", [proofTo.name, proofTo.email]) }}</p>
      </template>

      <template v-if="form.pauses.length || !readOnly">
        <h3>{{ t("members.pauses") }}</h3>
        <p class="muted small">{{ t("members.pausesHint") }}</p>
        <div v-for="(x, i) in form.pauses" :key="x.id ?? `new-${i}`" class="fields row-line">
          <label class="field"><span>{{ t("members.pauseFrom") }}</span><input v-model="x.first_day" type="date" required /></label>
          <label class="field"><span>{{ t("members.pauseUntil") }}</span><input v-model="x.last_day" type="date" :min="x.first_day" /></label>
          <button type="button" class="danger" @click="form.pauses.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
        <div v-if="!readOnly">
          <button type="button" @click="form.pauses.push({ id: null, first_day: '', last_day: '' })">{{ t("members.pauseAdd") }}</button>
        </div>
      </template>

      <template v-if="structure?.items.length">
        <h3>{{ t("structure.departments") }}</h3>
        <div v-for="(dep, i) in form.departments" :key="i" class="fields row-line">
          <label class="field">
            <span>{{ t("structure.department") }}</span>
            <select v-model="dep.department_id" required>
              <option v-for="x in structure.items" :key="x.id" :value="x.id">{{ x.name }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("members.from") }}</span><input v-model="dep.joined_on" type="date" required /></label>
          <label class="field"><span>{{ t("members.until") }}</span><input v-model="dep.left_on" type="date" /></label>
          <button type="button" class="danger" @click="form.departments.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
        <div v-if="!readOnly">
          <button type="button" @click="form.departments.push({ id: null, department_id: structure.items[0]?.id ?? null, joined_on: form.joined_on || todayIso(), left_on: '' })">
            {{ t("members.addDepartment") }}
          </button>
        </div>
      </template>

      <template v-if="groups.length">
        <h3>{{ t("structure.groups") }}</h3>
        <div v-for="(g, i) in form.groups" :key="g.id ?? `new-${g.group_id}`" class="group-line">
          <span>{{ groupLabel(g.group_id) }}</span>
          <select v-model="g.role" :aria-label="t('members.role')">
            <option value="participant">{{ t("members.roles.participant") }}</option>
            <option value="coach">{{ t("members.roles.coach") }}</option>
            <option value="helper">{{ t("members.roles.helper") }}</option>
          </select>
          <label class="since">
            <span class="muted">{{ t("members.groupSince") }}</span>
            <input v-model="g.since" type="date" :placeholder="t('members.groupSinceDefault')" :title="t('members.groupSinceDefault')" />
          </label>
          <span v-if="g.until" class="muted">{{ t("members.groupUntil", [formatDay(g.until, locale)]) }}</span>
          <button type="button" class="danger" :title="t('members.groupLeaveHint')" @click="form.groups.splice(i, 1)">{{ t("members.groupLeave") }}</button>
        </div>
        <details v-if="groupHistory.length" class="group-history">
          <summary>{{ t("members.groupHistory", [groupHistory.length]) }}</summary>
          <ul>
            <li v-for="g in groupHistory" :key="g.id">
              {{ groupLabel(g.group_id) }} · {{ t(`members.roles.${g.role}`) }} ·
              {{ formatDay(g.since, locale) }} – {{ formatDay(g.until, locale) }}
            </li>
          </ul>
        </details>
        <SearchSelect
          v-if="!readOnly"
          :model-value="addGroup"
          :options="groups.filter((x) => !form?.groups.some((y) => y.group_id === x.id))"
          :label="t('members.addGroup')"
          :placeholder="t('members.addGroup')"
          @update:model-value="pickGroup"
        />
      </template>
    </section>

    <section class="card stack">
      <h2>{{ t("members.contacts") }}</h2>
      <p class="muted">{{ t("members.contactsIntro") }}</p>
      <div v-for="(c, i) in form.contacts" :key="c.id ?? `new-${i}`" class="contact">
        <div class="fields">
          <label class="field">
            <span>{{ t("members.contactKind") }}</span>
            <select v-model="c.kind">
              <option value="guardian">{{ t("members.kinds.guardian") }}</option>
              <option value="emergency">{{ t("members.kinds.emergency") }}</option>
              <option value="other">{{ t("members.kinds.other") }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("members.name") }}</span><input v-model="c.name" required maxlength="200" autocomplete="off" /></label>
          <label class="field"><span>{{ t("members.relation") }}</span><input v-model="c.relation" maxlength="200" :placeholder="t('members.relationHint')" /></label>
          <label class="field"><span>{{ t("members.phone") }}</span><input v-model="c.phone" type="tel" maxlength="40" :pattern="PHONE_PATTERN" :title="t('join.phoneHint')" autocomplete="off" /></label>
          <label class="field"><span>{{ t("members.email") }}</span><input v-model="c.email" type="email" :pattern="EMAIL_PATTERN" autocomplete="off" /></label>
          <label class="field"><span>{{ t("members.notes") }}</span><input v-model="c.notes" maxlength="4000" /></label>
        </div>
        <div class="contact-actions">
          <label class="check"><input v-model="c.receives_messages" type="checkbox" /> {{ t("members.receivesMessages") }}</label>
          <label class="check"><input v-model="c.info_opt_out" type="checkbox" /> {{ t("members.infoOptOut") }}</label>
          <label class="check">
            <input type="checkbox" :checked="!!c.whatsapp_on" @change="setConsent(c, ($event.target as HTMLInputElement).checked)" />
            {{ t("members.whatsappConsent") }}
          </label>
          <button type="button" class="danger" @click="form.contacts.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
      </div>
      <div v-if="!readOnly" class="actions">
        <button type="button" @click="addContact('guardian')">{{ t("members.addGuardian") }}</button>
        <button type="button" @click="addContact('emergency')">{{ t("members.addEmergency") }}</button>
        <button type="button" @click="addContact('other')">{{ t("members.addOther") }}</button>
      </div>
    </section>
    </fieldset>

    <section class="card stack">
      <h2>{{ t(look.sepa ? "members.bank" : "members.bankNoSepa") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.accountHolder") }}</span><input v-model="form.account_holder" maxlength="200" autocomplete="off" /></label>
        <label class="field">
          <span>{{ t("members.iban") }}</span>
          <input v-model="form.iban" autocomplete="off" spellcheck="false" :placeholder="form.removeIban ? t('members.ibanRemoved') : loaded?.iban_masked || (look.sepa ? 'DE00 0000 0000 0000 0000 00' : '')" />
        </label>
        <label v-if="!look.sepa || loaded?.has_account_details" class="field">
          <span>{{ t("members.accountDetails") }}</span>
          <input v-model="form.account_details" maxlength="200" autocomplete="off" spellcheck="false" :placeholder="form.removeIban ? t('members.ibanRemoved') : loaded?.account_masked || t('members.accountDetailsExample')" />
        </label>
        <label class="field"><span>BIC</span><input v-model="form.bic" maxlength="11" autocomplete="off" /></label>
        <template v-if="look.sepa || loaded?.mandate_signed_on">
          <label class="field"><span>{{ t("members.mandateRef") }}</span><input v-model="form.mandate_ref" maxlength="35" pattern="[A-Za-z0-9+?\/:\(\).,'\-]+" :title="t('members.mandateRefHint')" :placeholder="t('members.mandateAuto')" /></label>
          <label class="field"><span>{{ t("members.mandateSigned") }}</span><input v-model="form.mandate_signed_on" type="date" :disabled="!look.sepa" /></label>
        </template>
      </div>
      <p class="muted">{{ t(look.sepa ? "members.ibanHint" : "members.accountHint") }}</p>
      <fieldset v-if="mandateChoice" id="mandate-change" class="mandate-change stack" :class="{ missing: mandateChoiceMissing && !form.mandate_change }">
        <legend>{{ t("members.mandateChange") }}</legend>
        <label class="check">
          <input v-model="form.mandate_change" type="radio" name="mandate_change" value="amend" />
          <span><strong>{{ t("members.mandateAmend") }}</strong><br /><span class="muted">{{ t("members.mandateAmendHint") }}</span></span>
        </label>
        <label class="check">
          <input v-model="form.mandate_change" type="radio" name="mandate_change" value="new" />
          <span><strong>{{ t("members.mandateNew") }}</strong><br /><span class="muted">{{ t("members.mandateNewHint") }}</span></span>
        </label>
        <p v-if="mandateChoiceMissing && !form.mandate_change" class="note warn" role="alert">{{ t("members.mandateChoose") }}</p>
        <div v-if="mandateSameDay && sameDayAsked" class="note warn" role="alert">
          <p>{{ t("members.mandateSameDay") }}</p>
          <label class="check"><input v-model="sameDayConfirmed" type="checkbox" /> {{ t("members.mandateSameDayConfirm", [formatDay(form.mandate_signed_on, locale)]) }}</label>
        </div>
      </fieldset>
      <p v-if="loaded?.mandate_amendment.length" class="note" data-test="mandate-amendment">
        {{ t("members.mandateAmendmentPending", { what: loaded.mandate_amendment.map((k) => t(`fees.amendment.${k}`)).join(", ") }) }}
      </p>
      <div v-if="loaded?.has_iban || loaded?.has_account_details" class="actions">
        <button v-if="can('bank')" type="button" @click="showIban">{{ t(loaded?.has_iban ? "members.showIban" : "members.showAccount") }}</button>
        <code v-if="shownIban">{{ shownIban }}</code>
        <button v-if="!form.removeIban" type="button" class="danger" @click="form.removeIban = true; form.iban = ''">{{ t("members.removeIban") }}</button>
        <button v-else type="button" @click="form.removeIban = false">{{ t("members.keepIban") }}</button>
      </div>
    </section>

    <section v-if="fee" class="card stack">
      <h2>{{ t("members.fees") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("fees.rates.category") }}</span>
          <select v-model="fee.category_id">
            <option :value="null">
              {{ t("members.feeByAge") }}{{ fee.category_now !== null && !fee.category_id ? ` (${feeCategories.find((c) => c.id === fee?.category_now)?.name ?? ""})` : "" }}
            </option>
            <option v-for="c in feeCategories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
      </div>
      <label class="check"><input v-model="fee.exempt" type="checkbox" /> {{ t("members.feeExempt") }}</label>
      <label v-if="look.sepa" class="check"><input v-model="fee.fee_clause" type="checkbox" /> {{ t("members.feeClause") }}</label>
      <label class="field narrow">
        <span>{{ t("members.paymentMethod") }}</span>
        <select v-model="fee.payment_method" :disabled="cashByPayer">
          <option v-if="look.sepa" value="sepa">{{ t("members.methods.sepa") }}</option>
          <option value="transfer">{{ t("members.methods.transfer") }}</option>
          <option value="cash">{{ t("members.methods.cash") }}</option>
        </select>
      </label>
      <p v-if="cashByPayer" class="muted small">
        <template v-if="familyPayer">
          {{ t("members.payCashByPayer") }}
          <RouterLink :to="{ name: 'member', params: { id: familyPayer.id } }">{{ familyPayer.first_name }} {{ familyPayer.last_name }}</RouterLink>
        </template>
        <template v-else>{{ t("members.payCashNoPayer") }}</template>
      </p>
      <template v-if="admissions.length">
        <h3>{{ t("members.admissions") }}</h3>
        <div v-for="a in admissions" :key="admissionKey(a)" class="admission">
          <div class="admission-line">
            <span>{{ a.department || t("fees.runs.club") }} · {{ formatDay(a.due_on, locale) }}</span>
            <span class="num">
              {{ money(a.to_pay_cents, locale) }}
              <span v-if="a.to_pay_cents !== a.amount_cents" class="muted"> ({{ t("members.of", [money(a.amount_cents, locale)]) }})</span>
            </span>
            <span class="muted state">
              <template v-if="a.charged_run_id">{{ t("members.admissionCharged") }}</template>
              <template v-else-if="a.waive_reason">{{ t("members.waived", [a.waive_reason]) }}</template>
              <template v-else>{{ t("members.admissionOpen") }}</template>
            </span>
            <span v-if="!a.charged_run_id && waiver?.key !== admissionKey(a)" class="row-actions">
              <button type="button" :disabled="busy" @click="startWaiver(a)">{{ t(a.waive_reason ? "members.waiveChange" : "members.waiveAll") }}</button>
              <button v-if="a.waive_reason" type="button" :disabled="busy" @click="saveWaiver(a, true)">{{ t("members.waiveUndo") }}</button>
            </span>
          </div>
          <div v-if="waiver && waiver.key === admissionKey(a)" class="waiver">
            <div class="choice">
              <label class="check"><input v-model="waiver.all" type="radio" :value="true" /> {{ t("members.waiveFull") }}</label>
              <label class="check"><input v-model="waiver.all" type="radio" :value="false" /> {{ t("members.waivePart") }}</label>
            </div>
            <div class="fields">
              <label v-if="!waiver.all" class="field narrow">
                <span>{{ t("members.waivePartAmount", { currency: look.currency }) }}</span>
                <input v-model="waiver.amount" inputmode="decimal" :aria-invalid="waiver.amountWrong" @keydown.enter.prevent="saveWaiver(a)" />
                <small v-if="waiver.amountWrong" class="warn">{{ t("fees.rates.amountWrong") }}</small>
              </label>
              <label class="field">
                <span>{{ t("members.waiveReason") }}</span>
                <input v-model="waiver.reason" maxlength="500" @keydown.enter.prevent="saveWaiver(a)" />
              </label>
            </div>
            <div class="actions">
              <button type="button" class="primary" :disabled="busy || !waiver.reason.trim()" @click="saveWaiver(a)">{{ t("members.waiveSave") }}</button>
              <button type="button" @click="waiver = null">{{ t("common.cancel") }}</button>
            </div>
          </div>
        </div>
      </template>
    </section>

    <MemberAccount v-if="!isNew && modules.fees && can('fees') && loaded" :key="loaded.id" :member-id="loaded.id" />

    <section v-if="consentAnswers.length" class="card stack">
      <h2>{{ t("nav.consents") }}</h2>
      <table class="list">
        <tbody>
          <tr v-for="a in consentAnswers" :key="a.topic">
            <td>{{ a.title }}</td>
            <td>
              <template v-if="a.agreed !== null">{{ a.agreed ? t("consents.yes") : t("consents.no") }}</template>
              <span v-else class="warn">{{ a.version ? t("consents.oldVersion", [a.version]) : t("consents.missing") }}</span>
            </td>
            <td class="muted">{{ a.at ? `${formatDay(a.at.slice(0, 10), locale)} · ${t(`consents.via.${a.via}`)}${a.recorded_by ? ` · ${a.recorded_by}` : ""}` : "" }}</td>
            <td>
              <select :value="paper[a.topic] ?? ''" :aria-label="`${t('consents.paper')}: ${a.title}`" @change="paper[a.topic] = ($event.target as HTMLSelectElement).value">
                <option value="">{{ t("consents.paper") }} …</option>
                <option value="yes">{{ t("consents.yes") }}</option>
                <option value="no">{{ t("consents.no") }}</option>
              </select>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="Object.values(paper).some(Boolean)" class="actions">
        <input v-model="paperBy" maxlength="200" :placeholder="t('consents.recordedBy')" :aria-label="t('consents.recordedBy')" />
        <button type="button" @click="recordPaper">{{ t("consents.recordPaper") }}</button>
      </div>
    </section>

    <fieldset class="plain stack" :disabled="!can('members')">
    <section class="card stack">
      <h2>{{ t("members.notes") }}</h2>
      <textarea v-model="form.notes" rows="3" maxlength="4000" />
    </section>
    </fieldset>

    </fieldset>

    <section v-if="!isNew && can('members') && !loaded?.archived_on" class="card stack">
      <div class="danger-zone">
        <span class="muted">{{ archivable ? t("archive.archiveHint") : t("archive.archiveCurrentHint") }}</span>
        <button type="button" :disabled="busy || !archivable || dirty" @click="archiveMember">{{ t("archive.archive") }}</button>
      </div>
      <!-- with "always archive", the board still deletes a current member entered by mistake -->
      <div v-if="!alwaysArchive || (can('members.delete') && !archivable)" class="danger-zone">
        <span class="muted">{{ can("members.delete") ? t("members.deleteHint") : t("archive.deleteBoardOnly") }}</span>
        <button v-if="can('members.delete') && !deleteAsk" type="button" class="danger" @click="deleteAsk = true">{{ t("members.delete") }}</button>
      </div>
      <p v-if="alwaysArchive && archivable" class="muted small">{{ t("archive.alwaysArchiveOn") }}</p>
      <TypedConfirm
        v-if="deleteAsk && loaded"
        :name="`${loaded.first_name} ${loaded.last_name}`"
        :busy="busy"
        @confirm="remove"
        @cancel="deleteAsk = false"
      />
    </section>

    <div v-if="(can('members') || can('bank.write') || fee) && !loaded?.archived_on" class="savebar">
      <ErrorNote :error="error" />
      <p v-if="done && !dirty" class="note ok">{{ t("common.saved") }}</p>
      <p v-if="leadWarning.length" class="note warn" role="alert">{{ t(leadNeeds === "declaration" ? "qualifications.leadWarningDeclaration" : "qualifications.leadWarning", [leadWarning.join(", ")]) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ leadWarning.length ? t("qualifications.saveAnyway") : t("common.save") }}</button>
        <span v-if="dirty" class="muted">{{ t("common.unsaved") }}</span>
      </div>
    </div>
  </form>
</template>

<style scoped>
/* a long address breaks instead of making the page wider */
.proof-sign {
  max-width: 480px;
}
.proof-mail {
  max-width: 100%;
  white-space: normal;
}
.proof-mail,
.cancel-mail {
  min-width: 0;
  overflow-wrap: anywhere;
}
.pill {
  margin-left: 6px;
}
.head h1 {
  overflow-wrap: anywhere; /* a long name without spaces wraps at 390 px */
}
.mandate-change {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 12px;
  margin: 0;
  min-width: 0;
}
.mandate-change.missing {
  border-color: var(--danger);
}
.mandate-change .check {
  align-items: flex-start;
}
.rejoin {
  align-items: flex-end;
}
.earlier {
  display: flex;
  gap: 12px;
  align-items: baseline;
  flex-wrap: wrap;
}
button.link {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  text-decoration: underline;
  cursor: pointer;
}
.inline-box p {
  margin: 0 0 8px;
}
.admission {
  border-top: 1px solid var(--line);
  padding: 8px 0;
}
.admission-line {
  display: flex;
  gap: 8px 16px;
  align-items: center;
  flex-wrap: wrap;
}
.admission-line .state {
  flex: 1;
  min-width: 140px;
}
.waiver {
  margin-top: 8px;
  padding: 10px;
  border-radius: var(--radius);
  background: var(--panel2);
}
.choice {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.small {
  font-size: 0.9rem;
}
.inline-form {
  border-left: 3px solid var(--line);
  padding-left: 12px;
}
.docs {
  margin: 0;
  padding-left: 18px;
}
.struck {
  text-decoration: line-through;
}
.warn-text {
  color: var(--warn);
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.head h1 {
  margin: 0;
}
h3 {
  font-size: 1rem;
  margin: 12px 0 6px;
}
.row-line {
  align-items: end;
}
.group-line {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.group-line > span {
  flex: 1;
  min-width: 160px;
}
.group-line select {
  width: auto;
}
.group-line .since {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.group-line .since input {
  width: auto;
}
.group-history ul {
  margin: 6px 0;
  padding-left: 18px;
}
.contact {
  border-top: 1px solid var(--line);
  padding-top: 12px;
}
.contact-actions {
  display: flex;
  gap: 16px;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 8px;
}
fieldset.plain {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}
.archived-note {
  background: color-mix(in srgb, var(--warn, #a86400) 12%, var(--panel));
}
.archived-note p {
  margin: 0 0 8px;
}
.danger-zone {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.warn {
  color: var(--warn);
}
.savebar {
  position: sticky;
  bottom: 0;
  padding: 8px 0 12px;
  background: var(--bg);
  border-top: 1px solid var(--line);
}
.savebar .actions {
  margin-top: 0;
  align-items: center;
}
form {
  padding-bottom: 24px;
}
</style>
