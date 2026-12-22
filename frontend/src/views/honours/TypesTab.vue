<script setup lang="ts">
// Kinds of honours: pins for so many years, honorary membership (which may exempt from fees), others.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { HonourType } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const items = ref<HonourType[]>([]);
const blank = () => ({ id: 0, name: "", kind: "pin" as HonourType["kind"], years: "" as number | "", fee_exempt: false, active: true, sort: 0 });
const form = ref(blank());

async function load(): Promise<void> {
  items.value = (await api.get<{ items: HonourType[] }>("/honours/types")).items;
}
onMounted(() => run(load));
function edit(x: HonourType): void {
  form.value = { id: x.id, name: x.name, kind: x.kind, years: x.years ?? "", fee_exempt: x.fee_exempt, active: x.active, sort: x.sort };
}
const save = () =>
  run(async () => {
    const f = form.value;
    const body = { name: f.name, kind: f.kind, years: f.years === "" ? null : f.years, fee_exempt: f.fee_exempt, active: f.active, sort: f.sort };
    if (f.id) await api.patch(`/honours/types/${f.id}`, body);
    else await api.post("/honours/types", body);
    form.value = blank();
    await load();
  });
const remove = (x: HonourType) =>
  run(async () => {
    await api.del(`/honours/types/${x.id}`);
    await load();
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section class="card">
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("honours.types.name") }}</th>
            <th>{{ t("honours.types.kind") }}</th>
            <th>{{ t("honours.types.years") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="x in items" :key="x.id" :class="{ muted: !x.active }">
            <td class="wrap">{{ x.name }}<span v-if="!x.active" class="small"> ({{ t("honours.types.off") }})</span></td>
            <td :data-label="t('honours.types.kind')">{{ t(`honours.kinds.${x.kind}`) }}<template v-if="x.fee_exempt"> · {{ t("honours.types.exempt") }}</template></td>
            <td :data-label="t('honours.types.years')">{{ x.years ?? "–" }}</td>
            <td>
              <div class="row-actions">
                <button type="button" @click="edit(x)">{{ t("common.edit") }}</button>
                <DeleteButton v-if="!x.used" :label="t('common.delete')" :question="t('honours.types.deleteQuestion', [x.name])" :busy="busy" @confirm="remove(x)" />
              </div>
            </td>
          </tr>
          <tr v-if="!items.length">
            <td colspan="4" class="muted">{{ t("honours.types.none") }}</td>
          </tr>
        </tbody>
      </table>
    </section>
    <form class="card stack" @submit.prevent="save">
      <h2>{{ form.id ? t("honours.types.change") : t("honours.types.add") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("honours.types.name") }}</span><input v-model="form.name" maxlength="80" required /></label>
        <label class="field">
          <span>{{ t("honours.types.kind") }}</span>
          <select v-model="form.kind">
            <option v-for="k in ['pin', 'honorary', 'other']" :key="k" :value="k">{{ t(`honours.kinds.${k}`) }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("honours.types.years") }}</span><input v-model.number="form.years" type="number" min="1" max="100" /></label>
        <label class="field"><span>{{ t("honours.types.sort") }}</span><input v-model.number="form.sort" type="number" min="0" max="1000" /></label>
      </div>
      <p class="muted small">{{ t("honours.types.yearsHint") }}</p>
      <label class="check"><input v-model="form.fee_exempt" type="checkbox" /> {{ t("honours.types.feeExempt") }}</label>
      <label class="check"><input v-model="form.active" type="checkbox" /> {{ t("honours.types.active") }}</label>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
        <button v-if="form.id" type="button" @click="form = blank()">{{ t("common.cancel") }}</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
label.check {
  display: flex;
}
.wrap {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}
</style>
