<script setup lang="ts">
// Disciplines: what is measured and which way is better; used ones keep how they measure and are switched off
// instead of deleted.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import type { Discipline, Measure } from "./types";
import { MEASURES } from "./types";

type Form = Omit<Discipline, "id" | "used" | "department_id"> & { id?: number; used: number };
const { t } = useI18n();
const { error, busy, run } = useAction();
const items = ref<Discipline[]>([]);
const form = ref<Form | null>(null);

const load = () =>
  run(async () => {
    items.value = (await api.get<{ items: Discipline[] }>("/competitions/disciplines")).items;
  });
onMounted(load);

const fresh = (): Form => ({ name: "", measure: "time", unit: "", decimals: 2, better: "lower", allow_negative: false, team: false, active: true, sort: 0, used: 0 });
function measureChanged(m: Measure): void {
  if (!form.value) return;
  form.value.better = m === "time" ? "lower" : "higher";
  if (m === "distance" && !form.value.unit) form.value.unit = "m";
}
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const { used, ...body } = f;
  void used;
  if ((await run(() => api.post("/competitions/disciplines", body))) !== undefined) {
    form.value = null;
    await load();
  }
}
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (id === undefined) return;
  if ((await run(() => api.del(`/competitions/disciplines/${id}`))) !== undefined) {
    form.value = null;
    await load();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("competitions.disciplinesIntro") }}</p>
    <div v-if="!form" class="actions"><button type="button" class="primary" @click="form = fresh()">{{ t("competitions.addDiscipline") }}</button></div>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("competitions.name") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("competitions.measure") }}</span>
          <select v-model="form.measure" :disabled="form.used > 0" @change="measureChanged(form.measure)">
            <option v-for="m in MEASURES" :key="m" :value="m">{{ t(`competitions.measures.${m}`) }}</option>
          </select>
        </label>
        <label v-if="form.measure !== 'time' && form.measure !== 'place'" class="field"><span>{{ t("competitions.unit") }}</span><input v-model="form.unit" maxlength="20" /></label>
        <label v-if="form.measure !== 'place'" class="field">
          <span>{{ t("competitions.decimals") }}</span>
          <select v-model.number="form.decimals" :disabled="form.used > 0"><option v-for="n in [0, 1, 2, 3]" :key="n" :value="n">{{ n }}</option></select>
        </label>
        <label v-if="form.measure !== 'place'" class="field">
          <span>{{ t("competitions.better") }}</span>
          <select v-model="form.better" :disabled="form.used > 0">
            <option value="lower">{{ t("competitions.lowerBetter") }}</option>
            <option value="higher">{{ t("competitions.higherBetter") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("competitions.sort") }}</span><input v-model.number="form.sort" type="number" /></label>
      </div>
      <label v-if="form.measure === 'points' || form.measure === 'number'" class="check"><input v-model="form.allow_negative" type="checkbox" :disabled="form.used > 0" /> {{ t("competitions.allowNegative") }}</label>
      <label class="check"><input v-model="form.team" type="checkbox" :disabled="form.used > 0" /> {{ t("competitions.teamDiscipline") }}</label>
      <label class="check"><input v-model="form.active" type="checkbox" /> {{ t("competitions.active") }}</label>
      <p v-if="form.used" class="muted">{{ t("competitions.usedNote", [form.used]) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton :key="form.id" v-if="form.id && !form.used" :label="t('competitions.deleteDiscipline')" :question="t('competitions.deleteDisciplineSure')" :busy="busy" @confirm="remove" />
      </div>
    </form>
    <div v-if="items.length" class="card">
      <ul class="list">
        <li v-for="d in items" :key="d.id">
          <button type="button" class="row" @click="form = { ...d }">
            <strong>{{ d.name }}</strong>
            <span class="muted">
              {{ [t(`competitions.measures.${d.measure}`), d.unit, d.measure === "place" ? "" : t(d.better === "lower" ? "competitions.lowerBetter" : "competitions.higherBetter"), d.team ? t("competitions.team") : "", d.active ? "" : t("competitions.inactive")].filter(Boolean).join(" · ") }}
            </span>
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row strong {
  overflow-wrap: anywhere;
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
</style>
