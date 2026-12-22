<script setup lang="ts">
import { nextTick, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import type { Family, MemberHit } from "../../types";

interface Draft {
  id: number | null;
  name: string;
  notes: string;
  payer_member_id: number | null;
  members: { id: number; first_name: string; last_name: string }[];
}

const { t } = useI18n();
const families = ref<Family[]>([]);
const draft = ref<Draft | null>(null);
const filter = ref("");
const { error, busy, run } = useAction();
const blank = (): Draft => ({ id: null, name: "", notes: "", payer_member_id: null, members: [] });
const draftForm = ref<HTMLFormElement | null>(null);

function open(d: Draft): void {
  draft.value = reactive(d);
  void nextTick(() => draftForm.value?.scrollIntoView({ behavior: "smooth", block: "start" }));
}

async function load(): Promise<void> {
  families.value = (await api.get<{ items: Family[] }>("/families")).items;
}

function edit(f: Family): void {
  open({ id: f.id, name: f.name, notes: f.notes, payer_member_id: f.payer_member_id, members: [...f.members] });
}

function addMember(m: MemberHit): void {
  if (!draft.value) return;
  draft.value.members.push({ id: m.id, first_name: m.first_name, last_name: m.last_name });
  if (!draft.value.name) draft.value.name = t("families.defaultName", [m.last_name]);
}

async function save(): Promise<void> {
  const f = draft.value;
  if (!f) return;
  const body = { name: f.name, notes: f.notes, member_ids: f.members.map((m) => m.id) };
  await run(async () => {
    if (f.id === null) await api.post("/families", { ...body, payer_member_id: f.payer_member_id });
    else await api.patch(`/families/${f.id}`, { ...body, payer_member_id: f.payer_member_id });
    draft.value = null;
    await load();
  });
}

const remove = (f: Family) =>
  run(async () => {
    await api.del(`/families/${f.id}`);
    draft.value = null;
    await load();
  });

const shown = () => families.value.filter((f) => !filter.value || `${f.name} ${f.members.map((m) => `${m.first_name} ${m.last_name}`).join(" ")}`.toLowerCase().includes(filter.value.toLowerCase()));

onMounted(() => run(load));
</script>

<template>
  <div class="head">
    <h1>{{ t("nav.families") }}</h1>
    <button v-if="can('members')" type="button" class="primary" @click="open(blank())">{{ t("families.new") }}</button>
  </div>
  <p class="muted">{{ t("families.intro") }}</p>
  <ErrorNote :error="error" />

  <form v-if="draft" ref="draftForm" class="card stack" @submit.prevent="save">
    <h2>{{ draft.id === null ? t("families.new") : draft.name }}</h2>
    <label class="field"><span>{{ t("members.name") }}</span><input v-model="draft.name" required maxlength="200" /></label>
    <div>
      <div v-for="(m, i) in draft.members" :key="m.id" class="member-line">
        <span>{{ m.first_name }} {{ m.last_name }}</span>
        <label class="check">
          <input type="radio" name="payer" :checked="draft.payer_member_id === m.id" @change="draft.payer_member_id = m.id" />
          {{ t("families.payer") }}
        </label>
        <button type="button" class="danger" @click="draft.members.splice(i, 1); if (draft.payer_member_id === m.id) draft.payer_member_id = null">
          {{ t("common.remove") }}
        </button>
      </div>
    </div>
    <label v-if="draft.members.length" class="check">
      <input type="radio" name="payer" :checked="draft.payer_member_id === null" @change="draft.payer_member_id = null" />
      {{ t("families.nobodyPays") }}
    </label>
    <MemberPicker :label="t('families.addMember')" :exclude="draft.members.map((m) => m.id)" show-family @pick="addMember" />
    <p class="muted">{{ t("families.moveHint") }}</p>
    <label class="field"><span>{{ t("members.notes") }}</span><textarea v-model="draft.notes" rows="2" maxlength="4000" /></label>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" @click="draft = null">{{ t("common.cancel") }}</button>
    </div>
  </form>

  <input v-if="families.length > 8" v-model="filter" type="search" class="filter" :placeholder="t('common.search')" />
  <div class="card">
    <p v-if="!families.length" class="muted">{{ t("families.none") }}</p>
    <table v-else class="list">
      <tbody>
        <tr v-for="f in shown()" :key="f.id">
          <td><strong>{{ f.name }}</strong></td>
          <td>
            <span v-for="(m, i) in f.members" :key="m.id" :class="{ muted: m.status === 'left' }">
              <RouterLink :to="{ name: 'member', params: { id: m.id } }">{{ m.first_name }} {{ m.last_name }}</RouterLink>
              <span v-if="m.id === f.payer_member_id" class="muted"> ({{ t("families.payer") }})</span>{{ i < f.members.length - 1 ? ", " : "" }}
            </span>
          </td>
          <td v-if="can('members')">
            <div class="row-actions">
              <button type="button" @click="edit(f)">{{ t("common.edit") }}</button>
              <DeleteButton :label="t('common.delete')" :question="t('families.confirmDelete', [f.name])" :busy="busy" @confirm="remove(f)" />
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.head h1 {
  margin: 0;
}
.member-line {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 4px 0;
}
.member-line span {
  flex: 1;
}
form.card {
  margin-bottom: 12px;
}
.filter {
  margin: 12px 0;
}
</style>
