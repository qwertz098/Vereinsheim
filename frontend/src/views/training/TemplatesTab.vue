<script setup lang="ts">
// Plan templates: for any group, or the template of one weekly slot (offered for that slot's sessions). A plan made
// from a template is a copy; changing one leaves the other.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { adminPlanApi } from "./adminApi";
import DeleteButton from "../../components/DeleteButton.vue";
import ItemsEditor from "./ItemsEditor.vue";
import { weekdayName } from "./labels";
import type { ItemInput, Settings, Slot, Template } from "./types";

interface Form {
  id?: number;
  name: string;
  note: string;
  schedule_id: number | null;
  items: ItemInput[];
}
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const items = ref<Template[]>([]);
const slots = ref<Slot[]>([]);
const settings = ref<Settings | null>(null);
const form = ref<Form | null>(null);
const slotName = (id: number | null) => {
  const s = slots.value.find((x) => x.schedule_id === id);
  return s ? `${s.group_name} · ${weekdayName(s.weekday, locale.value)} ${s.start_time}` : "";
};
const load = () =>
  run(async () => {
    const got = await api.get<{ items: Template[]; slots: Slot[] }>("/training/templates");
    items.value = got.items;
    slots.value = got.slots;
  });
onMounted(() => run(async () => {
  settings.value = await api.get<Settings>("/training/settings");
  await load();
}));
const phases = computed(() => settings.value?.phases ?? []);
const edit = (x: Template): Form => ({ id: x.id, name: x.name, note: x.note, schedule_id: x.schedule_id, items: x.items.map((i) => ({ phase: i.phase, exercise_id: i.exercise_id, title: i.title, minutes: i.minutes, note: i.note })) });
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  if ((await run(() => api.post("/training/templates", f))) !== undefined) {
    form.value = null;
    await load();
  }
}
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (id === undefined) return;
  if ((await run(() => api.del(`/training/templates/${id}`))) !== undefined) {
    form.value = null;
    await load();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("training.templatesIntro") }}</p>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("training.name") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("training.slot") }}</span>
          <select v-model="form.schedule_id">
            <option :value="null">{{ t("training.anySlot") }}</option>
            <option v-for="s in slots" :key="s.schedule_id" :value="s.schedule_id">{{ slotName(s.schedule_id) }}</option>
          </select>
        </label>
      </div>
      <ItemsEditor v-model:items="form.items" :phases="phases" :search="adminPlanApi.searchExercises" />
      <label class="field"><span>{{ t("training.planNote") }}</span><textarea v-model="form.note" rows="2" maxlength="2000" /></label>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id" :label="t('training.deleteTemplate')" :question="t('training.confirmDeleteTemplate')" :busy="busy" @confirm="remove" />
      </div>
    </form>
    <template v-else>
      <div class="actions"><button type="button" class="primary" @click="form = { name: '', note: '', schedule_id: null, items: [] }">{{ t("training.addTemplate") }}</button></div>
      <div v-if="items.length" class="card">
        <ul class="list">
          <li v-for="x in items" :key="x.id">
            <button type="button" class="row" @click="form = edit(x)">
              <strong>{{ x.name }}</strong>
              <span class="muted">{{ [t("training.parts", x.items.length), t("training.minutesShort", [x.minutes]), slotName(x.schedule_id)].filter(Boolean).join(" · ") }}</span>
            </button>
          </li>
        </ul>
      </div>
      <p v-if="!items.length" class="muted">{{ t("training.noTemplates") }}</p>
    </template>
  </div>
</template>

<style scoped>
.list {
  list-style: none;
  margin: 0;
  padding: 0;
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
  padding: 8px 2px;
}
.row strong,
.row span {
  overflow-wrap: anywhere;
}
</style>
