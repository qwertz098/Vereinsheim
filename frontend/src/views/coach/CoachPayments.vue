<script setup lang="ts">
// The coach's own payments (read only, module "coachpay"): sessions led in a year with their state (waiting for the
// board's confirmation, rejected, in a draft, paid), the own settlements and how much of the yearly allowance is used.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { money } from "../../money";
import type { CoachAuth, CoachStart } from "./types";

interface Own {
  year: number;
  currency: string;
  sessions: { session_id: number; day: string; group: string; start_time: string; end_time: string; minutes: number; role: string; added_by_coach: boolean; state: string; amount: number | null }[];
  settlements: { run_id: number; period_start: string; period_end: string; status: string; pay_on: string | null; sessions: number; amount: number; account: string }[];
  allowance: string;
  limit: number | null;
  paid: number;
  remaining: number | null;
  declared: boolean;
}

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t, locale } = useI18n();
const thisYear = Number(props.start.today.slice(0, 4));
const year = ref(thisYear);
const data = ref<Own | null>(null);
const { error, run } = useAction();
const load = () =>
  run(async () => {
    data.value = await api.post<Own>("/public/coach/payments", { ...props.auth, year: year.value });
  });
const m = (v: number | null) => (v === null ? "–" : money(v, locale.value, data.value?.currency));
const day = (iso: string | null) => formatDay(iso, locale.value);
watch(year, load);
onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <label class="field year">
      <span>{{ t("coachApp.year") }}</span>
      <select v-model.number="year">
        <option v-for="y in [thisYear, thisYear - 1, thisYear - 2]" :key="y" :value="y">{{ y }}</option>
      </select>
    </label>
    <template v-if="data">
      <section v-if="data.allowance !== 'none'" class="card stack">
        <h2>{{ t(`coachpay.allowance.${data.allowance}`) }}</h2>
        <p class="num">{{ t("coachpay.people.used", [m(data.paid), m(data.limit)]) }}</p>
        <div v-if="data.limit" class="bar"><span :style="{ width: `${Math.min(100, Math.round((100 * data.paid) / data.limit))}%` }" /></div>
        <p v-if="data.remaining !== null" class="num">{{ t("coachpay.people.remaining", [m(data.remaining)]) }}</p>
        <p class="muted small">{{ data.declared ? t("coachpay.coach.declared") : t("coachpay.coach.notDeclared") }}</p>
      </section>
      <section class="card stack">
        <h2>{{ t("coachpay.coach.settlements") }}</h2>
        <p v-if="!data.settlements.length" class="muted">{{ t("coachpay.coach.noSettlements") }}</p>
        <ul v-else class="plain">
          <li v-for="s in data.settlements" :key="s.run_id" :class="{ muted: s.status === 'cancelled' }">
            <span>{{ day(s.period_start) }} – {{ day(s.period_end) }}</span>
            <strong class="num">{{ m(s.amount) }}</strong>
            <span class="small">{{ s.status === "cancelled" ? t("coachpay.status.cancelled") : t("coachpay.runs.payOn", [day(s.pay_on)]) }}</span>
          </li>
        </ul>
      </section>
      <section class="card stack">
        <h2>{{ t("coachpay.coach.sessions") }}</h2>
        <p v-if="!data.sessions.length" class="muted">{{ t("coachpay.coach.noSessions") }}</p>
        <ul v-else class="plain">
          <li v-for="x in data.sessions" :key="x.session_id">
            <span>{{ day(x.day) }} · {{ x.group }} {{ x.start_time }}–{{ x.end_time }}</span>
            <span class="badge" :class="x.state">{{ t(`coachpay.coach.states.${x.state}`) }}</span>
            <span v-if="x.amount !== null" class="num small">{{ m(x.amount) }}</span>
          </li>
        </ul>
        <p class="muted small">{{ t("coachpay.coach.hint") }}</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.year {
  max-width: 140px;
}
.small {
  font-size: 0.88rem;
}
.num {
  font-variant-numeric: tabular-nums;
}
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
}
.plain li {
  min-width: 0;
  overflow-wrap: anywhere;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.plain li:last-child {
  border-bottom: 0;
}
.badge {
  font-size: 0.8rem;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--panel2);
}
.badge.waiting,
.badge.rejected {
  color: var(--warn);
}
.badge.paid {
  color: var(--accent-text, var(--accent));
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
</style>
