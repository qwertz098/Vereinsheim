<script setup lang="ts">
// The kinds of qualifications: name, group (licence, youth leader card, first aid …), validity in years, hours of
// further training for a renewal, a coaching licence (shown with the coach payments). Used kinds are switched off,
// not deleted; "Add the usual kinds" adds the shipped ones that are missing.
import { nextTick, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import ListRow from "../../components/ListRow.vue";
import { useAction, vReveal } from "../../composables";
import { KINDS, coachingMark, type QualType } from "./types";

type Form = Omit<QualType, "id" | "used"> & { id?: number; used: number; validity: string; hours: string };
const { t } = useI18n();
const { error, busy, run } = useAction();
const items = ref<QualType[]>([]);
const form = ref<Form | null>(null);

const load = () =>
  run(async () => {
    items.value = (await api.get<{ items: QualType[] }>("/qualifications/types")).items;
  });
onMounted(load);

const fresh = (): Form => ({ name: "", kind: "licence", validity_years: null, renewal_hours: null, coaching: false, active: true, sort: 0, used: 0, validity: "", hours: "" });
const open = (x: QualType): void => {
  form.value = { ...x, validity: x.validity_years === null ? "" : String(x.validity_years), hours: x.renewal_hours === null ? "" : String(x.renewal_hours) };
};
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const body = { ...(f.id ? { id: f.id } : {}), name: f.name, kind: f.kind, coaching: f.coaching, active: f.active, sort: f.sort,
    validity_years: f.validity === "" ? null : Number(f.validity), renewal_hours: f.hours === "" ? null : Number(f.hours) };
  if ((await run(() => api.post("/qualifications/types", body))) !== undefined) {
    form.value = null;
    await load();
  }
}
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (id === undefined) return;
  if ((await run(() => api.del(`/qualifications/types/${id}`))) !== undefined) {
    form.value = null;
    await load();
  }
}
const complete = ref(false); // the usual kinds were asked for and are all there
watch([form, items], () => (complete.value = false)); // said once, about the list as it was then
const defaults = () =>
  run(async () => {
    const before = items.value.length;
    items.value = (await api.post<{ items: QualType[] }>("/qualifications/types/defaults", {})).items;
    await nextTick(); // after the watcher
    complete.value = items.value.length === before;
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="toolbar">
      <p class="muted">{{ t("qualifications.typesIntro") }}</p>
      <div v-if="!form" class="actions">
        <button type="button" :disabled="busy" @click="defaults">{{ t("qualifications.defaults") }}</button>
        <button type="button" class="primary" @click="form = fresh()">{{ t("qualifications.addType") }}</button>
      </div>
    </div>
    <p v-if="complete && !form" class="note" role="status">{{ t("qualifications.defaultsThere") }}</p>
    <form v-if="form" v-reveal="form" class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("qualifications.typeName") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label class="field">
          <span>{{ t("qualifications.kind") }}</span>
          <select v-model="form.kind"><option v-for="k in KINDS" :key="k" :value="k">{{ t(`qualifications.kinds.${k}`) }}</option></select>
        </label>
        <label class="field"><span>{{ t("qualifications.validityYears") }}</span><input v-model="form.validity" type="number" min="1" max="20" :placeholder="t('qualifications.unlimitedShort')" /></label>
        <label class="field"><span>{{ t("qualifications.renewalHours") }}</span><input v-model="form.hours" type="number" min="1" max="500" /></label>
        <label class="field"><span>{{ t("qualifications.sort") }}</span><input v-model.number="form.sort" type="number" /></label>
      </div>
      <label class="check"><input v-model="form.coaching" type="checkbox" /> {{ t("qualifications.coaching") }}</label>
      <label class="check"><input v-model="form.active" type="checkbox" /> {{ t("qualifications.active") }}</label>
      <p v-if="form.used" class="muted">{{ t("qualifications.usedNote", [form.used]) }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <DeleteButton v-if="form.id && !form.used" :label="t('qualifications.deleteType')" :question="t('qualifications.deleteTypeAsk')" :busy="busy" @confirm="remove" />
      </div>
    </form>
    <div v-if="items.length" class="card">
      <ul class="list">
        <li v-for="x in items" :key="x.id">
          <ListRow @click="open(x)">
            <strong>{{ x.name }}</strong>
            <span class="muted">
              {{ [t(`qualifications.kinds.${x.kind}`), x.validity_years ? t("qualifications.years", x.validity_years) : t("qualifications.unlimitedShort"), x.renewal_hours ? t("qualifications.hoursShort", [x.renewal_hours]) : "", coachingMark(x) ? t(`qualifications.${coachingMark(x)}`) : "", x.active ? "" : t("qualifications.inactive")].filter(Boolean).join(" · ") }}
            </span>
          </ListRow>
        </li>
      </ul>
    </div>
  </div>
</template>
