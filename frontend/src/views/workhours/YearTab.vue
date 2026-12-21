<script setup lang="ts">
// The year: what each member or family owes, did and misses; exemptions set by the board; closing the year (the
// board only), which makes further claims for the missing hours that the payers' next fee run charges.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { money } from "../../money";
import { can } from "../../session";
import type { MemberHit } from "../../types";
import { hm, parseHours } from "./hours";
import type { Account, Balances, Exemption } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const now = new Date().getFullYear();
const year = ref(now - 1);
const balances = ref<Balances | null>(null);
const exemptions = ref<Exemption[]>([]);
const open = ref<string | null>(null);
const closing = ref(false);
const reopening = ref(false);
const result = ref<{ claims: number; total: number } | null>(null);
const form = ref({ member_id: 0, name: "", hours: "0", reason: "" });
const formMinutes = computed(() => parseHours(form.value.hours));
const years = [now, now - 1, now - 2, now - 3];
const claims = computed(() => balances.value?.accounts.filter((a) => a.amount > 0).length ?? 0);

async function load(): Promise<void> {
  const [b, e] = await Promise.all([
    api.get<Balances>("/workhours/balances", { year: year.value }),
    api.get<{ items: Exemption[] }>("/workhours/exemptions", { year: year.value }),
  ]);
  balances.value = b;
  exemptions.value = e.items;
  closing.value = reopening.value = false;
}
onMounted(() => run(load));
watch(year, () => {
  result.value = null;
  void run(load);
});

const amount = (minor: number) => money(minor, locale.value, balances.value?.currency);
function pick(m: MemberHit): void {
  form.value.member_id = m.id;
  form.value.name = `${m.first_name} ${m.last_name}`;
}
const setExemption = () =>
  run(async () => {
    await api.put("/workhours/exemptions", { member_id: form.value.member_id, year: year.value, minutes: formMinutes.value, reason: form.value.reason });
    form.value = { member_id: 0, name: "", hours: "0", reason: "" };
    await load();
  });
const dropExemption = (e: Exemption) =>
  run(async () => {
    await api.del(`/workhours/exemptions/${e.member_id}`, { year: e.year });
    await load();
  });
const close = () =>
  run(async () => {
    result.value = await api.post<{ claims: number; total: number }>("/workhours/close", { year: year.value, check: balances.value?.check });
    await load();
  });
const reopen = () =>
  run(async () => {
    await api.post("/workhours/reopen", { year: year.value });
    result.value = null;
    await load();
  });
const statement = (a?: Account) =>
  run(() => download("/workhours/statement", { year: year.value, ...(a ? { member_id: a.payer_id ?? a.people[0]?.member_id ?? 0 } : {}) }));
const exportFile = (format: string) => run(() => download("/workhours/export", { year: year.value, format }));
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <div class="bar">
      <label class="field narrow">
        <span>{{ t("workhours.yearLabel") }}</span>
        <select v-model.number="year">
          <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
      <div class="actions">
        <button type="button" :disabled="busy" @click="statement()">{{ t("workhours.year.statements") }}</button>
        <button type="button" :disabled="busy" @click="exportFile('xlsx')">Excel</button>
        <button type="button" :disabled="busy" @click="exportFile('csv')">CSV</button>
      </div>
    </div>
    <template v-if="balances">
      <section class="card stack">
        <p v-if="balances.closed" class="note ok">{{ t("workhours.year.closedOn", [balances.closed_at?.slice(0, 10) ?? "", amount(balances.total)]) }}</p>
        <p v-if="result" class="note ok">{{ t("workhours.year.closedNow", [result.claims, amount(result.total)]) }}</p>
        <div class="sums">
          <span>{{ t("workhours.year.owed") }} <strong>{{ hm(balances.owed) }}</strong></span>
          <span>{{ t("workhours.year.done") }} <strong>{{ hm(balances.done) }}</strong></span>
          <span>{{ t("workhours.year.missing") }} <strong>{{ hm(balances.missing) }}</strong></span>
          <span>{{ t("workhours.year.amount") }} <strong>{{ amount(balances.total) }}</strong></span>
          <span class="muted">{{ t("workhours.year.rate", [amount(balances.rate)]) }}</span>
        </div>
        <p v-if="balances.proposed && !balances.closed" class="note warn">{{ t("workhours.year.proposed", [hm(balances.proposed)]) }}</p>
        <table class="list">
          <thead>
            <tr>
              <th>{{ t("workhours.year.account") }}</th>
              <th>{{ t("workhours.year.owed") }}</th>
              <th>{{ t("workhours.year.done") }}</th>
              <th>{{ t("workhours.year.missing") }}</th>
              <th>{{ t("workhours.year.amount") }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <template v-for="a in balances.accounts" :key="a.key">
              <tr>
                <td class="wrap">
                  {{ a.name || t("workhours.year.deleted") }}
                  <span v-if="a.family_id && a.payer_name" class="muted small"> · {{ t("workhours.year.payer", [a.payer_name]) }}</span>
                  <span v-if="a.capped" class="muted small"> · {{ t("workhours.year.capped") }}</span>
                </td>
                <td :data-label="t('workhours.year.owed')" class="num">{{ hm(a.owed) }}</td>
                <td :data-label="t('workhours.year.done')" class="num">{{ hm(a.done) }}</td>
                <td :data-label="t('workhours.year.missing')" class="num">{{ hm(a.missing) }}</td>
                <td :data-label="t('workhours.year.amount')" class="num">{{ amount(a.amount) }}</td>
                <td>
                  <div class="row-actions">
                    <button v-if="a.people.length" type="button" :aria-expanded="open === a.key" @click="open = open === a.key ? null : a.key">{{ t("workhours.year.who") }}</button>
                    <button type="button" @click="statement(a)">PDF</button>
                  </div>
                </td>
              </tr>
              <tr v-if="open === a.key">
                <td colspan="6">
                  <ul class="people">
                    <li v-for="p in a.people" :key="p.member_id">
                      <span class="wrap">{{ p.name }}</span>
                      <span class="muted">{{ hm(p.owed) }} · {{ t(`workhours.why.${p.why}`) }}<template v-if="p.no_birth_date"> · {{ t("workhours.year.noBirth") }}</template></span>
                      <span>{{ t("workhours.year.didHours", [hm(p.done)]) }}</span>
                    </li>
                  </ul>
                </td>
              </tr>
            </template>
            <tr v-if="!balances.accounts.length">
              <td colspan="6" class="muted">{{ t("workhours.year.none") }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-if="can('workhours.charge')" class="card stack">
        <h2>{{ t("workhours.year.closeTitle") }}</h2>
        <template v-if="!balances.closed">
          <p v-if="year >= now" class="muted">{{ t("workhours.year.notYet") }}</p>
          <template v-else>
            <p class="muted">{{ t("workhours.year.closeIntro") }}</p>
            <div class="actions">
              <button v-if="!closing" type="button" class="primary" @click="closing = true">{{ t("workhours.year.close") }}</button>
              <template v-else>
                <span>{{ t("workhours.year.closeConfirm", [claims, amount(balances.total)]) }}</span>
                <button type="button" class="primary" :disabled="busy" @click="close">{{ t("workhours.year.closeNow") }}</button>
                <button type="button" @click="closing = false">{{ t("common.cancel") }}</button>
              </template>
            </div>
          </template>
        </template>
        <div v-else class="actions">
          <button v-if="!reopening" type="button" @click="reopening = true">{{ t("workhours.year.reopen") }}</button>
          <template v-else>
            <span>{{ t("workhours.year.reopenConfirm") }}</span>
            <button type="button" class="primary danger" :disabled="busy" @click="reopen">{{ t("workhours.year.reopenNow") }}</button>
            <button type="button" @click="reopening = false">{{ t("common.cancel") }}</button>
          </template>
        </div>
      </section>

      <section class="card stack">
        <h2>{{ t("workhours.exemptions.title") }}</h2>
        <p class="muted small">{{ t("workhours.exemptions.intro") }}</p>
        <ul class="people">
          <li v-for="e in exemptions" :key="e.member_id">
            <span class="wrap">{{ e.name }}</span>
            <span>{{ e.minutes ? hm(e.minutes) : t("workhours.exemptions.free") }}</span>
            <span class="muted wrap">{{ e.reason }}</span>
            <button v-if="!balances.closed" type="button" @click="dropExemption(e)">{{ t("common.remove") }}</button>
          </li>
          <li v-if="!exemptions.length" class="muted">{{ t("workhours.exemptions.none") }}</li>
        </ul>
        <form v-if="!balances.closed" class="stack" @submit.prevent="setExemption">
          <MemberPicker :label="t('workhours.exemptions.who')" @pick="pick" />
          <p v-if="form.member_id" class="muted">{{ form.name }}</p>
          <div class="fields">
            <label class="field"><span>{{ t("workhours.exemptions.hours") }}</span><input v-model="form.hours" inputmode="decimal" required :aria-invalid="formMinutes === null" /></label>
            <label class="field"><span>{{ t("workhours.exemptions.reason") }}</span><input v-model="form.reason" maxlength="200" /></label>
          </div>
          <div class="actions"><button type="submit" class="primary" :disabled="busy || !form.member_id || formMinutes === null">{{ t("workhours.exemptions.set") }}</button></div>
        </form>
      </section>
    </template>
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
.sums {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}
.people {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 6px;
}
.people li {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  align-items: center;
}
.num {
  font-variant-numeric: tabular-nums;
}
.wrap {
  overflow-wrap: anywhere;
  min-width: 0;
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
