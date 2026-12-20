<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { LOCALES } from "../../i18n";
import type { Contact, ContactKind, Family, GroupRole, Member, Structure } from "../../types";

// Dates are "" in the form and null on the server; "" for a date the server had means: clear it.
const DATES = ["birth_date", "joined_on", "notice_on", "left_on", "mandate_signed_on", "whatsapp_on"] as const;
const TEXTS = ["member_no", "first_name", "last_name", "gender", "street", "postcode", "city", "country", "phone",
  "email", "language", "account_holder", "bic", "mandate_ref", "notes"] as const;
type Form = Record<(typeof DATES)[number] | (typeof TEXTS)[number], string> & {
  family_id: string;
  iban: string;
  departments: { department_id: string; joined_on: string; left_on: string }[];
  groups: { group_id: number; role: GroupRole }[];
  contacts: Contact[];
};

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const isNew = computed(() => route.params.id === "new");
const loaded = ref<Member | null>(null);
const form = ref<Form | null>(null);
const structure = ref<Structure | null>(null);
const families = ref<Family[]>([]);
const shownIban = ref("");
const addGroup = ref("");
const { error, busy, done, run } = useAction();

const allGroups = computed(() => [
  ...(structure.value?.items.flatMap((dep) => dep.groups.map((g) => ({ id: g.id, label: `${dep.name} › ${g.name}` }))) ?? []),
  ...(structure.value?.groups_without_department.map((g) => ({ id: g.id, label: g.name })) ?? []),
]);
const groupLabel = (id: number) => allGroups.value.find((g) => g.id === id)?.label ?? String(id);
const today = () => new Date().toISOString().slice(0, 10);

function toForm(m: Member | null): Form {
  const f = {} as Form;
  for (const k of TEXTS) f[k] = m ? String(m[k] ?? "") : "";
  for (const k of DATES) f[k] = m ? (m[k] ?? "") : "";
  if (!m) {
    f.joined_on = today();
    f.country = "DE";
  }
  f.family_id = m?.family ? String(m.family.id) : "";
  f.iban = "";
  f.departments = (m?.departments ?? []).map((x) => ({ department_id: String(x.department_id), joined_on: x.joined_on, left_on: x.left_on ?? "" }));
  f.groups = (m?.groups ?? []).map((g) => ({ group_id: g.group_id, role: g.role }));
  f.contacts = (m?.contacts ?? []).map((c) => ({ ...c }));
  return f;
}

async function load(): Promise<void> {
  [structure.value, families.value] = await Promise.all([
    api.get<Structure>("/departments"),
    api.get<{ items: Family[] }>("/families").then((r) => r.items),
  ]);
  loaded.value = isNew.value ? null : await api.get<Member>(`/members/${route.params.id}`);
  form.value = toForm(loaded.value);
  shownIban.value = "";
}

onMounted(async () => {
  await run(load);
  done.value = false; // "saved" only after saving, not after opening
});

function body(): Record<string, unknown> {
  const f = form.value as Form;
  const before = toForm(loaded.value);
  const out: Record<string, unknown> = {};
  const clear: string[] = [];
  for (const k of TEXTS) {
    if (f[k] === before[k]) continue;
    if ((k === "member_no" || k === "mandate_ref") && !f[k]) clear.push(k);
    else out[k] = f[k];
  }
  for (const k of DATES) {
    if (f[k] === before[k]) continue;
    if (f[k]) out[k] = f[k];
    else clear.push(k);
  }
  if (f.family_id !== before.family_id) {
    if (f.family_id) out.family_id = Number(f.family_id);
    else clear.push("family_id");
  }
  if (f.iban) out.iban = f.iban;
  const deps = f.departments.map((x) => ({ department_id: Number(x.department_id), joined_on: x.joined_on, left_on: x.left_on || null }));
  if (isNew.value || JSON.stringify(f.departments) !== JSON.stringify(before.departments)) out.departments = deps;
  if (isNew.value || JSON.stringify(f.groups) !== JSON.stringify(before.groups)) out.groups = f.groups;
  const contacts = f.contacts.map(({ id: _id, ...c }) => c);
  if (isNew.value || JSON.stringify(f.contacts) !== JSON.stringify(before.contacts)) out.contacts = contacts;
  if (clear.length && !isNew.value) out.clear = clear;
  return out;
}

async function save(): Promise<void> {
  const saved = await run(() =>
    isNew.value ? api.post<Member>("/members", body()) : api.patch<Member>(`/members/${route.params.id}`, body()),
  );
  if (!saved) return;
  if (isNew.value) await router.replace({ name: "member", params: { id: saved.id } });
  loaded.value = saved;
  form.value = toForm(saved);
  shownIban.value = "";
}

async function remove(): Promise<void> {
  if (!loaded.value || !confirm(t("members.confirmDelete", [`${loaded.value.first_name} ${loaded.value.last_name}`]))) return;
  await run(() => api.del(`/members/${loaded.value?.id}`));
  if (!error.value) await router.replace({ name: "members" });
}

async function showIban(): Promise<void> {
  const bank = await run(() => api.get<{ iban: string }>(`/members/${route.params.id}/bank`));
  if (bank) shownIban.value = bank.iban;
}

async function removeIban(): Promise<void> {
  if (!loaded.value || !confirm(t("members.confirmRemoveIban"))) return;
  const id = loaded.value.id;
  const saved = await run(() => api.patch<Member>(`/members/${id}`, { iban: "" }));
  if (saved) {
    loaded.value = saved;
    form.value = toForm(saved);
    shownIban.value = "";
  }
}

function addContact(kind: ContactKind): void {
  form.value?.contacts.push({ kind, name: "", relation: "", phone: "", email: "", whatsapp_on: null, receives_messages: true, notes: "" });
}

function pickGroup(): void {
  const id = Number(addGroup.value);
  if (id && form.value && !form.value.groups.some((g) => g.group_id === id)) form.value.groups.push({ group_id: id, role: "participant" });
  addGroup.value = "";
}

function toggleWhatsapp(target: { whatsapp_on: string | null }, on: boolean): void {
  target.whatsapp_on = on ? today() : "";
}
</script>

<template>
  <div class="head">
    <h1>
      <template v-if="isNew">{{ t("members.new") }}</template>
      <template v-else-if="loaded">{{ loaded.first_name }} {{ loaded.last_name }}</template>
    </h1>
    <RouterLink :to="{ name: 'members' }">{{ t("members.back") }}</RouterLink>
  </div>
  <ErrorNote :error="error" />
  <form v-if="form" class="stack" @submit.prevent="save">
    <section class="card stack">
      <h2>{{ t("members.person") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.firstName") }}</span><input v-model="form.first_name" required maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.lastName") }}</span><input v-model="form.last_name" required maxlength="200" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.birthDate") }}</span><input v-model="form.birth_date" type="date" /></label>
        <label class="field">
          <span>{{ t("members.gender") }}</span>
          <select v-model="form.gender">
            <option value="">–</option>
            <option value="f">{{ t("members.genders.f") }}</option>
            <option value="m">{{ t("members.genders.m") }}</option>
            <option value="d">{{ t("members.genders.d") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("members.no") }}</span><input v-model="form.member_no" maxlength="20" :placeholder="t('members.noAuto')" /></label>
      </div>
    </section>

    <section class="card stack">
      <h2>{{ t("members.addressContact") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.street") }}</span><input v-model="form.street" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.postcode") }}</span><input v-model="form.postcode" maxlength="12" inputmode="numeric" /></label>
        <label class="field"><span>{{ t("members.city") }}</span><input v-model="form.city" maxlength="200" /></label>
        <label class="field"><span>{{ t("members.country") }}</span><input v-model="form.country" maxlength="2" /></label>
        <label class="field"><span>{{ t("members.phone") }}</span><input v-model="form.phone" type="tel" maxlength="40" /></label>
        <label class="field"><span>{{ t("members.email") }}</span><input v-model="form.email" type="email" /></label>
        <label class="field">
          <span>{{ t("common.language") }}</span>
          <select v-model="form.language">
            <option value="">–</option>
            <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <label class="check">
        <input type="checkbox" :checked="!!form.whatsapp_on" @change="toggleWhatsapp(form, ($event.target as HTMLInputElement).checked)" />
        {{ t("members.whatsappConsent") }}<span v-if="form.whatsapp_on" class="muted"> ({{ form.whatsapp_on }})</span>
      </label>
    </section>

    <section class="card stack">
      <h2>{{ t("members.membership") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.joinedOn") }}</span><input v-model="form.joined_on" type="date" required /></label>
        <label class="field"><span>{{ t("members.noticeOn") }}</span><input v-model="form.notice_on" type="date" /></label>
        <label class="field"><span>{{ t("members.leftOn") }}</span><input v-model="form.left_on" type="date" /></label>
        <label class="field">
          <span>{{ t("families.family") }}</span>
          <select v-model="form.family_id">
            <option value="">–</option>
            <option v-for="f in families" :key="f.id" :value="String(f.id)">{{ f.name }}</option>
          </select>
        </label>
      </div>

      <template v-if="structure?.items.length">
        <h3>{{ t("structure.departments") }}</h3>
        <div v-for="(dep, i) in form.departments" :key="i" class="fields row-line">
          <label class="field">
            <span>{{ t("structure.department") }}</span>
            <select v-model="dep.department_id" required>
              <option v-for="x in structure.items" :key="x.id" :value="String(x.id)">{{ x.name }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("members.from") }}</span><input v-model="dep.joined_on" type="date" required /></label>
          <label class="field"><span>{{ t("members.until") }}</span><input v-model="dep.left_on" type="date" /></label>
          <button type="button" class="danger" @click="form.departments.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
        <div>
          <button type="button" @click="form.departments.push({ department_id: String(structure.items[0]?.id ?? ''), joined_on: form.joined_on || today(), left_on: '' })">
            {{ t("members.addDepartment") }}
          </button>
        </div>
      </template>

      <template v-if="allGroups.length">
        <h3>{{ t("structure.groups") }}</h3>
        <div v-for="(g, i) in form.groups" :key="g.group_id" class="group-line">
          <span>{{ groupLabel(g.group_id) }}</span>
          <select v-model="g.role" :aria-label="t('members.role')">
            <option value="participant">{{ t("members.roles.participant") }}</option>
            <option value="coach">{{ t("members.roles.coach") }}</option>
            <option value="helper">{{ t("members.roles.helper") }}</option>
          </select>
          <button type="button" class="danger" @click="form.groups.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
        <select v-model="addGroup" :aria-label="t('members.addGroup')" @change="pickGroup">
          <option value="">{{ t("members.addGroup") }}</option>
          <option v-for="g in allGroups.filter((x) => !form?.groups.some((y) => y.group_id === x.id))" :key="g.id" :value="String(g.id)">{{ g.label }}</option>
        </select>
      </template>
    </section>

    <section class="card stack">
      <h2>{{ t("members.contacts") }}</h2>
      <p class="muted">{{ t("members.contactsIntro") }}</p>
      <div v-for="(c, i) in form.contacts" :key="i" class="contact">
        <div class="fields">
          <label class="field">
            <span>{{ t("members.contactKind") }}</span>
            <select v-model="c.kind">
              <option value="guardian">{{ t("members.kinds.guardian") }}</option>
              <option value="emergency">{{ t("members.kinds.emergency") }}</option>
              <option value="other">{{ t("members.kinds.other") }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t("members.name") }}</span><input v-model="c.name" required maxlength="200" /></label>
          <label class="field"><span>{{ t("members.relation") }}</span><input v-model="c.relation" maxlength="200" :placeholder="t('members.relationHint')" /></label>
          <label class="field"><span>{{ t("members.phone") }}</span><input v-model="c.phone" type="tel" maxlength="40" /></label>
          <label class="field"><span>{{ t("members.email") }}</span><input v-model="c.email" type="email" /></label>
        </div>
        <div class="contact-actions">
          <label class="check"><input v-model="c.receives_messages" type="checkbox" /> {{ t("members.receivesMessages") }}</label>
          <label class="check">
            <input type="checkbox" :checked="!!c.whatsapp_on" @change="toggleWhatsapp(c, ($event.target as HTMLInputElement).checked)" />
            {{ t("members.whatsappConsent") }}
          </label>
          <button type="button" class="danger" @click="form.contacts.splice(i, 1)">{{ t("common.remove") }}</button>
        </div>
      </div>
      <div class="actions">
        <button type="button" @click="addContact('guardian')">{{ t("members.addGuardian") }}</button>
        <button type="button" @click="addContact('emergency')">{{ t("members.addEmergency") }}</button>
      </div>
    </section>

    <section class="card stack">
      <h2>{{ t("members.bank") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("members.accountHolder") }}</span><input v-model="form.account_holder" maxlength="200" /></label>
        <label class="field">
          <span>{{ t("members.iban") }}</span>
          <input v-model="form.iban" autocomplete="off" spellcheck="false" :placeholder="loaded?.iban_masked || 'DE00 0000 0000 0000 0000 00'" />
        </label>
        <label class="field"><span>BIC</span><input v-model="form.bic" maxlength="11" autocomplete="off" /></label>
        <label class="field"><span>{{ t("members.mandateRef") }}</span><input v-model="form.mandate_ref" maxlength="35" :placeholder="t('members.mandateAuto')" /></label>
        <label class="field"><span>{{ t("members.mandateSigned") }}</span><input v-model="form.mandate_signed_on" type="date" /></label>
      </div>
      <p class="muted">{{ t("members.ibanHint") }}</p>
      <div v-if="loaded?.has_iban" class="actions">
        <button type="button" @click="showIban">{{ t("members.showIban") }}</button>
        <code v-if="shownIban">{{ shownIban }}</code>
        <button type="button" class="danger" @click="removeIban">
          {{ t("members.removeIban") }}
        </button>
      </div>
    </section>

    <section class="card stack">
      <h2>{{ t("members.notes") }}</h2>
      <textarea v-model="form.notes" rows="3" maxlength="4000" />
    </section>

    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions sticky">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button v-if="!isNew" type="button" class="danger" @click="remove">{{ t("common.delete") }}</button>
    </div>
  </form>
</template>

<style scoped>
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
.group-line span {
  flex: 1;
  min-width: 160px;
}
.group-line select {
  width: auto;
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
.sticky {
  position: sticky;
  bottom: 0;
  padding: 10px 0;
  background: var(--bg);
}
</style>
