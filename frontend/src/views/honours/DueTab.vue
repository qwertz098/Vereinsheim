<script setup lang="ts">
// The year's anniversaries (every membership together) and, for the board, the round birthdays; honour from here.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { can } from "../../session";
import HonourForm from "./HonourForm.vue";
import type { Birthday, Due, HonourType, Prefill } from "./types";

const { t, locale } = useI18n();
const { error, run } = useAction();
const now = new Date().getFullYear();
const year = ref(now);
const due = ref<Due[]>([]);
const birthdays = ref<Birthday[]>([]);
const types = ref<HonourType[]>([]);
const prefill = ref<Prefill | null>(null);
const years = [now + 1, now, now - 1, now - 2];

async function load(): Promise<void> {
  const [d, ty, b] = await Promise.all([
    api.get<{ items: Due[] }>("/honours/due", { year: year.value }),
    api.get<{ items: HonourType[] }>("/honours/types"),
    can("honours.birthdays") ? api.get<{ items: Birthday[] }>("/honours/birthdays", { year: year.value }) : Promise.resolve({ items: [] }),
  ]);
  due.value = d.items;
  types.value = ty.items;
  birthdays.value = b.items;
}
onMounted(() => run(load));
watch(year, () => run(load));

function honour(d: Due): void {
  prefill.value = { member_id: d.member_id, name: d.name, occasion: "anniversary", years: d.years, type_id: d.suggested_type_id };
}
function honourBirthday(b: Birthday): void {
  prefill.value = { member_id: b.member_id, name: b.name, occasion: "birthday", years: b.age, type_id: null };
}
async function saved(): Promise<void> {
  prefill.value = null;
  await run(load);
}
const certificate = (id: number) => run(() => download(`/honours/${id}/certificate`));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <label class="field narrow">
      <span>{{ t("honours.year") }}</span>
      <select v-model.number="year">
        <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
      </select>
    </label>
    <HonourForm v-if="prefill" :types="types" :prefill="prefill" @saved="saved" @cancel="prefill = null" />
    <section class="card stack">
      <h2>{{ t("honours.due.title", [year]) }}</h2>
      <p class="muted small">{{ t("honours.due.intro") }}</p>
      <ul class="rows">
        <li v-for="d in due" :key="`${d.member_id}-${d.years}`">
          <div class="text">
            <strong class="wrap">{{ d.name }}</strong>
            <span class="muted small">{{ t("honours.due.years", [d.years, formatDay(d.day, locale)]) }} · {{ t("honours.due.since", [formatDay(d.joined_on, locale)]) }}</span>
            <span class="small">{{ d.may_publish ? t("honours.publishYes") : t("honours.publishNo") }}</span>
          </div>
          <div class="act">
            <template v-if="d.honour_id">
              <span class="pill">{{ d.honour_name }}</span>
              <button type="button" @click="certificate(d.honour_id)">{{ t("honours.certificate") }}</button>
            </template>
            <button v-else type="button" class="primary" :aria-label="t('honours.due.honourWho', [d.name])" @click="honour(d)">{{ t("honours.due.honour") }}</button>
          </div>
        </li>
        <li v-if="!due.length" class="muted">{{ t("honours.due.none") }}</li>
      </ul>
    </section>
    <section v-if="can('honours.birthdays')" class="card stack">
      <h2>{{ t("honours.birthdays.title", [year]) }}</h2>
      <p class="muted small">{{ t("honours.birthdays.intro") }}</p>
      <ul class="rows">
        <li v-for="b in birthdays" :key="b.member_id">
          <div class="text">
            <strong class="wrap">{{ b.name }}</strong>
            <span class="muted small">{{ t("honours.birthdays.age", [b.age, formatDay(b.day, locale)]) }}</span>
            <span class="small">{{ b.may_publish ? t("honours.publishYes") : t("honours.publishNo") }}</span>
          </div>
          <div class="act">
            <template v-if="b.honour_id">
              <span class="pill">{{ b.honour_name }}</span>
              <button type="button" @click="certificate(b.honour_id)">{{ t("honours.certificate") }}</button>
            </template>
            <button v-else type="button" :aria-label="t('honours.due.honourWho', [b.name])" @click="honourBirthday(b)">{{ t("honours.due.honour") }}</button>
          </div>
        </li>
        <li v-if="!birthdays.length" class="muted">{{ t("honours.birthdays.none") }}</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.narrow {
  max-width: 200px;
}
.rows {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 10px;
}
.rows li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
  border-top: 1px solid var(--line);
  padding-top: 10px;
}
.text {
  display: grid;
  gap: 2px;
  min-width: 0;
  flex: 1 1 14em;
}
.act {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.pill {
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--accent-soft);
  font-size: 0.85rem;
}
.wrap {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
