<script setup lang="ts">
// Honours given in a year (or all), with certificates and the list for the general assembly; honour anybody here.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import HonourForm from "./HonourForm.vue";
import type { Honour, HonourType } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const now = new Date().getFullYear();
const year = ref<number | null>(now);
const items = ref<Honour[]>([]);
const types = ref<HonourType[]>([]);
const adding = ref(false);
const removing = ref<number | null>(null);
const years = [now, now - 1, now - 2, now - 3];

async function load(): Promise<void> {
  const [h, ty] = await Promise.all([
    api.get<{ items: Honour[] }>("/honours", year.value ? { year: year.value } : undefined),
    api.get<{ items: HonourType[] }>("/honours/types"),
  ]);
  items.value = h.items;
  types.value = ty.items;
}
onMounted(() => run(load));
watch(year, () => run(load));
const occasion = (h: Honour) => (h.occasion === "other" ? t("honours.occasions.other") : t(`honours.occasionYears.${h.occasion}`, [h.years ?? ""]));
const certificate = (h: Honour) => run(() => download(`/honours/${h.id}/certificate`));
const assembly = (format: string) => run(() => download("/honours/assembly", { year: year.value ?? now, format }));
const remove = (h: Honour) =>
  run(async () => {
    await api.del(`/honours/${h.id}`);
    removing.value = null;
    await load();
  });
async function saved(): Promise<void> {
  adding.value = false;
  await run(load);
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="bar">
      <label class="field narrow">
        <span>{{ t("honours.year") }}</span>
        <select v-model="year">
          <option :value="null">{{ t("honours.given.all") }}</option>
          <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
      <div class="actions">
        <button type="button" class="primary" @click="adding = true">{{ t("honours.given.add") }}</button>
        <button type="button" :disabled="busy" @click="assembly('pdf')">{{ t("honours.given.assembly") }}</button>
        <button type="button" :disabled="busy" @click="assembly('xlsx')">Excel</button>
      </div>
    </div>
    <HonourForm v-if="adding" :types="types" :prefill="null" @saved="saved" @cancel="adding = false" />
    <section class="card">
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("honours.given.name") }}</th>
            <th>{{ t("honours.given.honour") }}</th>
            <th>{{ t("honours.given.occasion") }}</th>
            <th>{{ t("honours.given.day") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="h in items" :key="h.id">
            <td class="wrap">{{ h.name }}<span v-if="h.reason" class="muted small"> · {{ h.reason }}</span></td>
            <td :data-label="t('honours.given.honour')" class="wrap">{{ h.type_name }}</td>
            <td :data-label="t('honours.given.occasion')">{{ occasion(h) }}</td>
            <td :data-label="t('honours.given.day')">{{ formatDay(h.honoured_on, locale) }}</td>
            <td>
              <div class="row-actions">
                <button type="button" @click="certificate(h)">{{ t("honours.certificate") }}</button>
                <button v-if="removing !== h.id" type="button" class="danger" @click="removing = h.id">{{ t("common.delete") }}</button>
                <button v-else type="button" class="primary danger" :disabled="busy" @click="remove(h)">{{ t("honours.given.deleteConfirm") }}</button>
              </div>
            </td>
          </tr>
          <tr v-if="!items.length">
            <td colspan="5" class="muted">{{ t("honours.given.none") }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
  justify-content: space-between;
}
.narrow {
  max-width: 200px;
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
