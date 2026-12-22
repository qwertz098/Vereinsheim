<script setup lang="ts">
// The inventory: items and stock with what is lent and available, lending to a member or a group with a due day,
// the return (pieces missing, a damage), notes, reminders for items overdue, and the list as Excel, CSV or PDF.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money } from "../../money";
import type { MemberHit } from "../../types";
import FileButton from "../pettycash/FileButton.vue";
import { itemBody, itemForm, readAmount, type ItemForm } from "./forms";
import { loadFacilityNotices } from "./notices";
import type { Facility, Item, ItemNote, Lending, Option } from "./types";

const { t, locale } = useI18n();
const items = ref<Item[]>([]);
const currency = ref("EUR");
const lendings = ref<Lending[]>([]);
const facilities = ref<Facility[]>([]);
const groups = ref<Option[]>([]);
const departments = ref<Option[]>([]);
const categories = ref<string[]>([]);
const q = ref("");
const category = ref("");
const retired = ref(false);
const form = ref<ItemForm | null>(null);
const amountWrong = ref(false);
const lend = ref<{ item: Item; quantity: number; member: MemberHit | null; group_id: number | null; due_on: string; note: string } | null>(null);
const back = ref<{ lending: Lending; missing: number; damage: string; note: string } | null>(null);
const detail = ref<{ item: Item; lendings: Lending[]; notes: ItemNote[] } | null>(null);
const note = ref<{ kind: string; quantity: number; text: string } | null>(null);
const sent = ref<{ emails: number; without_email: number } | null>(null);
const { error, busy, run } = useAction();
const CONDITIONS = ["new", "good", "worn", "damaged", "lost", "retired"];

const shown = computed(() => {
  const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
  return items.value.filter((i) => words.every((w) => `${i.name} ${i.number} ${i.category} ${i.location}`.toLowerCase().includes(w)));
});
const overdue = computed(() => lendings.value.filter((l) => l.overdue));
const searchMembers = (text: string) => api.get<{ items: MemberHit[] }>("/facilities/members", { q: text, limit: 8 });
const amount = (v: number | null) => (v === null ? "" : money(v, locale.value, currency.value));

const load = () =>
  run(async () => {
    const [i, l, f, o] = await Promise.all([
      api.get<{ items: Item[]; currency: string }>("/facilities/items", { retired: retired.value, category: category.value || undefined }),
      api.get<{ items: Lending[] }>("/facilities/lendings"),
      api.get<{ items: Facility[] }>("/facilities"),
      api.get<{ groups: Option[]; departments: Option[]; categories: string[] }>("/facilities/options"),
    ]);
    items.value = i.items;
    currency.value = i.currency;
    lendings.value = l.items;
    facilities.value = f.items;
    groups.value = o.groups;
    departments.value = o.departments;
    categories.value = o.categories;
    await loadFacilityNotices();
  });

function newItem(stock: boolean): void {
  amountWrong.value = false;
  form.value = { id: null, name: "", category: "", number: "", facility_id: null, location: "", department_id: null, value: "", purchase_date: "", condition: "good", stock, quantity: stock ? 10 : 1, note: "" };
}
function editItem(i: Item): void {
  amountWrong.value = false;
  form.value = itemForm(i, i.value === null ? "" : fromMinor(i.value));
}

const saveItem = () =>
  run(async () => {
    const f = form.value!;
    const { value, wrong } = readAmount(f.value);
    amountWrong.value = wrong;
    if (wrong) return;
    await api.post("/facilities/items", itemBody(f, value));
    form.value = null;
    await load();
  });

const removeItem = (id: number) =>
  run(async () => {
    await api.del(`/facilities/items/${id}`);
    form.value = null;
    if (detail.value?.item.id === id) detail.value = null;
    await load();
  });

const doLend = () =>
  run(async () => {
    const l = lend.value!;
    await api.post("/facilities/lendings", {
      item_id: l.item.id, quantity: l.quantity, member_id: l.member?.id ?? null, group_id: l.member ? null : l.group_id,
      due_on: l.due_on || null, note: l.note,
    });
    lend.value = null;
    await load();
  });

const doReturn = () =>
  run(async () => {
    const b = back.value!;
    await api.post(`/facilities/lendings/${b.lending.id}/return`, { missing: b.missing, damage: b.damage, note: b.note });
    back.value = null;
    await load();
    if (detail.value) await openItem(detail.value.item.id);
  });

const openItem = (id: number) =>
  run(async () => {
    detail.value = await api.get(`/facilities/items/${id}`);
    note.value = null;
  });

const saveNote = () =>
  run(async () => {
    const n = note.value!;
    await api.post(`/facilities/items/${detail.value!.item.id}/notes`, n);
    await load();
    await openItem(detail.value!.item.id);
  });

const remind = () =>
  run(async () => {
    sent.value = await api.post("/facilities/lendings/remind", {});
    await load();
  });

const removeLending = (l: Lending) =>
  run(async () => {
    await api.del(`/facilities/lendings/${l.id}`);
    await load();
    if (detail.value) await openItem(detail.value.item.id);
  });

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="overdue.length" class="card stack">
      <h2>{{ t("facilities.overdueTitle", [overdue.length]) }}</h2>
      <div v-for="l in overdue" :key="l.id" class="row">
        <span class="grow">
          <strong>{{ l.quantity > 1 ? `${l.quantity} × ` : "" }}{{ l.item_name }}</strong> {{ l.item_number }} · {{ l.borrower }}
          · <span class="warn">{{ t("facilities.dueOn", [formatDay(l.due_on, locale)]) }}</span>
          <small v-if="l.reminders" class="muted"> · {{ t("facilities.reminded", [l.reminders, formatDay(l.reminded_on, locale)]) }}</small>
        </span>
        <button type="button" @click="back = { lending: l, missing: 0, damage: '', note: '' }">{{ t("facilities.takeBack") }}</button>
      </div>
      <div class="actions">
        <button type="button" :disabled="busy" @click="remind">{{ t("facilities.remindOverdue") }}</button>
      </div>
      <p v-if="sent" class="note">{{ t("facilities.remindSent", [sent.emails, sent.without_email]) }}</p>
    </section>
    <form v-if="back" v-reveal="back.lending.id" class="card stack" @submit.prevent="doReturn">
      <h2>{{ t("facilities.takeBackTitle", [back.lending.item_name, back.lending.borrower]) }}</h2>
      <label v-if="back.lending.quantity > 1" class="field"><span>{{ t("facilities.missing") }}</span><input v-model.number="back.missing" type="number" min="0" :max="back.lending.quantity" /></label>
      <label v-else class="check"><input v-model="back.missing" type="checkbox" :true-value="1" :false-value="0" /> {{ t("facilities.notGivenBack") }}</label>
      <label class="field"><span>{{ t("facilities.damage") }}</span><input v-model="back.damage" maxlength="2000" /></label>
      <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="back.note" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("facilities.takeBack") }}</button>
        <button type="button" @click="back = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <div class="bar">
      <label class="field"><span>{{ t("common.search") }}</span><input v-model="q" type="search" /></label>
      <label class="field">
        <span>{{ t("facilities.category") }}</span>
        <select v-model="category" @change="load">
          <option value="">{{ t("facilities.allCategories") }}</option>
          <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
        </select>
      </label>
      <label class="check"><input v-model="retired" type="checkbox" @change="load" /> {{ t("facilities.showRetired") }}</label>
    </div>
    <div class="actions">
      <button type="button" class="primary" @click="newItem(false)">{{ t("facilities.newItem") }}</button>
      <button type="button" @click="newItem(true)">{{ t("facilities.newStock") }}</button>
      <FileButton path="/facilities/export" download="/facilities/downloads" :body="{ what: 'inventory', format: 'xlsx', category, retired }" :label="t('facilities.asExcel')" @error="error = $event" />
      <FileButton path="/facilities/export" download="/facilities/downloads" :body="{ what: 'inventory', format: 'csv', category, retired }" :label="t('facilities.asCsv')" @error="error = $event" />
      <FileButton path="/facilities/export" download="/facilities/downloads" :body="{ what: 'inventory', format: 'pdf', category, retired }" :label="t('facilities.asPdf')" @error="error = $event" />
    </div>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="saveItem">
      <h2>{{ form.stock ? t("facilities.stockItem") : t("facilities.singleItem") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("facilities.itemName") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label class="field"><span>{{ t("facilities.category") }}</span><input v-model="form.category" maxlength="80" list="fac-categories" /></label>
        <label v-if="!form.stock" class="field"><span>{{ t("facilities.number") }}</span><input v-model="form.number" maxlength="40" /></label>
        <label v-else class="field"><span>{{ t("facilities.quantity") }}</span><input v-model.number="form.quantity" type="number" min="0" required /></label>
      </div>
      <datalist id="fac-categories"><option v-for="c in categories" :key="c" :value="c" /></datalist>
      <div class="fields">
        <label class="field">
          <span>{{ t("facilities.facility") }}</span>
          <select v-model="form.facility_id">
            <option :value="null">–</option>
            <option v-for="f in facilities" :key="f.id" :value="f.id">{{ f.full_name }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("facilities.location") }}</span><input v-model="form.location" maxlength="200" /></label>
        <label class="field">
          <span>{{ t("facilities.department") }}</span>
          <select v-model="form.department_id">
            <option :value="null">–</option>
            <option v-for="d in departments" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
        </label>
      </div>
      <div class="fields">
        <label class="field"><span>{{ t("facilities.value", [currency]) }}</span><input v-model="form.value" inputmode="decimal" :aria-invalid="amountWrong" /></label>
        <label class="field"><span>{{ t("facilities.purchased") }}</span><input v-model="form.purchase_date" type="date" /></label>
        <label class="field">
          <span>{{ t("facilities.condition") }}</span>
          <select v-model="form.condition"><option v-for="c in CONDITIONS" :key="c" :value="c">{{ t(`facilities.conditions.${c}`) }}</option></select>
        </label>
      </div>
      <p v-if="amountWrong" class="note error" role="alert">{{ t("fees.rates.amountWrong") }}</p>
      <label class="field"><span>{{ t("facilities.note") }}</span><textarea v-model="form.note" rows="2" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id" :label="t('facilities.deleteItem')" :question="t('facilities.confirmDeleteItem')" :busy="busy" @confirm="removeItem(form.id)" />
      </div>
    </form>
    <form v-if="lend" v-reveal="lend.item.id" class="card stack" @submit.prevent="doLend">
      <h2>{{ t("facilities.lendTitle", [lend.item.name]) }}</h2>
      <p v-if="lend.member" class="row">
        <span class="grow">{{ lend.member.first_name }} {{ lend.member.last_name }}</span>
        <button type="button" @click="lend.member = null">{{ t("common.change") }}</button>
      </p>
      <template v-else>
        <MemberPicker :label="t('facilities.toMember')" :search="searchMembers" @pick="lend.member = $event" />
        <label class="field">
          <span>{{ t("facilities.orGroup") }}</span>
          <select v-model="lend.group_id">
            <option :value="null">–</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
        </label>
      </template>
      <div class="fields">
        <label v-if="lend.item.stock" class="field"><span>{{ t("facilities.quantity") }}</span><input v-model.number="lend.quantity" type="number" min="1" :max="lend.item.available" required /></label>
        <label class="field"><span>{{ t("facilities.dueOnLabel") }}</span><input v-model="lend.due_on" type="date" :min="todayIso()" /></label>
      </div>
      <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="lend.note" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || (!lend.member && !lend.group_id)">{{ t("facilities.lend") }}</button>
        <button type="button" @click="lend = null">{{ t("common.cancel") }}</button>
      </div>
    </form>
    <section v-if="detail" class="card stack">
      <div class="head">
        <h2>{{ detail.item.name }} <span class="muted">{{ detail.item.number }}</span></h2>
        <button type="button" @click="detail = null">{{ t("common.close") }}</button>
      </div>
      <p class="muted">{{ t(`facilities.conditions.${detail.item.condition}`) }} · {{ t("facilities.availableOf", [detail.item.available, detail.item.quantity]) }}<template v-if="detail.item.value !== null"> · {{ amount(detail.item.value) }}</template></p>
      <h3>{{ t("facilities.lendingsTitle") }}</h3>
      <p v-if="!detail.lendings.length" class="muted">{{ t("facilities.noLendings") }}</p>
      <div v-for="l in detail.lendings" :key="l.id" class="row">
        <span class="grow">
          {{ l.quantity > 1 ? `${l.quantity} × ` : "" }}{{ l.borrower }} · {{ formatDay(l.lent_on, locale) }} – {{ l.returned_on ? formatDay(l.returned_on, locale) : t("facilities.dueOn", [formatDay(l.due_on, locale)]) }}
          <span v-if="l.missing" class="warn"> · {{ t("facilities.missingN", [l.missing]) }}</span>
        </span>
        <template v-if="!l.returned_on">
          <button type="button" @click="back = { lending: l, missing: 0, damage: '', note: '' }">{{ t("facilities.takeBack") }}</button>
          <DeleteButton :label="t('common.delete')" :question="t('facilities.confirmDeleteLending', [l.borrower])" :busy="busy" @confirm="removeLending(l)" />
        </template>
      </div>
      <h3>{{ t("facilities.notesTitle") }}</h3>
      <div v-for="n in detail.notes" :key="n.id" class="row">
        <span class="grow">{{ formatDay(n.day, locale) }} · {{ t(`facilities.noteKinds.${n.kind}`) }}<template v-if="n.quantity"> ({{ n.quantity }})</template><template v-if="n.text"> · {{ n.text }}</template></span>
      </div>
      <form v-if="note" class="stack" @submit.prevent="saveNote">
        <div class="fields">
          <label class="field">
            <span>{{ t("facilities.noteKind") }}</span>
            <select v-model="note.kind"><option v-for="k in ['damage', 'loss', 'repair', 'note']" :key="k" :value="k">{{ t(`facilities.noteKinds.${k}`) }}</option></select>
          </label>
          <label v-if="note.kind === 'loss' && detail.item.stock" class="field"><span>{{ t("facilities.quantity") }}</span><input v-model.number="note.quantity" type="number" min="1" /></label>
        </div>
        <label class="field"><span>{{ t("facilities.note") }}</span><input v-model="note.text" maxlength="2000" /></label>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button type="button" @click="note = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <div v-else class="actions"><button type="button" @click="note = { kind: 'damage', quantity: 1, text: '' }">{{ t("facilities.addNote") }}</button></div>
    </section>
    <p v-if="!shown.length" class="muted">{{ t("facilities.noItems") }}</p>
    <section v-if="shown.length" class="card rows">
      <div v-for="i in shown" :key="i.id" class="row item" :class="{ gone: i.condition === 'lost' || i.condition === 'retired' }">
        <span class="grow">
          <strong>{{ i.name }}</strong> <span class="muted">{{ i.number }}</span>
          <span v-if="i.overdue" class="warn"> · {{ t("facilities.overdueN", [i.overdue]) }}</span>
          <br />
          <small class="muted">
            {{ [i.category, i.facility_name, i.location, i.department_name].filter(Boolean).join(" · ") }}
            · {{ t(`facilities.conditions.${i.condition}`) }} · {{ t("facilities.availableOf", [i.available, i.quantity]) }}<template v-if="i.value !== null"> · {{ amount(i.value) }}</template>
          </small>
        </span>
        <button type="button" :disabled="!i.available" @click="lend = { item: i, quantity: 1, member: null, group_id: null, due_on: '', note: '' }">{{ t("facilities.lend") }}</button>
        <button type="button" @click="openItem(i.id)">{{ t("facilities.details") }}</button>
        <button type="button" @click="editItem(i)">{{ t("common.edit") }}</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: end;
}
.bar .field {
  flex: 1;
  min-width: 160px;
}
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
.row.gone {
  opacity: 0.6;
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
.warn {
  color: var(--warn);
}
</style>
