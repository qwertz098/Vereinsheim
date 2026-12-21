<script setup lang="ts">
// Rates: for the club, a department, a group or one person; per session or per hour; for coaches and helpers apart;
// valid from a day on. The most specific one wins on a day. A rate a final run paid with stays as it is: add a new
// one from a later day instead.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { todayIso, formatDay } from "../../dates";
import { fromMinor, money, toMinor } from "../../money";
import { departmentOptions, groupOptions } from "../../structure";
import type { MemberHit, Structure } from "../../types";
import type { Rate } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const rates = ref<Rate[]>([]);
const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const departments = departmentOptions(structure);
const removing = ref<number | null>(null);
type Form = { id: number | null; scope: Rate["scope"]; scope_id: number; scope_name: string; role: Rate["role"]; unit: Rate["unit"]; amount: string; valid_from: string };
const blank = (): Form => ({ id: null, scope: "club", scope_id: 0, scope_name: "", role: "coach", unit: "session", amount: "", valid_from: todayIso() });
const form = ref<Form>(blank());
const amount = computed(() => toMinor(form.value.amount));

async function load(): Promise<void> {
  const [r, s] = await Promise.all([api.get<{ items: Rate[] }>("/coachpay/rates"), api.get<Structure>("/departments")]);
  rates.value = r.items;
  structure.value = s;
}
onMounted(() => run(load));

function edit(r: Rate): void {
  form.value = { id: r.id, scope: r.scope, scope_id: r.scope_id, scope_name: r.scope_name, role: r.role, unit: r.unit, amount: fromMinor(r.amount), valid_from: r.valid_from };
}
function pick(m: MemberHit): void {
  form.value.scope_id = m.id;
  form.value.scope_name = `${m.first_name} ${m.last_name}`;
}
const save = () =>
  run(async () => {
    const f = form.value;
    await api.post("/coachpay/rates", {
      ...(f.id ? { id: f.id } : {}),
      scope: f.scope,
      scope_id: f.scope === "club" ? 0 : f.scope_id,
      role: f.role,
      unit: f.unit,
      amount: amount.value,
      valid_from: f.valid_from,
    });
    form.value = blank();
    await load();
  });
const remove = (r: Rate) =>
  run(async () => {
    await api.del(`/coachpay/rates/${r.id}`);
    removing.value = null;
    await load();
  });
const scopeLabel = (r: Rate) => (r.scope === "club" ? t("coachpay.rates.scopes.club") : `${t(`coachpay.rates.scopes.${r.scope}`)}: ${r.scope_name}`);
const amountLabel = (r: Rate) => t(`coachpay.rates.per.${r.unit}`, [money(r.amount, locale.value)]);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted small">{{ t("coachpay.rates.intro") }}</p>
    <section class="card">
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("coachpay.rates.scope") }}</th>
            <th>{{ t("coachpay.rates.role") }}</th>
            <th>{{ t("coachpay.rates.amount") }}</th>
            <th>{{ t("coachpay.rates.validFrom") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rates" :key="r.id">
            <td>{{ scopeLabel(r) }}<span v-if="r.licences?.length" class="muted small"> · {{ r.licences.join(", ") }}</span></td>
            <td :data-label="t('coachpay.rates.role')">{{ t(`coachpay.roles.${r.role}`) }}</td>
            <td :data-label="t('coachpay.rates.amount')" class="num">{{ amountLabel(r) }}</td>
            <td :data-label="t('coachpay.rates.validFrom')">{{ formatDay(r.valid_from, locale) }}</td>
            <td>
              <div class="row-actions">
                <span v-if="r.used" class="muted small">{{ t("coachpay.rates.used") }}</span>
                <template v-else>
                  <button type="button" @click="edit(r)">{{ t("common.edit") }}</button>
                  <button v-if="removing !== r.id" type="button" class="danger" @click="removing = r.id">{{ t("common.delete") }}</button>
                  <button v-else type="button" class="primary danger" :disabled="busy" @click="remove(r)">{{ t("coachpay.rates.deleteConfirm") }}</button>
                </template>
              </div>
            </td>
          </tr>
          <tr v-if="!rates.length">
            <td colspan="5" class="muted">{{ t("coachpay.rates.none") }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <form class="card stack" @submit.prevent="save">
      <h2>{{ form.id ? t("coachpay.rates.change") : t("coachpay.rates.add") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("coachpay.rates.scope") }}</span>
          <select v-model="form.scope" @change="form.scope_id = 0">
            <option v-for="s in ['club', 'department', 'group', 'member']" :key="s" :value="s">{{ t(`coachpay.rates.scopes.${s}`) }}</option>
          </select>
        </label>
        <label v-if="form.scope === 'department'" class="field">
          <span>{{ t("coachpay.rates.scopes.department") }}</span>
          <select v-model.number="form.scope_id" required>
            <option v-for="o in departments" :key="o.id" :value="o.id">{{ o.label }}</option>
          </select>
        </label>
        <label v-if="form.scope === 'group'" class="field">
          <span>{{ t("coachpay.rates.scopes.group") }}</span>
          <select v-model.number="form.scope_id" required>
            <option v-for="o in groups" :key="o.id" :value="o.id">{{ o.label }}</option>
          </select>
        </label>
      </div>
      <div v-if="form.scope === 'member'" class="stack">
        <MemberPicker :label="t('coachpay.rates.scopes.member')" @pick="pick" />
        <p v-if="form.scope_id" class="muted">{{ form.scope_name }}</p>
      </div>
      <div class="fields">
        <label class="field">
          <span>{{ t("coachpay.rates.role") }}</span>
          <select v-model="form.role">
            <option value="coach">{{ t("coachpay.roles.coach") }}</option>
            <option value="helper">{{ t("coachpay.roles.helper") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("coachpay.rates.unit") }}</span>
          <select v-model="form.unit">
            <option value="session">{{ t("coachpay.rates.units.session") }}</option>
            <option value="hour">{{ t("coachpay.rates.units.hour") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("coachpay.rates.amount") }}</span>
          <input v-model="form.amount" inputmode="decimal" required :aria-invalid="form.amount !== '' && amount === null" />
        </label>
        <label class="field">
          <span>{{ t("coachpay.rates.validFrom") }}</span>
          <input v-model="form.valid_from" type="date" required />
        </label>
      </div>
      <div class="actions">
        <button type="submit" class="primary" :disabled="busy || amount === null || (form.scope !== 'club' && !form.scope_id)">{{ t("common.save") }}</button>
        <button v-if="form.id" type="button" @click="form = blank()">{{ t("common.cancel") }}</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
.num {
  font-variant-numeric: tabular-nums;
}
.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
  align-items: center;
}
</style>
