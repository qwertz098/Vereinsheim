<script setup lang="ts">
// The yearly allowances: their amounts per year (shipped defaults for euro clubs, changeable), and per person the
// allowance that applies, what final runs paid, what drafts plan and what is left; the declaration of the year that
// the person claims the allowance nowhere else (a date, optionally the signed paper as photo or PDF).
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { fromMinor, money, toMinor } from "../../money";
import type { AllowanceRow, Person } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const year = ref(Number(todayIso().slice(0, 4)));
const people = ref<Person[]>([]);
const warnAt = ref(90);
const table = ref<AllowanceRow[]>([]);
const editing = ref<{ year: number; kind: "uel" | "ehrenamt"; amount: string } | null>(null);
const declaring = ref<{ member_id: number; declared_on: string; note: string; file: string; file_name: string } | null>(null);
const years = computed(() => table.value.map((r) => r.year));
const m = (v: number | null) => (v === null ? "–" : money(v, locale.value));

async function load(): Promise<void> {
  const [p, a] = await Promise.all([
    api.get<{ items: Person[]; warn_percent: number }>("/coachpay/people", { year: year.value }),
    api.get<{ items: AllowanceRow[] }>("/coachpay/allowances"),
  ]);
  people.value = p.items;
  warnAt.value = p.warn_percent;
  table.value = a.items;
}
onMounted(() => run(load));
watch(year, () => run(load));

const setAllowance = (p: Person, allowance: string) =>
  run(async () => {
    await api.patch(`/coachpay/people/${p.member_id}`, { allowance });
    await load();
  });
const saveAmount = (reset = false) =>
  run(async () => {
    const e = editing.value;
    if (!e) return;
    await api.put("/coachpay/allowances", { year: e.year, kind: e.kind, amount: reset ? null : toMinor(e.amount) });
    editing.value = null;
    await load();
  });
function readFile(event: Event): void {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file || !declaring.value) return;
  const reader = new FileReader();
  reader.addEventListener(
    "load",
    () => {
      if (declaring.value) {
        declaring.value.file = String(reader.result);
        declaring.value.file_name = file.name;
      }
    },
    { once: true },
  );
  reader.readAsDataURL(file);
}
const declare = () =>
  run(async () => {
    const d = declaring.value;
    if (!d) return;
    await api.post("/coachpay/declarations", {
      member_id: d.member_id,
      year: year.value,
      declared_on: d.declared_on,
      note: d.note,
      ...(d.file ? { file: d.file, file_name: d.file_name } : {}),
    });
    declaring.value = null;
    await load();
  });
const undeclare = (p: Person) =>
  run(async () => {
    if (!p.declaration) return;
    await api.del(`/coachpay/declarations/${p.declaration.id}`);
    await load();
  });
const paper = (p: Person) => run(() => download(`/coachpay/declarations/${p.declaration?.id}/file`));
const level = (p: Person) => (p.limit === null ? "" : p.percent > 100 ? "over" : p.percent >= warnAt.value ? "near" : "");
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section class="card stack">
      <h2>{{ t("coachpay.people.allowances") }}</h2>
      <p class="muted small">{{ t("coachpay.people.allowancesHint") }}</p>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("coachpay.people.year") }}</th>
            <th>{{ t("coachpay.allowance.uel") }}</th>
            <th>{{ t("coachpay.allowance.ehrenamt") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in table" :key="r.year">
            <td>{{ r.year }}</td>
            <td v-for="kind in (['uel', 'ehrenamt'] as const)" :key="kind" :data-label="t(`coachpay.allowance.${kind}`)">
              <form v-if="editing && editing.year === r.year && editing.kind === kind" class="inline" @submit.prevent="saveAmount()">
                <input v-model="editing.amount" inputmode="decimal" :aria-label="t(`coachpay.allowance.${kind}`)" required />
                <button type="submit" class="primary" :disabled="busy || toMinor(editing.amount) === null">{{ t("common.save") }}</button>
                <button type="button" :disabled="busy" @click="saveAmount(true)">{{ t("coachpay.people.default") }}</button>
              </form>
              <button v-else type="button" class="link" @click="editing = { year: r.year, kind, amount: r[kind] === null ? '' : fromMinor(r[kind] ?? 0) }">
                {{ m(r[kind]) }}<span v-if="r[`${kind}_default`] && r[kind] !== null" class="muted small"> ({{ t("coachpay.people.shipped") }})</span>
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="card stack">
      <div class="head">
        <h2>{{ t("coachpay.people.title") }}</h2>
        <label class="field year">
          <span>{{ t("coachpay.people.year") }}</span>
          <select v-model.number="year">
            <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
      </div>
      <p v-if="!people.length" class="muted">{{ t("coachpay.people.none") }}</p>
      <ul v-else class="people">
        <li v-for="p in people" :key="p.member_id" class="person stack">
          <div class="line">
            <strong>{{ p.name }}</strong>
            <span v-if="!p.account" class="warn small">{{ t("coachpay.warnings.no_account") }}</span>
            <span v-if="p.archived" class="muted small">{{ t("coachpay.people.archived") }}</span>
            <span v-for="l in p.licences" :key="l" class="licence small" :title="t('qualifications.licenceValid')">{{ l }}</span>
          </div>
          <div class="line">
            <select :value="p.allowance" :disabled="busy || p.archived" :aria-label="t('coachpay.people.allowance')" @change="setAllowance(p, ($event.target as HTMLSelectElement).value)">
              <option value="uel">{{ t("coachpay.allowance.uel") }}</option>
              <option value="ehrenamt">{{ t("coachpay.allowance.ehrenamt") }}</option>
              <option value="none">{{ t("coachpay.allowance.none") }}</option>
            </select>
            <span class="num">{{ t("coachpay.people.used", [m(p.paid), m(p.limit)]) }}</span>
            <span v-if="p.planned" class="muted small num">{{ t("coachpay.people.planned", [m(p.planned)]) }}</span>
            <span v-if="p.remaining !== null" class="num" :class="level(p)">{{ t("coachpay.people.remaining", [m(p.remaining)]) }}</span>
          </div>
          <div v-if="p.limit" class="bar" :class="level(p)" role="img" :aria-label="`${p.percent} %`">
            <span :style="{ width: `${Math.min(100, p.percent)}%` }" />
          </div>
          <div v-if="p.allowance !== 'none'" class="line small">
            <template v-if="p.declaration">
              <span>{{ t("coachpay.people.declared", [formatDay(p.declaration.declared_on, locale)]) }}</span>
              <button v-if="p.declaration.file_name" type="button" class="link" @click="paper(p)">{{ p.declaration.file_name }}</button>
              <span v-if="p.declaration.note" class="muted">{{ p.declaration.note }}</span>
              <DeleteButton :label="t('common.remove')" :question="t('coachpay.people.declarationConfirm')" tone="link" :busy="busy" @confirm="undeclare(p)" />
            </template>
            <template v-else>
              <span class="warn">{{ t("coachpay.warnings.no_declaration") }}</span>
              <button v-if="!p.archived" type="button" @click="declaring = { member_id: p.member_id, declared_on: todayIso(), note: '', file: '', file_name: '' }">{{ t("coachpay.people.record") }}</button>
            </template>
          </div>
          <form v-if="declaring && declaring.member_id === p.member_id" v-reveal class="stack declare" @submit.prevent="declare">
            <p class="muted small">{{ t("coachpay.people.declarationText", [year]) }}</p>
            <div class="fields">
              <label class="field"><span>{{ t("coachpay.people.declaredOn") }}</span><input v-model="declaring.declared_on" type="date" :max="todayIso()" required /></label>
              <label class="field"><span>{{ t("coachpay.people.note") }}</span><input v-model="declaring.note" maxlength="500" /></label>
              <label class="field"><span>{{ t("coachpay.people.paper") }}</span><input type="file" accept="image/*,application/pdf" @change="readFile" /></label>
            </div>
            <div class="actions">
              <button type="submit" class="primary" :disabled="busy">{{ t("common.save") }}</button>
              <button type="button" @click="declaring = null">{{ t("common.cancel") }}</button>
            </div>
          </form>
        </li>
      </ul>
      <p class="muted small">{{ t("coachpay.people.noAdvice") }}</p>
    </section>
  </div>
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
.num {
  font-variant-numeric: tabular-nums;
}
.head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: end;
  gap: 8px;
}
.year {
  max-width: 140px;
}
.inline {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.inline input {
  max-width: 120px;
}
.people {
  list-style: none;
  padding: 0;
  margin: 0;
}
.person {
  min-width: 0;
  overflow-wrap: anywhere;
  padding: 10px 0;
  border-bottom: 1px solid var(--line);
  gap: 6px;
}
.line {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  align-items: center;
}
.line select {
  width: auto;
  max-width: 100%;
}
.bar {
  height: 6px;
  border-radius: 3px;
  background: var(--panel2);
  overflow: hidden;
}
.bar span {
  display: block;
  height: 100%;
  background: var(--accent);
}
.bar.near span,
.bar.over span {
  background: var(--warn);
}
.near,
.over,
.warn {
  color: var(--warn);
}
.declare {
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
}
button.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text, var(--accent));
  text-decoration: underline;
}
.licence {
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--accent-soft);
  overflow-wrap: anywhere;
}
</style>
