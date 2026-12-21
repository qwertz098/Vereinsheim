<script setup lang="ts">
// Cash boxes for the board and the treasurer: name, department, opening balance and day, keepers (accounts that book
// in the box, members named as responsible), whether the balance may go below zero, closing and opening again. A box
// with a book is never deleted, only closed (with nothing left in it).
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { can } from "../../session";
import type { MemberHit, Structure } from "../../types";
import { fromMinor, money as shownMoney, toMinor } from "../../money";
import { look } from "../../theme";
import type { Box, BoxList } from "./types";

interface Account {
  id: number;
  name: string;
  login: string;
  roles: string[];
  books: boolean;
}
interface Draft {
  id: number | null;
  name: string;
  department_id: number | null;
  opening: string;
  opening_on: string;
  allow_negative: boolean;
  note: string;
  users: number[];
  members: { id: number; name: string }[];
}

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const boxes = ref<Box[]>([]);
const accounts = ref<Account[]>([]);
const departments = ref<{ id: number; name: string }[]>([]);
const draft = ref<Draft | null>(null);
const removing = ref<number | null>(null);
const money = (minor: number) => shownMoney(minor, locale.value);

async function load(): Promise<void> {
  const [list, options] = await Promise.all([
    api.get<BoxList>("/pettycash/boxes", { closed: true }),
    api.get<{ items: Account[] }>("/pettycash/keeper-options"),
  ]);
  boxes.value = list.items;
  accounts.value = options.items;
  if (can("members.read")) departments.value = (await api.get<Structure>("/departments")).items;
}
onMounted(() => run(load));

function fresh(): void {
  draft.value = { id: null, name: "", department_id: null, opening: fromMinor(0), opening_on: todayIso(), allow_negative: false, note: "", users: [], members: [] };
}
function edit(b: Box): void {
  draft.value = {
    id: b.id,
    name: b.name,
    department_id: b.department_id,
    opening: fromMinor(b.opening_balance),
    opening_on: b.opening_on,
    allow_negative: b.allow_negative,
    note: b.note,
    users: b.keepers.flatMap((k) => (k.admin_user_id ? [k.admin_user_id] : [])),
    members: b.keepers.flatMap((k) => (k.member_id ? [{ id: k.member_id, name: k.name }] : [])),
  };
}
const editedBox = computed(() => boxes.value.find((b) => b.id === draft.value?.id) ?? null);
// the server fixes the opening balance and day once the box has an entry or a cash count
const openingFixed = computed(() => (editedBox.value?.entries ?? 0) > 0 || !!editedBox.value?.last_count);
// an opening balance that is no amount blocks saving (it would otherwise be sent as 0)
const openingMinor = computed(() => (draft.value ? toMinor(draft.value.opening) : null));
const openingInvalid = computed(() => !!draft.value && !openingFixed.value && openingMinor.value === null);
const noKeeper = computed(() => !!draft.value && !draft.value.users.length && !draft.value.members.length);
function addMember(m: MemberHit): void {
  if (draft.value && !draft.value.members.some((x) => x.id === m.id)) draft.value.members.push({ id: m.id, name: `${m.first_name} ${m.last_name}` });
}

const save = () =>
  run(async () => {
    const d = draft.value;
    if (!d) return;
    const body: Record<string, unknown> = {
      name: d.name,
      department_id: d.department_id,
      allow_negative: d.allow_negative,
      note: d.note,
      keeper_user_ids: d.users,
      keeper_member_ids: d.members.map((m) => m.id),
    };
    if (!openingFixed.value) {
      if (openingMinor.value === null) return;
      body.opening_balance = openingMinor.value;
      body.opening_on = d.opening_on;
    }
    if (d.id === null) await api.post("/pettycash/boxes", body);
    else await api.patch(`/pettycash/boxes/${d.id}`, body);
    draft.value = null;
    await load();
  });
const setClosed = (b: Box, closed: boolean) =>
  run(async () => {
    await api.patch(`/pettycash/boxes/${b.id}`, { closed });
    await load();
  });
const remove = (b: Box) =>
  run(async () => {
    await api.del(`/pettycash/boxes/${b.id}`);
    removing.value = null;
    await load();
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="actions top">
      <button type="button" class="primary" @click="fresh">{{ t("pettycash.boxes.add") }}</button>
    </div>

    <form v-if="draft" class="card stack" @submit.prevent="save">
      <h2>{{ draft.id === null ? t("pettycash.boxes.add") : draft.name }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("pettycash.boxes.name") }}</span><input v-model="draft.name" maxlength="200" required :placeholder="t('pettycash.boxes.nameHint')" /></label>
        <label v-if="departments.length" class="field">
          <span>{{ t("pettycash.boxes.department") }}</span>
          <select v-model="draft.department_id">
            <option :value="null">{{ t("pettycash.boxes.noDepartment") }}</option>
            <option v-for="d in departments" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("pettycash.boxes.opening") }} ({{ look.currency }})</span>
          <input v-model="draft.opening" inputmode="decimal" :disabled="openingFixed" :aria-invalid="openingInvalid" aria-describedby="opening-problem" />
          <small v-if="openingInvalid" id="opening-problem" class="problem">{{ t("pettycash.boxes.openingInvalid") }}</small>
        </label>
        <label class="field"><span>{{ t("pettycash.boxes.openingOn") }}</span><input v-model="draft.opening_on" type="date" :max="todayIso()" :disabled="openingFixed" required /></label>
        <label class="field"><span>{{ t("pettycash.note") }}</span><input v-model="draft.note" maxlength="500" /></label>
      </div>
      <p v-if="openingFixed" class="muted small">{{ t("pettycash.boxes.openingFixed") }}</p>
      <label class="check"><input v-model="draft.allow_negative" type="checkbox" /> {{ t("pettycash.boxes.allowNegative") }}</label>
      <fieldset class="stack">
        <legend>{{ t("pettycash.boxes.keeperAccounts") }}</legend>
        <p class="muted small">{{ t("pettycash.boxes.keeperAccountsHint") }}</p>
        <label v-for="a in accounts" :key="a.id" class="check">
          <input v-model="draft.users" type="checkbox" :value="a.id" :disabled="!a.books && !draft.users.includes(a.id)" />
          <span>{{ a.name || a.login }} <span class="muted small">({{ a.login }}<template v-if="!a.books">, {{ t("pettycash.boxes.cannotBook") }}</template>)</span></span>
        </label>
      </fieldset>
      <fieldset v-if="can('members.read')" class="stack">
        <legend>{{ t("pettycash.boxes.keeperMembers") }}</legend>
        <p class="muted small">{{ t("pettycash.boxes.keeperMembersHint") }}</p>
        <ul v-if="draft.members.length" class="chips">
          <li v-for="m in draft.members" :key="m.id">
            {{ m.name }} <button type="button" class="link" :aria-label="t('common.remove')" @click="draft.members = draft.members.filter((x) => x.id !== m.id)">{{ t("common.remove") }}</button>
          </li>
        </ul>
        <MemberPicker :label="t('pettycash.boxes.addMember')" :exclude="draft.members.map((m) => m.id)" @pick="addMember" />
      </fieldset>
      <p v-if="noKeeper" class="note warn">{{ t("pettycash.boxes.noKeeper") }}</p>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy || !draft.name.trim() || openingInvalid">{{ t("common.save") }}</button>
        <button type="button" @click="draft = null">{{ t("common.cancel") }}</button>
      </div>
    </form>

    <section class="card">
      <p v-if="!boxes.length" class="muted">{{ t("pettycash.boxes.none") }}</p>
      <table v-else class="list">
        <thead>
          <tr>
            <th>{{ t("pettycash.box") }}</th>
            <th>{{ t("pettycash.boxes.keepers") }}</th>
            <th class="num">{{ t("pettycash.balance") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="b in boxes" :key="b.id" :class="{ muted: b.closed_on }">
            <td>
              <RouterLink :to="{ name: 'pettycash', params: { tab: 'book' }, query: { box: b.id } }">{{ b.name }}</RouterLink>
              <div class="muted small">
                <template v-if="b.department">{{ b.department }} · </template>{{ t("pettycash.boxes.openedOn", [formatDay(b.opening_on, locale), money(b.opening_balance)]) }}
                <template v-if="b.closed_on"> · {{ t("pettycash.closedOn", [formatDay(b.closed_on, locale)]) }}</template>
              </div>
            </td>
            <td :data-label="t('pettycash.boxes.keepers')">
              <template v-if="b.keepers.length">{{ b.keepers.map((k) => k.name).join(", ") }}</template>
              <span v-else-if="!b.closed_on" class="warn">{{ t("pettycash.boxes.noKeeperShort") }}</span>
              <template v-else>–</template>
            </td>
            <td class="num" :data-label="t('pettycash.balance')">{{ money(b.balance) }}</td>
            <td>
              <div class="row-actions">
                <button type="button" @click="edit(b)">{{ t("common.edit") }}</button>
                <button v-if="!b.closed_on" type="button" :disabled="busy || b.balance !== 0" :title="b.balance !== 0 ? t('pettycash.boxes.closeHint') : ''" @click="setClosed(b, true)">{{ t("pettycash.boxes.close") }}</button>
                <button v-else type="button" :disabled="busy" @click="setClosed(b, false)">{{ t("pettycash.boxes.reopen") }}</button>
                <template v-if="!b.entries && !b.last_count">
                  <button v-if="removing !== b.id" type="button" class="danger" @click="removing = b.id">{{ t("common.delete") }}</button>
                  <button v-else type="button" class="primary danger" :disabled="busy" @click="remove(b)">{{ t("pettycash.boxes.deleteConfirm") }}</button>
                </template>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="muted small">{{ t("pettycash.boxes.closeHint") }}</p>
    </section>
  </div>
</template>

<style scoped>
.top {
  margin-top: 0;
}
.small {
  font-size: 0.88rem;
}
fieldset {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px 12px;
  margin: 0;
}
legend {
  padding: 0 4px;
  font-weight: 600;
}
.chips {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
.problem,
.warn {
  color: var(--warn);
}
.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  justify-content: flex-end;
}
</style>
