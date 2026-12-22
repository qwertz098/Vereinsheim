<script setup lang="ts">
// Donors: members who gave (name and address come from the member list) and external donors with the least data a
// receipt needs. A donor with donations or receipts is kept as a record; others can be removed.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { money } from "../../money";
import ConfirmBox from "../../components/ConfirmBox.vue";
import type { Donor } from "./types";

type Form = { id?: number; name: string; street: string; postcode: string; city: string; country: string; note: string };
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const items = ref<Donor[]>([]);
const q = ref("");
const form = ref<Form | null>(null);
const asking = ref(false); // asked whether the donor in the form is removed
const fold = (s: string) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const shown = computed(() => {
  const words = fold(q.value).split(/\s+/).filter(Boolean);
  return items.value.filter((d) => words.every((w) => fold(`${d.name} ${d.member_no} ${d.city}`).includes(w)));
});

const load = () =>
  run(async () => {
    items.value = (await api.get<{ items: Donor[] }>("/donations/donors")).items;
  });
onMounted(load);

const fresh = (): Form => ({ name: "", street: "", postcode: "", city: "", country: "", note: "" });
function edit(d: Donor): void {
  if (!d.external || d.anonymised) return;
  asking.value = false;
  form.value = { id: d.id, name: d.name, street: d.street, postcode: d.postcode, city: d.city, country: d.country, note: d.note };
}
async function save(): Promise<void> {
  const f = form.value;
  if (!f) return;
  const { id, ...body } = f;
  const done = await run(() => (id ? api.patch(`/donations/donors/${id}`, body) : api.post("/donations/donors", body)));
  if (done !== undefined) {
    form.value = null;
    await load();
  }
}
async function remove(): Promise<void> {
  const id = form.value?.id;
  if (!id) return;
  asking.value = false;
  if ((await run(() => api.del(`/donations/donors/${id}`))) !== undefined) {
    form.value = null;
    await load();
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("donations.donors.intro") }}</p>
    <div v-if="!form" class="actions">
      <input v-model="q" type="search" :placeholder="t('donations.donors.search')" :aria-label="t('donations.donors.search')" />
      <button type="button" class="primary" @click="form = fresh()">{{ t("donations.donors.add") }}</button>
    </div>
    <form v-if="form" v-reveal="form.id" class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("donations.donors.name") }}</span><input v-model="form.name" required maxlength="200" /></label>
        <label class="field"><span>{{ t("donations.settings.street") }}</span><input v-model="form.street" maxlength="200" /></label>
        <label class="field"><span>{{ t("donations.settings.postcode") }}</span><input v-model="form.postcode" maxlength="20" /></label>
        <label class="field"><span>{{ t("donations.settings.city") }}</span><input v-model="form.city" maxlength="200" /></label>
        <label class="field"><span>{{ t("donations.donors.country") }}</span><input v-model="form.country" maxlength="60" /></label>
      </div>
      <label class="field"><span>{{ t("donations.note") }}</span><input v-model="form.note" maxlength="500" /></label>
      <p class="muted small">{{ t("donations.donors.minimal") }}</p>
      <ConfirmBox v-if="asking" :text="t('donations.donors.confirmDelete', [form.name])" :yes="t('donations.donors.deleteNow')" danger :busy="busy" @yes="remove" @no="asking = false" />
      <div v-else class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button type="button" @click="form = null">{{ t("common.cancel") }}</button>
        <button v-if="form.id" type="button" class="danger" :disabled="busy" @click="asking = true">{{ t("donations.donors.delete") }}</button>
      </div>
    </form>
    <section v-if="shown.length" class="card">
      <ul class="list">
        <li v-for="d in shown" :key="d.id">
          <RouterLink v-if="d.member_id" class="row" :to="{ name: 'member', params: { id: d.member_id } }">
            <strong>{{ d.name }}</strong>
            <span class="muted small">{{ [t("donations.donors.member", [d.member_no]), d.archived ? t("donations.donors.archived") : "", t("donations.donors.count", [d.donations, money(d.total, locale)], d.donations), d.open ? t("donations.donors.open", [d.open]) : ""].filter(Boolean).join(" · ") }}</span>
          </RouterLink>
          <button v-else type="button" class="row" :disabled="d.anonymised" @click="edit(d)">
            <strong>{{ d.name || t("donations.donors.anonymised") }}</strong>
            <span class="muted small">{{ [d.forgotten ? t("donations.donors.forgotten") : t("donations.donors.external"), d.address.join(", "), t("donations.donors.count", [d.donations, money(d.total, locale)], d.donations), d.open ? t("donations.donors.open", [d.open]) : ""].filter(Boolean).join(" · ") }}</span>
          </button>
        </li>
      </ul>
    </section>
    <p v-if="!shown.length" class="muted">{{ t("donations.donors.none") }}</p>
  </div>
</template>

<style scoped>
.list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row strong,
.row span {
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
  color: inherit;
  text-decoration: none;
}
.list > li:last-child .row {
  border-bottom: 0;
}
.actions input {
  flex: 1 1 200px;
  width: auto;
  max-width: 420px;
}
.small {
  font-size: 0.88rem;
}
</style>
