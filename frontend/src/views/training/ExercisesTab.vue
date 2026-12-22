<script setup lang="ts">
// The exercise library: search and filters, and the form of an exercise (Markdown description, minutes, intensity,
// equipment, ages, category, tags, department, discipline with competitions, links, picture). Used exercises are
// switched off instead of deleted.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, useLatest, vReveal } from "../../composables";
import { modules } from "../../modules";
import { photoForUpload } from "../../site/resize";
import DeleteButton from "../../components/DeleteButton.vue";
import ExerciseDetail from "./ExerciseDetail.vue";
import { pictureUrl } from "./adminApi";
import { categoryLabel } from "./labels";
import { INTENSITIES, type Exercise, type ExerciseRow, type Settings } from "./types";

interface Form {
  id?: number;
  title: string;
  description: string;
  minutes: number | null;
  intensity: string;
  equipment: string;
  min_age: number | null;
  max_age: number | null;
  category: string;
  tags: string;
  links: string;
  department_id: number | null;
  discipline_id: number | null;
  active: boolean;
  used: number;
  picture: boolean;
  newPicture: string | null;
  removePicture: boolean;
}
const { t } = useI18n();
const { error, busy, run } = useAction();
const items = ref<ExerciseRow[]>([]);
const used = ref<string[]>([]); // the categories of the exercises
const tags = ref<string[]>([]);
const settings = ref<Settings | null>(null);
const departments = ref<{ id: number; name: string }[]>([]);
const disciplines = ref<{ id: number; name: string }[]>([]);
const filter = ref({ q: "", category: "", tag: "", inactive: false });
const form = ref<Form | null>(null);
const shown = ref<Exercise | null>(null);

const query = () => api.get<{ items: ExerciseRow[]; tags: string[]; categories: string[] }>("/training/exercises", { q: filter.value.q, category: filter.value.category, tag: filter.value.tag, inactive: filter.value.inactive });
const finder = useLatest(query, (v) => {
  items.value = v.items;
  tags.value = v.tags;
  used.value = v.categories;
});
const findError = finder.error;
onMounted(() =>
  run(async () => {
    settings.value = await api.get<Settings>("/training/settings");
    departments.value = (await api.get<{ items: { id: number; name: string }[] }>("/departments")).items;
    if (modules.competitions) {
      disciplines.value = (await api.get<{ items: { id: number; name: string }[] }>("/competitions/disciplines").catch(() => ({ items: [] }))).items;
    }
    await finder.now();
  }),
);
const categories = computed(() => settings.value?.categories ?? []);
// also those no longer in the settings: exercises keep them until they are changed
const filterCategories = computed(() => [...categories.value, ...used.value.filter((u) => !categories.value.some((c) => c.toLowerCase() === u.toLowerCase()))]);
const formCategories = computed(() => [...new Set([...categories.value, form.value?.category ?? ""])].filter(Boolean));
const fresh = (): Form => ({ title: "", description: "", minutes: 10, intensity: "", equipment: "", min_age: null, max_age: null, category: categories.value[0] ?? "", tags: "", links: "", department_id: null, discipline_id: null, active: true, used: 0, picture: false, newPicture: null, removePicture: false });
const edit = (e: Exercise): Form => ({
  id: e.id, title: e.title, description: e.description, minutes: e.minutes, intensity: e.intensity, equipment: e.equipment, min_age: e.min_age, max_age: e.max_age,
  category: e.category, tags: e.tags.join(", "), links: e.links.join("\n"), department_id: e.department_id, discipline_id: e.discipline_id, active: e.active,
  used: e.used, picture: e.picture, newPicture: null, removePicture: false,
});
const num = (v: number | string | null) => (v === null || v === "" ? null : Number(v));
const load = (id: number) => run(() => api.get<Exercise>(`/training/exercises/${id}`));
async function show(id: number): Promise<void> {
  shown.value = (await load(id)) ?? null;
}
async function change(id: number): Promise<void> {
  const e = await load(id);
  if (e) form.value = edit(e);
}
async function choose(ev: Event): Promise<void> {
  const file = (ev.target as HTMLInputElement).files?.[0];
  const f = form.value;
  if (!file || !f) return;
  f.newPicture = (await run(() => photoForUpload(file))) ?? null;
}
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const body = {
    id: f.id, title: f.title, description: f.description, minutes: num(f.minutes), intensity: f.intensity, equipment: f.equipment,
    min_age: num(f.min_age), max_age: num(f.max_age), category: f.category, active: f.active,
    tags: f.tags.split(",").map((x) => x.trim()).filter(Boolean), links: f.links.split("\n").map((x) => x.trim()).filter(Boolean),
    department_id: f.department_id, discipline_id: f.discipline_id, picture: f.newPicture ?? undefined, remove_picture: f.removePicture,
  };
  const got = await run(() => api.post<Exercise>("/training/exercises", body));
  if (got) {
    form.value = null;
    shown.value = got;
    await finder.now();
  }
}
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (id === undefined) return;
  if ((await run(() => api.del(`/training/exercises/${id}`))) !== undefined) {
    form.value = null;
    await finder.now();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error ?? findError" />
    <p class="muted">{{ t("training.libraryIntro") }}</p>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field wide"><span>{{ t("training.title") }}</span><input v-model="form.title" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("training.category") }}</span>
          <select v-model="form.category">
            <option value="">{{ t("training.other") }}</option>
            <option v-for="c in formCategories" :key="c" :value="c">{{ categoryLabel(t, c) }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("training.minutes") }}</span><input v-model.number="form.minutes" type="number" min="1" max="600" /></label>
        <label class="field">
          <span>{{ t("training.intensity") }}</span>
          <select v-model="form.intensity">
            <option value="">–</option>
            <option v-for="i in INTENSITIES" :key="i" :value="i">{{ t(`training.intensities.${i}`) }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("training.minAge") }}</span><input v-model="form.min_age" type="number" min="0" max="120" /></label>
        <label class="field"><span>{{ t("training.maxAge") }}</span><input v-model="form.max_age" type="number" min="0" max="120" /></label>
        <label class="field">
          <span>{{ t("training.department") }}</span>
          <select v-model="form.department_id">
            <option :value="null">{{ t("training.allDepartments") }}</option>
            <option v-for="d in departments" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
        </label>
        <label v-if="disciplines.length" class="field">
          <span>{{ t("training.discipline") }}</span>
          <select v-model="form.discipline_id">
            <option :value="null">–</option>
            <option v-for="d in disciplines" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>{{ t("training.equipment") }}</span><input v-model="form.equipment" maxlength="200" /></label>
      <label class="field"><span>{{ t("training.description") }}</span><textarea v-model="form.description" rows="6" maxlength="10000" /></label>
      <small class="muted">{{ t("training.markdownHint") }}</small>
      <label class="field"><span>{{ t("training.tags") }}</span><input v-model="form.tags" maxlength="400" :list="'training-tags'" /></label>
      <datalist id="training-tags"><option v-for="x in tags" :key="x" :value="x" /></datalist>
      <label class="field"><span>{{ t("training.links") }}</span><textarea v-model="form.links" rows="2" /></label>
      <small class="muted">{{ t("training.linksHint") }}</small>
      <label class="field"><span>{{ t("training.picture") }}</span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" @change="choose" /></label>
      <small class="muted">{{ t("training.pictureHint") }}</small>
      <label v-if="form.picture" class="check"><input v-model="form.removePicture" type="checkbox" /> {{ t("training.removePicture") }}</label>
      <label class="check"><input v-model="form.active" type="checkbox" /> {{ t("training.active") }}</label>
      <p v-if="form.used" class="muted">{{ t("training.usedNote", form.used) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id && !form.used" :label="t('training.deleteExercise')" :question="t('training.confirmDeleteExercise')" :busy="busy" @confirm="remove" />
      </div>
    </form>
    <template v-else>
      <div class="actions"><button type="button" class="primary" @click="form = fresh()">{{ t("training.addExerciseButton") }}</button></div>
      <div class="fields">
        <label class="field"><span>{{ t("common.search") }}</span><input v-model="filter.q" type="search" @input="finder.soon()" /></label>
        <label class="field">
          <span>{{ t("training.category") }}</span>
          <select v-model="filter.category" @change="finder.now()">
            <option value="">{{ t("training.any") }}</option>
            <option v-for="c in filterCategories" :key="c" :value="c">{{ categoryLabel(t, c) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("training.tag") }}</span>
          <select v-model="filter.tag" @change="finder.now()">
            <option value="">{{ t("training.any") }}</option>
            <option v-for="x in tags" :key="x" :value="x">{{ x }}</option>
          </select>
        </label>
      </div>
      <label class="check"><input v-model="filter.inactive" type="checkbox" @change="finder.now()" /> {{ t("training.showInactive") }}</label>
      <ExerciseDetail v-if="shown" :exercise="shown" :picture="shown.picture ? pictureUrl(shown) : ''" @close="shown = null" />
      <div v-if="items.length" class="card">
        <ul class="list">
          <li v-for="e in items" :key="e.id">
            <div class="row">
              <button type="button" class="open" @click="show(e.id)">
                <strong>{{ e.title }}</strong>
                <span class="muted">{{ [categoryLabel(t, e.category), e.minutes ? t("training.minutesShort", [e.minutes]) : "", e.department_name, e.active ? "" : t("training.inactive")].filter(Boolean).join(" · ") }}</span>
              </button>
              <button type="button" :aria-label="t('training.changeExercise', [e.title])" @click="change(e.id)">{{ t("common.change") }}</button>
            </div>
          </li>
        </ul>
      </div>
      <p v-if="!items.length" class="muted">{{ t("common.noHits") }}</p>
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
  gap: 8px;
  align-items: center;
  border-bottom: 1px solid var(--line);
  padding: 4px 0;
}
.open {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  flex: 1 1 auto;
  min-width: 0;
  white-space: normal;
  text-align: left;
  border: 0;
  background: none;
}
.open strong,
.open span {
  overflow-wrap: anywhere;
}
</style>
