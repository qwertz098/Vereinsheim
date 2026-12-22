<script setup lang="ts">
// Settings of the petty cash: the categories of entries and for how many days an entry's text, category and receipt
// can still be changed. The currency is the club's.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { Category, PettyCashSettings } from "./types";

const { t } = useI18n();
const { error, busy, run } = useAction();
const saved = ref(false);
const settings = ref<PettyCashSettings | null>(null);
const lockDays = ref(7);
const categories = ref<Category[]>([]);
const fresh = ref<{ name: string; kind: Category["kind"] }>({ name: "", kind: "expense" });

async function load(): Promise<void> {
  const [s, c] = await Promise.all([
    api.get<PettyCashSettings>("/pettycash/settings"),
    api.get<{ items: Category[] }>("/pettycash/categories"),
  ]);
  settings.value = s;
  lockDays.value = s.lock_days;
  categories.value = c.items;
}
onMounted(() => run(load));

const saveDays = () =>
  run(async () => {
    settings.value = await api.patch<PettyCashSettings>("/pettycash/settings", { lock_days: lockDays.value });
    saved.value = true;
  });
const add = () =>
  run(async () => {
    await api.post("/pettycash/categories", { ...fresh.value, sort: categories.value.length });
    fresh.value = { name: "", kind: fresh.value.kind };
    await load();
  });
const update = (c: Category, change: Partial<Category>) =>
  run(async () => {
    await api.patch(`/pettycash/categories/${c.id}`, change);
    await load();
  });
const remove = (c: Category) =>
  run(async () => {
    await api.del(`/pettycash/categories/${c.id}`);
    await load();
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <form v-if="settings" class="card stack" @submit.prevent="saveDays">
      <h2>{{ t("pettycash.settings.rules") }}</h2>
      <label class="field days">
        <span>{{ t("pettycash.settings.lockDays") }}</span>
        <input v-model.number="lockDays" type="number" min="0" max="60" required @input="saved = false" />
      </label>
      <p class="muted small">{{ t("pettycash.settings.lockDaysHint") }}</p>
      <p class="muted small">{{ t("pettycash.settings.currency", [settings.currency]) }}</p>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
        <span v-if="saved" class="muted">{{ t("common.saved") }}</span>
      </div>
    </form>

    <section class="card stack">
      <h2>{{ t("pettycash.settings.categories") }}</h2>
      <p class="muted small">{{ t("pettycash.settings.categoriesHint") }}</p>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("pettycash.settings.name") }}</th>
            <th>{{ t("pettycash.settings.kind") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in categories" :key="c.id" :class="{ muted: !c.active }">
            <td :data-label="t('pettycash.settings.name')">
              <input :value="c.name" maxlength="200" :aria-label="t('pettycash.settings.name')" @change="update(c, { name: ($event.target as HTMLInputElement).value })" />
            </td>
            <td :data-label="t('pettycash.settings.kind')">
              <select :value="c.kind" :aria-label="t('pettycash.settings.kind')" @change="update(c, { kind: ($event.target as HTMLSelectElement).value as Category['kind'] })">
                <option value="expense">{{ t("pettycash.settings.kinds.expense") }}</option>
                <option value="income">{{ t("pettycash.settings.kinds.income") }}</option>
                <option value="both">{{ t("pettycash.settings.kinds.both") }}</option>
              </select>
            </td>
            <td>
              <div class="row-actions">
                <label class="check"><input type="checkbox" :checked="c.active" @change="update(c, { active: ($event.target as HTMLInputElement).checked })" /> {{ t("pettycash.settings.active") }}</label>
                <DeleteButton v-if="!c.used" class="last" :label="t('common.delete')" :question="t('pettycash.settings.deleteConfirm', [c.name])" :busy="busy" @confirm="remove(c)" />
                <span v-else class="muted small last">{{ t("pettycash.settings.used", c.used) }}</span>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <form class="fields add" @submit.prevent="add">
        <label class="field"><span>{{ t("pettycash.settings.newCategory") }}</span><input v-model="fresh.name" maxlength="200" required /></label>
        <label class="field">
          <span>{{ t("pettycash.settings.kind") }}</span>
          <select v-model="fresh.kind">
            <option value="expense">{{ t("pettycash.settings.kinds.expense") }}</option>
            <option value="income">{{ t("pettycash.settings.kinds.income") }}</option>
            <option value="both">{{ t("pettycash.settings.kinds.both") }}</option>
          </select>
        </label>
        <button class="primary" type="submit" :disabled="busy || !fresh.name.trim()">{{ t("common.add") }}</button>
      </form>
    </section>

    <p class="muted small">{{ t("pettycash.retention") }}</p>
  </div>
</template>

<style scoped>
.days {
  max-width: 220px;
}
.small {
  font-size: 0.88rem;
}
.last {
  min-width: 7.5em;
  text-align: right;
}
@media (max-width: 719px) {
  .last {
    text-align: left;
  }
}
.add {
  align-items: end;
}
</style>
