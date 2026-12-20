<script setup lang="ts">
// Fee categories and rates. A rate holds from its start date until a newer one of the same kind.
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { euros, fromCents, toCents } from "../../money";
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
  kind: "person" | "family";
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
const blankCategory = { name: "", age_from: "", age_to: "" };
const cat = reactive({ ...blankCategory });
const blankRate = () => ({ id: null as number | null, kind: "person" as "person" | "family", department_id: "", category_id: "", amount: "", valid_from: todayIso() });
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
  const [c, r, s] = await Promise.all([
    api.get<{ items: Category[] }>("/fees/categories"),
    api.get<{ items: Rate[] }>("/fees/rates"),
    api.get<Structure>("/departments"),
  ]);
  categories.value = c.items;
  rates.value = r.items;
  structure.value = s;
}

const act = (work: () => Promise<unknown>) =>
  run(async () => {
    await work();
    await load();
  });

const addCategory = () =>
  act(async () => {
    await api.post("/fees/categories", {
      name: cat.name,
      age_from: cat.age_from === "" ? null : Number(cat.age_from),
      age_to: cat.age_to === "" ? null : Number(cat.age_to),
    });
    Object.assign(cat, blankCategory);
  });

const removeCategory = (c: Category) =>
  act(async () => {
    if (confirm(t("fees.rates.confirmDeleteCategory", [c.name]))) await api.del(`/fees/categories/${c.id}`);
  });

function editRate(r: Rate): void {
  Object.assign(rate, {
    id: r.id,
    kind: r.kind,
    department_id: r.department_id === null ? "" : String(r.department_id),
    category_id: r.category_id === null ? "" : String(r.category_id),
    amount: fromCents(r.amount_cents),
    valid_from: r.valid_from,
  });
}

async function saveRate(): Promise<void> {
  const cents = toCents(rate.amount);
  amountWrong.value = cents === null;
  if (cents === null) return;
  const body = {
    kind: rate.kind,
    department_id: rate.department_id ? Number(rate.department_id) : null,
    category_id: rate.kind === "person" && rate.category_id ? Number(rate.category_id) : null,
    amount_cents: cents,
    valid_from: rate.valid_from,
  };
  await act(() => (rate.id === null ? api.post("/fees/rates", body) : api.put(`/fees/rates/${rate.id}`, body)));
  if (!error.value) Object.assign(rate, blankRate());
}

const removeRate = (r: Rate) =>
  act(async () => {
    if (confirm(t("fees.rates.confirmDeleteRate"))) await api.del(`/fees/rates/${r.id}`);
  });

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
            <td :data-label="t('fees.rates.amount')" class="num">{{ euros(r.amount_cents, locale) }}</td>
            <td :data-label="t('fees.rates.from')" class="num">
              {{ formatDay(r.valid_from, locale) }}
              <span v-if="current.has(r.id)" class="tag">{{ t("fees.rates.inForce") }}</span>
            </td>
            <td class="row-actions">
              <button type="button" @click="editRate(r)">{{ t("common.edit") }}</button>
              <button type="button" class="danger" @click="removeRate(r)">{{ t("common.delete") }}</button>
            </td>
          </tr>
        </tbody>
      </table>
      <form class="stack" @submit.prevent="saveRate">
        <h3>{{ rate.id === null ? t("fees.rates.add") : t("fees.rates.edit") }}</h3>
        <div class="fields">
          <label class="field">
            <span>{{ t("fees.rates.kind") }}</span>
            <select v-model="rate.kind">
              <option value="person">{{ t("fees.rates.kinds.person") }}</option>
              <option value="family">{{ t("fees.rates.kinds.family") }}</option>
            </select>
          </label>
          <label v-if="structure?.items.length" class="field">
            <span>{{ t("structure.department") }}</span>
            <select v-model="rate.department_id">
              <option value="">{{ t("fees.rates.base") }}</option>
              <option v-for="d in structure.items" :key="d.id" :value="String(d.id)">{{ d.name }}</option>
            </select>
          </label>
          <label v-if="rate.kind === 'person'" class="field">
            <span>{{ t("fees.rates.category") }}</span>
            <select v-model="rate.category_id">
              <option value="">{{ t("fees.rates.standard") }}</option>
              <option v-for="c in categories" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
            </select>
          </label>
          <label class="field">
            <span>{{ t("fees.rates.amountPerPeriod") }}</span>
            <input v-model="rate.amount" inputmode="decimal" required placeholder="60,00" />
          </label>
          <label class="field"><span>{{ t("fees.rates.from") }}</span><input v-model="rate.valid_from" type="date" required /></label>
        </div>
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
          <button type="button" class="danger" @click="removeCategory(c)">{{ t("common.delete") }}</button>
        </li>
      </ul>
      <form class="fields" @submit.prevent="addCategory">
        <label class="field"><span>{{ t("members.name") }}</span><input v-model="cat.name" required maxlength="200" :placeholder="t('fees.rates.categoryExample')" /></label>
        <label class="field"><span>{{ t("fees.rates.ageFrom") }}</span><input v-model="cat.age_from" type="number" min="0" max="120" /></label>
        <label class="field"><span>{{ t("fees.rates.ageTo") }}</span><input v-model="cat.age_to" type="number" min="0" max="120" /></label>
        <div class="actions"><button type="submit">{{ t("common.add") }}</button></div>
      </form>
    </section>
  </div>
</template>

<style scoped>
h3 {
  font-size: 1rem;
  margin: 16px 0 0;
}
.row-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
}
.tag {
  margin-left: 6px;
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
  gap: 12px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.categories li .muted {
  flex: 1;
}
</style>
