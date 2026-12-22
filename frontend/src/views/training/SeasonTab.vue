<script setup lang="ts">
// The season plan of a group, light-weight: macro cycles with meso cycles inside, each with days and goals. The plans
// of a day show the goals of the cycles it lies in.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { loadGroups, type GroupChoice } from "../attendance/groups";
import DeleteButton from "../../components/DeleteButton.vue";
import type { Cycle } from "./types";

type Form = Omit<Cycle, "id"> & { id?: number };
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const groups = ref<GroupChoice[]>([]);
const groupId = ref<number | null>(null);
const items = ref<Cycle[]>([]);
const form = ref<Form | null>(null);
const macros = computed(() => items.value.filter((c) => c.kind === "macro"));
const load = () =>
  run(async () => {
    items.value = groupId.value === null ? [] : (await api.get<{ items: Cycle[] }>("/training/cycles", { group_id: groupId.value })).items;
  });
onMounted(() =>
  run(async () => {
    groups.value = await loadGroups();
    groupId.value = groups.value[0]?.id ?? null;
    await load();
  }),
);
function fresh(kind: "macro" | "meso", parent: Cycle | null = null): Form {
  const today = todayIso();
  return { group_id: groupId.value ?? 0, parent_id: parent?.id ?? null, kind, name: "", first_day: parent?.first_day ?? today, last_day: parent?.last_day ?? today, goals: "" };
}
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  if ((await run(() => api.post("/training/cycles", f))) !== undefined) {
    form.value = null;
    await load();
  }
}
const deleteQuestion = computed(() => {
  const inside = items.value.filter((c) => c.parent_id !== null && c.parent_id === form.value?.id).length;
  return inside ? t("training.confirmDeleteMacro", inside) : t("training.confirmDeleteCycle");
});
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (id === undefined) return;
  if ((await run(() => api.del(`/training/cycles/${id}`))) !== undefined) {
    form.value = null;
    await load();
  }
}
const span = (c: Cycle) => `${formatDay(c.first_day, locale.value)} – ${formatDay(c.last_day, locale.value)}`;
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("training.seasonIntro") }}</p>
    <label class="field group">
      <span>{{ t("training.group") }}</span>
      <select v-model="groupId" @change="load">
        <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
      </select>
    </label>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <h3>{{ t(`training.kinds.${form.kind}`) }}</h3>
      <div class="fields">
        <label class="field"><span>{{ t("training.name") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label v-if="form.kind === 'meso'" class="field">
          <span>{{ t("training.insideMacro") }}</span>
          <select v-model="form.parent_id" required><option v-for="m in macros" :key="m.id" :value="m.id">{{ m.name }}</option></select>
        </label>
        <label class="field"><span>{{ t("training.firstDay") }}</span><input v-model="form.first_day" type="date" required /></label>
        <label class="field"><span>{{ t("training.lastDay") }}</span><input v-model="form.last_day" type="date" required /></label>
      </div>
      <label class="field"><span>{{ t("training.goals") }}</span><textarea v-model="form.goals" rows="3" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id" :label="t('common.delete')" :question="deleteQuestion" :busy="busy" @confirm="remove" />
      </div>
    </form>
    <template v-else-if="groupId !== null">
      <div class="actions"><button type="button" class="primary" @click="form = fresh('macro')">{{ t("training.addMacro") }}</button></div>
      <section v-for="m in macros" :key="m.id" class="card stack">
        <button type="button" class="row" @click="form = { ...m }">
          <strong>{{ m.name }}</strong>
          <span class="muted">{{ span(m) }}</span>
          <span v-if="m.goals">{{ m.goals }}</span>
        </button>
        <ul class="list">
          <li v-for="c in items.filter((x) => x.parent_id === m.id)" :key="c.id">
            <button type="button" class="row" @click="form = { ...c }">
              <strong>{{ c.name }}</strong>
              <span class="muted">{{ span(c) }}</span>
              <span v-if="c.goals">{{ c.goals }}</span>
            </button>
          </li>
        </ul>
        <div class="actions"><button type="button" @click="form = fresh('meso', m)">{{ t("training.addMeso") }}</button></div>
      </section>
      <p v-if="!macros.length" class="muted">{{ t("training.noCycles") }}</p>
    </template>
  </div>
</template>

<style scoped>
.group {
  max-width: 400px;
}
.list {
  list-style: none;
  margin: 0;
  padding: 0 0 0 12px;
}
.row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  width: 100%;
  white-space: normal;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  background: none;
  padding: 6px 2px;
}
.row strong,
.row span {
  overflow-wrap: anywhere;
}
</style>
