<script setup lang="ts">
// Fee categories and rates. A rate holds from its start date until a newer one of the same kind; a fee run uses the
// rates in force on the first day of its period, so new rates start with a period.
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money, toMinor } from "../../money";
import { look } from "../../theme";
import type { Structure } from "../../types";

interface Category {
  id: number;
  name: string;
  age_from: number | null;
  age_to: number | null;
  sort: number;
}
interface Rate {
  id: number;
  kind: "person" | "family" | "admission";
  department_id: number | null;
  category_id: number | null;
  amount_cents: number;
  valid_from: string;
}

const { t, locale } = useI18n();
const categories = ref<Category[]>([]);
const rates = ref<Rate[]>([]);
const structure = ref<Structure | null>(null);
const { error, busy, run } = useAction();
const blankCategory = () => ({ id: null as number | null, name: "", age_from: "", age_to: "", sort: 0 });
const cat = reactive(blankCategory());
const period = ref({ period_months: 6, year_start_month: 1 });
// The first day of the period that contains today (the default start of a new rate).
const periodStart = computed(() => {
  const [y, m] = todayIso().split("-").map(Number) as [number, number];
  const { period_months: months, year_start_month: first } = period.value;
  const index = y * 12 + m - 1;
  const start = index - ((((index - (first - 1)) % months) + months) % months);
  return `${Math.floor(start / 12)}-${String((start % 12) + 1).padStart(2, "0")}-01`;
});
const blankRate = () => ({ id: null as number | null, kind: "person" as Rate["kind"], department_id: "", category_id: "", amount: "", valid_from: periodStart.value });
const rate = reactive(blankRate());
const amountWrong = ref(false);

const departmentName = (id: number | null) => (id === null ? t("fees.rates.base") : structure.value?.items.find((d) => d.id === id)?.name ?? "?");
const categoryName = (id: number | null) => (id === null ? t("fees.rates.standard") : categories.value.find((c) => c.id === id)?.name ?? "?");
// Rates in force today are marked; older ones stay listed for history.
const current = computed(() => {
  const today = todayIso();
  const best = new Map<string, Rate>();
  for (const r of rates.value) {
    const key = `${r.kind}|${r.department_id}|${r.category_id}`;
    const held = best.get(key);
    if (r.valid_from <= today && (!held || r.valid_from > held.valid_from)) best.set(key, r);
  }
  return new Set([...best.values()].map((r) => r.id));
});

async function load(): Promise<void> {
  const [c, r, s, f] = await Promise.all([
    api.get<{ items: Category[] }>("/fees/categories"),
    api.get<{ items: Rate[] }>("/fees/rates"),
    api.get<Structure>("/departments"),
    api.get<{ period_months: number; year_start_month: number }>("/fees/settings"),
  ]);
  categories.value = c.items;
  rates.value = r.items;
  structure.value = s;
  const fresh = rate.id === null && rate.valid_from === periodStart.value;
  period.value = f;
  if (fresh) rate.valid_from = periodStart.value;
}

const act = (work: () => Promise<unknown>) =>
  run(async () => {
    await work();
    await load();
  });

async function saveCategory(): Promise<void> {
  const body = {
    name: cat.name,
    age_from: cat.age_from === "" ? null : Number(cat.age_from),
    age_to: cat.age_to === "" ? null : Number(cat.age_to),
    sort: cat.sort,
  };
  await act(() => (cat.id === null ? api.post("/fees/categories", body) : api.put(`/fees/categories/${cat.id}`, body)));
  if (!error.value) Object.assign(cat, blankCategory());
}

function editCategory(c: Category): void {
  Object.assign(cat, { id: c.id, name: c.name, age_from: c.age_from ?? "", age_to: c.age_to ?? "", sort: c.sort });
}

const removeCategory = (c: Category) =>
  act(() => api.del(`/fees/categories/${c.id}`));

function editRate(r: Rate): void {
  Object.assign(rate, {
    id: r.id,
    kind: r.kind,
    department_id: r.department_id === null ? "" : String(r.department_id),
    category_id: r.category_id === null ? "" : String(r.category_id),
    amount: fromMinor(r.amount_cents),
    valid_from: r.valid_from,
  });
}

async function saveRate(): Promise<void> {
  const cents = toMinor(rate.amount);
  amountWrong.value = cents === null;
  if (cents === null) return;
  const body = {
    kind: rate.kind,
    department_id: rate.department_id ? Number(rate.department_id) : null,
    category_id: rate.kind !== "family" && rate.category_id ? Number(rate.category_id) : null,
    amount_cents: cents,
    valid_from: rate.valid_from,
  };
  await act(() => (rate.id === null ? api.post("/fees/rates", body) : api.put(`/fees/rates/${rate.id}`, body)));
  if (!error.value) Object.assign(rate, blankRate());
}

const removeRate = (r: Rate) =>
  act(() => api.del(`/fees/rates/${r.id}`));

onMounted(() => run(load));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section class="card stack">
      <h2>{{ t("fees.rates.title") }}</h2>
      <p class="muted">{{ t("fees.rates.intro") }}</p>
      <p v-if="!rates.length" class="muted">{{ t("fees.rates.none") }}</p>
      <table v-else class="list">
        <thead>
          <tr>
            <th>{{ t("fees.rates.kind") }}</th>
            <th>{{ t("structure.department") }}</th>
            <th>{{ t("fees.rates.category") }}</th>
            <th>{{ t("fees.rates.amount") }}</th>
            <th>{{ t("fees.rates.from") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rates" :key="r.id" :class="{ muted: !current.has(r.id) }">
            <td :data-label="t('fees.rates.kind')">{{ t(`fees.rates.kinds.${r.kind}`) }}</td>
            <td :data-label="t('structure.department')">{{ departmentName(r.department_id) }}</td>
            <td :data-label="t('fees.rates.category')">{{ r.kind === "family" ? "–" : categoryName(r.category_id) }}</td>
            <td :data-label="t('fees.rates.amount')" class="num">{{ money(r.amount_cents, locale) }}</td>
            <td :data-label="t('fees.rates.from')" class="num">
              {{ formatDay(r.valid_from, locale) }}
              <span v-if="current.has(r.id)" class="tag">{{ t("fees.rates.inForce") }}</span>
            </td>
            <td>
              <div class="row-actions">
                <button type="button" @click="editRate(r)">{{ t("common.edit") }}</button>
                <DeleteButton :label="t('common.delete')" :question="t('fees.rates.confirmDeleteRate')" :busy="busy" @confirm="removeRate(r)" />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <form v-reveal.edit="rate.id" class="stack" @submit.prevent="saveRate">
        <h3>{{ rate.id === null ? t("fees.rates.add") : t("fees.rates.edit") }}</h3>
        <div class="fields">
          <label class="field">
            <span>{{ t("fees.rates.kind") }}</span>
            <select v-model="rate.kind">
              <option value="person">{{ t("fees.rates.kinds.person") }}</option>
              <option value="family">{{ t("fees.rates.kinds.family") }}</option>
              <option value="admission">{{ t("fees.rates.kinds.admission") }}</option>
            </select>
          </label>
          <label v-if="structure?.items.length" class="field">
            <span>{{ t("structure.department") }}</span>
            <select v-model="rate.department_id">
              <option value="">{{ t("fees.rates.base") }}</option>
              <option v-for="d in structure.items" :key="d.id" :value="String(d.id)">{{ d.name }}</option>
            </select>
          </label>
          <label v-if="rate.kind !== 'family'" class="field">
            <span>{{ t("fees.rates.category") }}</span>
            <select v-model="rate.category_id">
              <option value="">{{ t("fees.rates.standard") }}</option>
              <option v-for="c in categories" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
            </select>
          </label>
          <label class="field">
            <span>{{ t(rate.kind === "admission" ? "fees.rates.amountOnce" : "fees.rates.amountPerPeriod", { currency: look.currency }) }}</span>
            <input v-model="rate.amount" inputmode="decimal" required :placeholder="fromMinor(6000 * 10 ** look.minor_units / 100)" />
          </label>
          <label class="field"><span>{{ t("fees.rates.from") }}</span><input v-model="rate.valid_from" type="date" required /></label>
        </div>
        <p class="muted small">{{ t("fees.rates.fromHint") }}</p>
        <p v-if="amountWrong" class="note error" role="alert">{{ t("fees.rates.amountWrong") }}</p>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button v-if="rate.id !== null" type="button" @click="Object.assign(rate, blankRate())">{{ t("common.cancel") }}</button>
        </div>
      </form>
    </section>

    <section class="card stack">
      <h2>{{ t("fees.rates.categories") }}</h2>
      <p class="muted">{{ t("fees.rates.categoriesIntro") }}</p>
      <ul class="categories">
        <li v-for="c in categories" :key="c.id">
          <strong>{{ c.name }}</strong>
          <span class="muted">
            {{ c.age_from === null && c.age_to === null ? t("fees.rates.byHand") : t("fees.rates.ages", [c.age_from ?? 0, c.age_to ?? "∞"]) }}
          </span>
          <span class="row-actions">
            <button type="button" @click="editCategory(c)">{{ t("common.edit") }}</button>
            <DeleteButton :label="t('common.delete')" :question="t('fees.rates.confirmDeleteCategory', [c.name])" :busy="busy" @confirm="removeCategory(c)" />
          </span>
        </li>
      </ul>
      <form v-reveal.edit="cat.id" @submit.prevent="saveCategory">
        <h3>{{ cat.id === null ? t("fees.rates.addCategory") : t("fees.rates.editCategory") }}</h3>
        <div class="fields">
          <label class="field"><span>{{ t("members.name") }}</span><input v-model="cat.name" required maxlength="200" :placeholder="t('fees.rates.categoryExample')" /></label>
          <label class="field"><span>{{ t("fees.rates.ageFrom") }}</span><input v-model="cat.age_from" type="number" min="0" max="120" /></label>
          <label class="field"><span>{{ t("fees.rates.ageTo") }}</span><input v-model="cat.age_to" type="number" min="0" max="120" /></label>
          <label class="field"><span>{{ t("fees.rates.sort") }}</span><input v-model.number="cat.sort" type="number" /></label>
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ cat.id === null ? t("common.add") : t("common.save") }}</button>
            <button v-if="cat.id !== null" type="button" @click="Object.assign(cat, blankCategory())">{{ t("common.cancel") }}</button>
          </div>
        </div>
      </form>
    </section>
  </div>
</template>

<style scoped>
h3 {
  font-size: 1rem;
  margin: 16px 0 8px;
}
.tag {
  margin-left: 6px;
  white-space: nowrap;
  font-size: 0.75rem;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--accent-soft);
}
.categories {
  list-style: none;
  padding: 0;
  margin: 0;
}
.categories li {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.categories li .muted {
  flex: 1;
}
</style>
