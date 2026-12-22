<script setup lang="ts">
// The club's structure: departments, groups, and who is the contact person where. Every level is optional.
import { nextTick, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ContactPersons from "../../components/ContactPersons.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import type { Contacts, Department, Group, Structure } from "../../types";

defineProps<{ embedded?: boolean }>(); // inside a guided procedure, which has its own heading
const { t } = useI18n();
const structure = ref<Structure | null>(null);
const club = ref<Contacts | null>(null);
const newDepartment = ref("");
const newGroup = ref<Record<string, string>>({});
const editing = ref<{ kind: "department" | "group"; id: number; name: string; description: string; department_id: string } | null>(null);
const { error, busy, run } = useAction();
const editForm = ref<HTMLFormElement | null>(null);

async function load(): Promise<void> {
  [structure.value, club.value] = await Promise.all([api.get<Structure>("/departments"), api.get<Contacts>("/club/contacts")]);
}

const act = (work: () => Promise<unknown>) =>
  run(async () => {
    await work();
    await load();
  });

const addDepartment = () =>
  act(async () => {
    await api.post("/departments", { name: newDepartment.value });
    newDepartment.value = "";
  });

const addGroup = (departmentId: number | null) =>
  act(async () => {
    const key = String(departmentId ?? "none");
    await api.post("/groups", { name: newGroup.value[key], department_id: departmentId });
    newGroup.value[key] = "";
  });

function startEdit(kind: "department" | "group", item: Department | Group): void {
  editing.value = {
    kind,
    id: item.id,
    name: item.name,
    description: item.description,
    department_id: "department_id" in item && item.department_id !== null ? String(item.department_id) : "",
  };
  void nextTick(() => editForm.value?.scrollIntoView({ behavior: "smooth", block: "center" }));
}

const saveEdit = () =>
  act(async () => {
    const e = editing.value;
    if (!e) return;
    if (e.kind === "department") await api.patch(`/departments/${e.id}`, { name: e.name, description: e.description });
    else
      await api.patch(`/groups/${e.id}`, {
        name: e.name,
        description: e.description,
        department_id: e.department_id ? Number(e.department_id) : null,
      });
    editing.value = null;
  });

const remove = (kind: "departments" | "groups", id: number) => act(() => api.del(`/${kind}/${id}`));

const setContacts = (path: string, body: object) => act(() => api.patch(path, body));

onMounted(() => run(load));
</script>

<template>
  <template v-if="!embedded">
    <h1>{{ t("nav.structure") }}</h1>
    <p class="muted">{{ t("structure.intro") }}</p>
  </template>
  <ErrorNote :error="error" />

  <section v-if="club" class="card stack">
    <h2>{{ t("structure.club") }}</h2>
    <ContactPersons :contacts="club" top @change="(body) => setContacts('/club/contacts', body)" />
  </section>

  <form v-if="editing" ref="editForm" class="card stack" @submit.prevent="saveEdit">
    <h2>{{ editing.name }}</h2>
    <div class="fields">
      <label class="field"><span>{{ t("members.name") }}</span><input v-model="editing.name" required maxlength="200" /></label>
      <label class="field"><span>{{ t("structure.description") }}</span><input v-model="editing.description" maxlength="500" /></label>
      <label v-if="editing.kind === 'group'" class="field">
        <span>{{ t("structure.department") }}</span>
        <select v-model="editing.department_id">
          <option value="">{{ t("structure.noDepartment") }}</option>
          <option v-for="d in structure?.items" :key="d.id" :value="String(d.id)">{{ d.name }}</option>
        </select>
      </label>
    </div>
    <div class="actions">
      <button class="primary" type="submit">{{ t("common.save") }}</button>
      <button type="button" @click="editing = null">{{ t("common.cancel") }}</button>
    </div>
  </form>

  <template v-if="structure">
    <section v-for="dep in structure.items" :key="dep.id" class="card stack">
      <div class="title">
        <h2>{{ dep.name }}</h2>
        <RouterLink class="muted" :to="{ name: 'members', query: { department_id: dep.id } }">{{ t("structure.memberCount", [dep.members]) }}</RouterLink>
        <span class="spacer" />
        <button v-if="can('members')" type="button" @click="startEdit('department', dep)">{{ t("common.edit") }}</button>
        <DeleteButton v-if="can('members')" :label="t('common.delete')" :question="t('structure.confirmDeleteDepartment', [dep.name])" :busy="busy" @confirm="remove('departments', dep.id)" />
      </div>
      <p v-if="dep.description" class="muted">{{ dep.description }}</p>
      <ContactPersons :contacts="dep.contacts" @change="(body) => setContacts(`/departments/${dep.id}`, body)" />
      <div v-for="g in dep.groups" :key="g.id" class="group">
        <div class="title">
          <strong>{{ g.name }}</strong>
          <RouterLink class="muted" :to="{ name: 'members', query: { group_id: g.id } }">{{ t("structure.groupCount", [g.members, g.coaches]) }}</RouterLink>
          <span class="spacer" />
          <button v-if="can('members')" type="button" @click="startEdit('group', g)">{{ t("common.edit") }}</button>
          <DeleteButton v-if="can('members')" :label="t('common.delete')" :question="t('structure.confirmDeleteGroup', [g.name])" :busy="busy" @confirm="remove('groups', g.id)" />
        </div>
        <ContactPersons :contacts="g.contacts" @change="(body) => setContacts(`/groups/${g.id}`, body)" />
      </div>
      <form v-if="can('members')" class="add" @submit.prevent="addGroup(dep.id)">
        <input v-model="newGroup[String(dep.id)]" required maxlength="200" :placeholder="t('structure.newGroup')" />
        <button type="submit">{{ t("common.add") }}</button>
      </form>
    </section>

    <section class="card stack">
      <h2>{{ structure.items.length ? t("structure.groupsWithout") : t("structure.groups") }}</h2>
      <div v-for="g in structure.groups_without_department" :key="g.id" class="group">
        <div class="title">
          <strong>{{ g.name }}</strong>
          <RouterLink class="muted" :to="{ name: 'members', query: { group_id: g.id } }">{{ t("structure.groupCount", [g.members, g.coaches]) }}</RouterLink>
          <span class="spacer" />
          <button v-if="can('members')" type="button" @click="startEdit('group', g)">{{ t("common.edit") }}</button>
          <DeleteButton v-if="can('members')" :label="t('common.delete')" :question="t('structure.confirmDeleteGroup', [g.name])" :busy="busy" @confirm="remove('groups', g.id)" />
        </div>
        <ContactPersons :contacts="g.contacts" @change="(body) => setContacts(`/groups/${g.id}`, body)" />
      </div>
      <form v-if="can('members')" class="add" @submit.prevent="addGroup(null)">
        <input v-model="newGroup.none" required maxlength="200" :placeholder="t('structure.newGroup')" />
        <button type="submit">{{ t("common.add") }}</button>
      </form>
    </section>

    <form v-if="can('members')" class="card add" @submit.prevent="addDepartment">
      <input v-model="newDepartment" required maxlength="200" :placeholder="t('structure.newDepartment')" />
      <button type="submit">{{ t("structure.addDepartment") }}</button>
    </form>
  </template>
</template>

<style scoped>
.title {
  overflow-wrap: anywhere;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.title h2 {
  margin: 0;
}
.spacer {
  flex: 1;
}
.group {
  border-top: 1px solid var(--line);
  padding-top: 10px;
}
.group .title {
  margin-bottom: 8px;
}
.add {
  display: flex;
  gap: 8px;
}
.add input {
  max-width: 360px;
}
@media (max-width: 719px) {
  .title > :is(h2, strong) {
    flex: 1 1 100%;
  }
}
section + section,
form.card {
  margin-top: 12px;
}
</style>
