<script setup lang="ts">
// A member's helper link (/helper#<token>): shifts ahead to sign up for (for oneself or the family; a full shift puts
// them on its waiting list), cancelling in time, the year's hours of the family, reporting hours, and for a task's lead
// the shifts to confirm. Made for the phone.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { forgetLink, linkToken } from "../../publicLink";
import { hm, parseHours } from "../workhours/hours";
import ShiftConfirm from "../workhours/ShiftConfirm.vue";
import type { ShiftToConfirm } from "../workhours/types";

interface OpenSlot { id: number; label: string; day: string; start_time: string; end_time: string; needed: number; signed: number; waiting: number; minutes: number }
interface OpenTask { id: number; name: string; day: string; end_day: string | null; place: string; note: string; slots: OpenSlot[] }
interface MySignup { id: number; slot_id: number; member_id: number; state: "signed" | "waiting"; outcome: string; cancellable: boolean; what: string; day: string; start_time: string }
interface MyHours { id: number; member_id: number; first_name: string; day: string; minutes: number; what: string; state: "booked" | "proposed" }
interface MyYear { year: number; accounts: { first_name: string; owed: number; done: number; missing: number }[]; proposed: number; hours: MyHours[] }
interface Page {
  first_name: string;
  people: { id: number; first_name: string }[];
  family: boolean;
  years: MyYear[];
  tasks: OpenTask[];
  signups: MySignup[];
  leads: ShiftToConfirm[];
  cancel_hours: number;
  report_hours: boolean;
  expires_at: string | null;
}

const KIND = "helper";
const { t, locale } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<Page | null>(null);
const state = ref<"loading" | "ready" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const who = ref(0);
const { error, busy, run } = useAction();
const report = ref({ member_id: 0, day: todayIso(), hours: "", note: "" });
const reportMinutes = computed(() => parseHours(report.value.hours));
const reported = ref(false);
const names = computed(() => Object.fromEntries((page.value?.people ?? []).map((p) => [p.id, p.first_name])));

function take(p: Page): void {
  page.value = p;
  reported.value = false; // the thanks belong to the last report alone
  if (!p.people.some((x) => x.id === who.value)) who.value = p.people[0]?.id ?? 0;
  if (!report.value.member_id) report.value.member_id = who.value;
  state.value = "ready";
}

async function load(): Promise<void> {
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    take(await api.post<Page>("/public/helper/page", { token }));
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      forgetLink(KIND);
      state.value = "invalid";
    } else {
      loadError.value = err;
      state.value = "failed";
    }
  }
}
onMounted(load);

function mine(slotId: number): MySignup | undefined {
  return page.value?.signups.find((s) => s.slot_id === slotId && s.member_id === who.value);
}
function others(slotId: number): MySignup[] {
  return page.value?.signups.filter((s) => s.slot_id === slotId && s.member_id !== who.value) ?? [];
}
const signUp = (slot: OpenSlot) => run(async () => take(await api.post<Page>("/public/helper/signup", { token, slot_id: slot.id, member_id: who.value })));
const cancel = (s: MySignup) => run(async () => take(await api.post<Page>("/public/helper/cancel", { token, signup_id: s.id })));
const confirm = (slotId: number, outcomes: Record<number, string>) => run(async () => take(await api.post<Page>("/public/helper/confirm", { token, slot_id: slotId, outcomes })));
const send = () =>
  run(async () => {
    reported.value = false;
    const r = report.value;
    take(await api.post<Page>("/public/helper/report", { token, member_id: r.member_id, day: r.day, minutes: reportMinutes.value, note: r.note }));
    report.value = { ...r, hours: "", note: "" };
    reported.value = true;
  });
const days = (x: { day: string; end_day: string | null }) => formatDay(x.day, locale.value) + (x.end_day ? ` – ${formatDay(x.end_day, locale.value)}` : "");
// The question before a place is given up: it names the person and the shift, as two of a family may stand here.
function ask(s: MySignup): string {
  return t(s.state === "signed" ? "helper.confirmCancel" : "helper.confirmLeave", [names.value[s.member_id] ?? "", s.what]);
}
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("helper.invalid") }}</p>
    </div>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="loadError" />
      <div class="actions"><button class="primary" type="button" @click="load">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="page" class="stack">
      <h1>{{ t("helper.hello", [page.first_name]) }}</h1>
      <section v-for="y in page.years" :key="y.year" class="card stack" :aria-label="t('helper.account', [y.year])">
        <h2>{{ t("helper.account", [y.year]) }}</h2>
        <div v-for="(a, i) in y.accounts" :key="i" class="sums">
          <strong v-if="a.first_name" class="wrap">{{ a.first_name }}</strong>
          <span>{{ t("helper.owed") }} <strong>{{ hm(a.owed) }}</strong></span>
          <span>{{ t("helper.done") }} <strong>{{ hm(a.done) }}</strong></span>
          <span>{{ t("helper.missing") }} <strong>{{ hm(a.missing) }}</strong></span>
        </div>
        <p v-if="y.proposed" class="muted small">{{ t("helper.proposed", [hm(y.proposed)]) }}</p>
        <p v-if="page.family" class="muted small">{{ t("helper.family") }}</p>
      </section>
      <ErrorNote :error="error" />

      <h2>{{ t("helper.shifts") }}</h2>
      <label v-if="page.people.length > 1" class="field">
        <span>{{ t("helper.who") }}</span>
        <select v-model.number="who">
          <option v-for="p in page.people" :key="p.id" :value="p.id">{{ p.first_name }}</option>
        </select>
      </label>
      <p v-if="!page.tasks.length" class="muted">{{ t("helper.noShifts") }}</p>
      <section v-for="task in page.tasks" :key="task.id" class="card stack">
        <h3 class="wrap">{{ task.name }}</h3>
        <p class="muted small wrap">{{ days(task) }}<template v-if="task.place"> · {{ task.place }}</template></p>
        <p v-if="task.note" class="small wrap">{{ task.note }}</p>
        <ul class="slots">
          <li v-for="s in task.slots" :key="s.id">
            <div class="slot-text">
              <strong class="wrap">{{ s.start_time }}–{{ s.end_time }}<template v-if="s.label"> · {{ s.label }}</template></strong>
              <span class="muted small">
                {{ formatDay(s.day, locale) }} ·
                {{ s.signed >= s.needed ? t("helper.full", [s.waiting]) : t("helper.free", [s.needed - s.signed, s.needed]) }}
              </span>
              <span v-for="o in others(s.id)" :key="o.id" class="small">{{ t(o.state === "signed" ? "helper.otherSigned" : "helper.otherWaiting", [names[o.member_id] ?? ""]) }}</span>
            </div>
            <div class="slot-act">
              <template v-if="mine(s.id)">
                <span class="pill">{{ mine(s.id)?.state === "signed" ? t("helper.signed") : t("helper.waiting") }}</span>
                <DeleteButton v-if="mine(s.id)?.cancellable" :key="mine(s.id)!.id" :label="t('helper.cancel')" :question="ask(mine(s.id)!)" :no="t('common.close')" tone="" :busy="busy" @confirm="cancel(mine(s.id)!)" />
              </template>
              <button v-else type="button" class="primary" :disabled="busy" @click="signUp(s)">
                {{ s.signed >= s.needed ? t("helper.wait") : t("helper.signUp") }}
              </button>
            </div>
          </li>
        </ul>
      </section>

      <section v-if="page.signups.length" class="card stack">
        <h2>{{ t("helper.mine") }}</h2>
        <ul class="plain">
          <li v-for="s in page.signups" :key="s.id" class="signup">
            <span class="wrap">
              {{ names[s.member_id] }}: {{ s.what }}
              <span class="muted"> · {{ formatDay(s.day, locale) }} {{ s.start_time }} · {{ s.state === "signed" ? t("helper.signed") : t("helper.waiting") }}</span>
            </span>
            <DeleteButton v-if="s.cancellable && !s.outcome" :key="s.id" :label="t('helper.cancel')" :question="ask(s)" :no="t('common.close')" tone="" :busy="busy" :spoken="t('helper.cancelWhat', [names[s.member_id] ?? '', s.what])" @confirm="cancel(s)" />
          </li>
        </ul>
        <p class="muted small">{{ t("helper.cancelHint", [page.cancel_hours]) }}</p>
      </section>

      <template v-if="page.leads.length">
        <h2>{{ t("helper.leads") }}</h2>
        <ShiftConfirm :shifts="page.leads" :busy="busy" @confirm="confirm" />
      </template>

      <section class="card stack">
        <template v-for="y in page.years" :key="y.year">
          <h2>{{ t("helper.hours", [y.year]) }}</h2>
          <ul class="plain">
            <li v-for="h in y.hours" :key="h.id" class="wrap">
              {{ formatDay(h.day, locale) }} · {{ h.first_name }} · {{ hm(h.minutes) }}<template v-if="h.what"> · {{ h.what }}</template>
              <span v-if="h.state === 'proposed'" class="muted"> ({{ t("helper.toConfirm") }})</span>
            </li>
            <li v-if="!y.hours.length" class="muted">{{ t("helper.noHours") }}</li>
          </ul>
        </template>
        <form v-if="page.report_hours" class="stack" @submit.prevent="send">
          <h3>{{ t("helper.report") }}</h3>
          <p class="muted small">{{ t("helper.reportHint") }}</p>
          <label v-if="page.people.length > 1" class="field">
            <span>{{ t("helper.who") }}</span>
            <select v-model.number="report.member_id">
              <option v-for="p in page.people" :key="p.id" :value="p.id">{{ p.first_name }}</option>
            </select>
          </label>
          <div class="fields">
            <label class="field"><span>{{ t("helper.day") }}</span><input v-model="report.day" type="date" :max="todayIso()" required /></label>
            <label class="field">
              <span>{{ t("helper.time") }}</span>
              <input v-model="report.hours" inputmode="decimal" required :placeholder="t('workhours.hours.timeHint')" :aria-invalid="report.hours !== '' && reportMinutes === null" />
            </label>
          </div>
          <label class="field"><span>{{ t("helper.what") }}</span><input v-model="report.note" maxlength="300" required /></label>
          <p v-if="reported" class="note ok">{{ t("helper.reported") }}</p>
          <div class="actions"><button type="submit" class="primary" :disabled="busy || !reportMinutes">{{ t("helper.send") }}</button></div>
        </form>
      </section>
      <p v-if="page.expires_at" class="muted small">{{ t("helper.until", [formatDay(page.expires_at.slice(0, 10), locale)]) }}</p>
    </div>
  </PublicFrame>
</template>

<style scoped>
.sums {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
}
.slots,
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 10px;
}
.slots li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: space-between;
  align-items: center;
  border-top: 1px solid var(--line);
  padding-top: 10px;
}
.signup {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: space-between;
  align-items: center;
}
.signup > span {
  flex: 1 1 12em;
  min-width: 0;
}
.slot-text {
  display: grid;
  gap: 2px;
  min-width: 0;
  flex: 1 1 12em;
}
.slot-act {
  display: flex;
  gap: 8px;
  align-items: center;
}
@media (max-width: 479px) {
  .slots li {
    flex-direction: column;
    align-items: stretch;
  }
  .slot-text {
    flex: none;
  }
}
.wrap {
  overflow-wrap: anywhere;
}
.small {
  font-size: 0.88rem;
}
</style>
