<script setup lang="ts">
// Settlement runs: a draft per period from the attendance lists, checked person by person (sessions, rates,
// corrections, allowance, warnings), then final with the transfer file (euros) or a list, statements as PDF or by
// e-mail; a final run is cancelled as a whole with a reason.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, download } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { money, toMinor } from "../../money";
import type { MemberHit } from "../../types";
import { hours, type Item, type RunDetail, type Runs } from "./types";

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const runs = ref<Runs | null>(null);
const detail = ref<RunDetail | null>(null);
const open = ref<number | null>(null);
const fix = ref<{ member_id: number; name: string; amount: string; reason: string } | null>(null);
const payOn = ref("");
const year = ref<number | null>(null);
const acceptOver = ref<number[]>([]);
const acceptUnpaid = ref(false);
const confirmCancelledFile = ref(false);
const cancelReason = ref("");
const cancelling = ref(false);
const sent = ref("");
const selected = computed(() => Number(route.query.run) || null);
const overItems = computed(() => detail.value?.items.filter((i) => i.warnings.includes("over_allowance")) ?? []);
const unpaid = computed(() => (detail.value ? detail.value.notices.waiting + detail.value.notices.no_rate : 0));
const ready = computed(
  () => overItems.value.every((i) => i.member_id !== null && acceptOver.value.includes(i.member_id)) && (!unpaid.value || acceptUnpaid.value),
);
const m = (v: number | null | undefined) => (v === null || v === undefined ? "–" : money(v, locale.value, detail.value?.currency));
const day = (iso: string | null) => formatDay(iso, locale.value);

async function loadList(): Promise<void> {
  runs.value = await api.get<Runs>("/coachpay/runs");
}
async function loadDetail(): Promise<void> {
  const query = payOn.value ? { pay_on: payOn.value, allowance_year: year.value } : undefined;
  detail.value = selected.value ? await api.get<RunDetail>(`/coachpay/runs/${selected.value}`, query) : null;
  if (detail.value && !payOn.value) payOn.value = detail.value.pay_on_default;
  if (detail.value) year.value = detail.value.allowance_year;
}
// the allowance figures and warnings follow the chosen pay day and year, before anything is ticked
watch([payOn, year], ([chosen], [before]) => {
  if (before && chosen && detail.value?.status === "draft") void run(loadDetail);
});
onMounted(() => run(() => Promise.all([loadList(), loadDetail()])));
watch(selected, () => {
  open.value = null;
  payOn.value = "";
  acceptOver.value = [];
  acceptUnpaid.value = false;
  fix.value = null;
  sent.value = "";
  void run(loadDetail);
});

function show(id: number | null): void {
  void router.replace({ query: id ? { run: String(id) } : {} });
}
function took(d: RunDetail): void {
  detail.value = d;
  fix.value = null;
}
const create = () =>
  run(async () => {
    const d = await api.post<RunDetail>("/coachpay/runs", {});
    await loadList();
    show(d.id);
  });
const recompute = () => run(async () => took(await api.post<RunDetail>(`/coachpay/runs/${selected.value}/recompute`)));
const addFix = () =>
  run(async () => {
    const f = fix.value;
    if (!f) return;
    const negative = f.amount.trim().startsWith("-");
    const minor = toMinor(f.amount.replace(/^\s*-/, ""));
    took(await api.post<RunDetail>(`/coachpay/runs/${selected.value}/corrections`, { member_id: f.member_id, amount: negative ? -(minor ?? 0) : minor, reason: f.reason }));
  });
const removeFix = (id: number) => run(async () => took(await api.del<RunDetail>(`/coachpay/corrections/${id}`)));
const finalize = () =>
  run(async () => {
    took(
      await api.post<RunDetail>(`/coachpay/runs/${selected.value}/finalize`, {
        check: detail.value?.check,
        pay_on: payOn.value,
        allowance_year: year.value,
        accept_over_allowance: acceptOver.value,
        accept_unpaid: acceptUnpaid.value,
      }),
    );
    await loadList();
  });
const cancel = () =>
  run(async () => {
    took(await api.post<RunDetail>(`/coachpay/runs/${selected.value}/cancel`, { reason: cancelReason.value }));
    cancelling.value = false;
    cancelReason.value = "";
    await loadList();
  });
const remove = () =>
  run(async () => {
    await api.del(`/coachpay/runs/${selected.value}`);
    show(null);
    await loadList();
  });
const send = () =>
  run(async () => {
    const out = await api.post<{ emails: number; without_email: number }>(`/coachpay/runs/${selected.value}/send`, {});
    sent.value = t("coachpay.runs.sent", [out.emails, out.without_email]);
    await loadDetail();
  });
const file = (path: string, query?: Record<string, string>) =>
  run(async () => {
    await download(`/coachpay/runs/${selected.value}${path}`, query);
    if (path === "/sepa") await Promise.all([loadDetail(), loadList()]); // the download is noted on the run
  });
function correct(i: Item | MemberHit, name?: string): void {
  fix.value = { member_id: "member_id" in i ? (i.member_id ?? 0) : i.id, name: name ?? ("name" in i ? i.name : ""), amount: "", reason: "" };
}
const fixAmountOk = computed(() => !!fix.value && toMinor(fix.value.amount.replace(/^\s*-/, "")) !== null);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="runs" class="card stack">
      <div class="head">
        <template v-if="runs.next_start">
          <p class="muted small">{{ t("coachpay.runs.next", [day(runs.next_start), day(runs.next_end)]) }}</p>
          <button type="button" class="primary" :disabled="busy" @click="create">{{ t("coachpay.runs.create") }}</button>
        </template>
        <p v-else class="muted small">{{ t("coachpay.runs.allMade") }}</p>
      </div>
      <ul v-if="runs.items.length" class="runs">
        <li v-for="r in runs.items" :key="r.id">
          <button type="button" class="run" :class="{ active: r.id === selected }" @click="show(r.id)">
            <span>{{ day(r.period_start) }} – {{ day(r.period_end) }}</span>
            <span class="badge" :class="r.status">{{ t(`coachpay.status.${r.status}`) }}</span>
            <span class="num">{{ money(r.total, locale, r.currency) }}</span>
            <span class="muted small">{{ t("coachpay.runs.people", r.people) }}</span>
          </button>
        </li>
      </ul>
      <p v-else class="muted">{{ t("coachpay.runs.none") }}</p>
    </section>

    <section v-if="detail" class="stack">
      <div class="card stack">
        <h2>{{ t("coachpay.runs.title", [day(detail.period_start), day(detail.period_end)]) }}</h2>
        <p>
          <span class="badge" :class="detail.status">{{ t(`coachpay.status.${detail.status}`) }}</span>
          <strong class="num total">{{ m(detail.total) }}</strong>
          <span v-if="detail.pay_on" class="muted"> · {{ t("coachpay.runs.payOn", [day(detail.pay_on)]) }}</span>
        </p>
        <p v-if="detail.has_file" class="muted small">
          {{ detail.downloaded_at ? t("coachpay.runs.downloaded", [day(detail.downloaded_at.slice(0, 10)), detail.downloaded_by]) : t("coachpay.runs.notDownloaded") }}
        </p>
        <p v-if="detail.status === 'cancelled'" class="note warn">{{ t("coachpay.runs.cancelledBecause", [detail.cancel_reason]) }}</p>
        <template v-if="detail.status === 'draft'">
          <p v-if="detail.notices.stale" class="note warn">
            {{ t("coachpay.runs.stale") }} <button type="button" :disabled="busy" @click="recompute">{{ t("coachpay.runs.recompute") }}</button>
          </p>
          <p v-if="detail.notices.waiting" class="note warn">
            {{ t("coachpay.runs.waiting", detail.notices.waiting) }}
            <RouterLink :to="{ name: 'coachpay', params: { tab: 'confirm' } }">{{ t("coachpay.runs.toConfirm") }}</RouterLink>
          </p>
          <p v-if="detail.notices.no_rate" class="note warn">{{ t("coachpay.runs.noRate", detail.notices.no_rate) }}</p>
          <p v-if="detail.notices.deleted" class="muted small">{{ t("coachpay.runs.deleted", detail.notices.deleted) }}</p>
          <p v-if="detail.notices.period_open" class="note warn">{{ t("coachpay.runs.periodOpen", [day(detail.period_end)]) }}</p>
          <p v-if="detail.notices.late" class="muted small">{{ t("coachpay.runs.late", detail.notices.late) }}</p>
          <div v-if="detail.notices.outside.length" class="muted small">
            {{ t("coachpay.runs.outside", detail.notices.outside.length) }}
            <ul class="unpaid">
              <li v-for="(o, n) in detail.notices.outside" :key="n">{{ o.name }}, {{ day(o.day) }}</li>
            </ul>
          </div>
          <p v-if="detail.notices.rejected" class="muted small">{{ t("coachpay.runs.rejected", detail.notices.rejected) }}</p>
        </template>
      </div>

      <ul class="items">
        <li v-for="i in detail.items" :key="i.id" class="card stack item">
          <button type="button" class="item-head" :aria-expanded="open === i.id" @click="open = open === i.id ? null : i.id">
            <strong>{{ i.name || t("coachpay.runs.deletedPerson") }}</strong>
            <span class="muted small">{{ t("coachpay.runs.sessions", i.sessions) }} · {{ hours(i.minutes) }}</span>
            <strong class="num">{{ m(i.amount) }}</strong>
          </button>
          <p v-if="i.warnings.length" class="warnings">
            <span v-for="w in i.warnings" :key="w" class="warn small">{{ t(`coachpay.warnings.${w}`) }}</span>
          </p>
          <div v-if="open === i.id" class="stack">
            <table class="list lines">
              <thead>
                <tr>
                  <th>{{ t("coachpay.runs.day") }}</th>
                  <th>{{ t("coachpay.runs.group") }}</th>
                  <th>{{ t("coachpay.rates.role") }}</th>
                  <th>{{ t("coachpay.runs.length") }}</th>
                  <th>{{ t("coachpay.rates.amount") }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="x in i.lines" :key="x.session_id">
                  <td>{{ day(x.day) }}</td>
                  <td :data-label="t('coachpay.runs.group')">{{ x.group }} {{ x.start_time }}–{{ x.end_time }}<span v-if="x.added_by_coach" class="muted small"> · {{ t("coachpay.runs.added") }}</span><span v-if="x.late" class="muted small"> · {{ t("coachpay.runs.lateLine") }}</span></td>
                  <td :data-label="t('coachpay.rates.role')">{{ t(`coachpay.roles.${x.role}`) }}</td>
                  <td :data-label="t('coachpay.runs.length')">{{ hours(x.minutes) }}</td>
                  <td :data-label="t('coachpay.rates.amount')" class="num">
                    {{ m(x.amount) }}
                    <span class="muted small">{{ x.unit ? t(`coachpay.rates.per.${x.unit}`, [m(x.rate)]) : t("coachpay.warnings.no_rate") }}</span>
                  </td>
                </tr>
                <tr v-for="c in i.correction_items" :key="`c${c.id}`">
                  <td>{{ day(c.created_at.slice(0, 10)) }}</td>
                  <td colspan="3" :data-label="t('coachpay.runs.correction')">{{ c.reason }}</td>
                  <td class="num">
                    {{ m(c.amount) }}
                    <DeleteButton v-if="detail.status === 'draft'" :label="t('common.remove')" :question="t('coachpay.runs.correctionConfirm')" tone="link" :busy="busy" @confirm="removeFix(c.id)" />
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-if="i.allowance !== 'none' && i.allowance_year" class="muted small">
              {{ t("coachpay.runs.allowance", [t(`coachpay.allowance.${i.allowance}`), i.allowance_year, m(i.allowance_before), m(i.allowance_after), m(i.allowance_limit)]) }}
            </p>
            <p v-if="i.account" class="muted small">{{ t("coachpay.runs.account", [i.account]) }}</p>
            <div class="actions">
              <button v-if="detail.status === 'draft' && i.member_id" type="button" @click="correct(i)">{{ t("coachpay.runs.correct") }}</button>
              <button type="button" :disabled="busy" @click="file(`/statements/${i.id}`)">{{ t("coachpay.runs.statement") }}</button>
              <span v-if="i.sent" class="muted small">{{ t("coachpay.runs.mailed") }}</span>
            </div>
          </div>
        </li>
        <li v-if="!detail.items.length" class="card muted">{{ t("coachpay.runs.empty") }}</li>
      </ul>

      <form v-if="fix" v-reveal="fix.name" class="card stack" @submit.prevent="addFix">
        <h3>{{ t("coachpay.runs.correctFor", [fix.name]) }}</h3>
        <div class="fields">
          <label class="field"><span>{{ t("coachpay.runs.fixAmount") }}</span><input v-model="fix.amount" inputmode="decimal" required /></label>
          <label class="field grow"><span>{{ t("coachpay.runs.reason") }}</span><input v-model="fix.reason" maxlength="500" required /></label>
        </div>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || !fixAmountOk || !fix.reason.trim()">{{ t("common.add") }}</button>
          <button type="button" @click="fix = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <div v-else-if="detail.status === 'draft'" class="card">
        <MemberPicker :label="t('coachpay.runs.correctOther')" @pick="(hit) => correct(hit, `${hit.first_name} ${hit.last_name}`)" />
      </div>

      <div v-if="detail.status === 'draft'" class="card stack">
        <h3>{{ t("coachpay.runs.finalize") }}</h3>
        <p class="muted small">{{ detail.sepa ? t("coachpay.runs.finalizeSepa") : t("coachpay.runs.finalizeList") }}</p>
        <div class="fields">
          <label class="field narrow"><span>{{ t("coachpay.runs.payDay") }}</span><input v-model="payOn" type="date" :min="todayIso()" required /></label>
          <label v-if="detail.allowance_years.length > 1" class="field narrow">
            <span>{{ t("coachpay.runs.allowanceYear") }}</span>
            <select v-model.number="year">
              <option v-for="y in detail.allowance_years" :key="y" :value="y">{{ y }}</option>
            </select>
          </label>
        </div>
        <p v-if="detail.allowance_years.length > 1" class="muted small">{{ t("coachpay.runs.allowanceYearHint") }}</p>
        <label v-if="unpaid" class="check"><input v-model="acceptUnpaid" type="checkbox" /> {{ t("coachpay.runs.acceptUnpaid", [unpaid]) }}</label>
        <template v-if="overItems.length">
          <p class="warn small">{{ t("coachpay.runs.acceptOver") }}</p>
          <label v-for="i in overItems" :key="i.id" class="check">
            <input v-model="acceptOver" type="checkbox" :value="i.member_id" /> {{ i.name }} ({{ m(i.allowance_after) }} / {{ m(i.allowance_limit) }})
          </label>
        </template>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy || !ready || detail.notices.period_open" @click="finalize">{{ t("coachpay.runs.finalizeButton", [m(detail.total)]) }}</button>
          <button type="button" :disabled="busy" @click="recompute">{{ t("coachpay.runs.recompute") }}</button>
          <span class="spacer" />
          <DeleteButton :key="detail.id" :label="t('coachpay.runs.delete')" :question="t('coachpay.runs.deleteConfirm')" :busy="busy" @confirm="remove" />
        </div>
      </div>

      <div class="card stack">
        <h3>{{ t("coachpay.runs.files") }}</h3>
        <div class="actions">
          <button v-if="detail.has_file && detail.status === 'final'" type="button" class="primary" :disabled="busy" @click="file('/sepa')">{{ t("coachpay.runs.sepaFile") }}</button>
          <template v-if="detail.has_file && detail.status === 'cancelled'">
            <label class="check"><input v-model="confirmCancelledFile" type="checkbox" /> {{ t("coachpay.runs.cancelledFileConfirm") }}</label>
            <button type="button" :disabled="busy || !confirmCancelledFile" @click="file('/sepa', { cancelled: 'true' })">{{ t("coachpay.runs.cancelledFile") }}</button>
          </template>
          <button type="button" :disabled="busy" @click="file('/list', { format: 'xlsx' })">{{ t("coachpay.runs.listXlsx") }}</button>
          <button type="button" :disabled="busy" @click="file('/list', { format: 'csv' })">{{ t("coachpay.runs.listCsv") }}</button>
          <button v-if="detail.items.length" type="button" :disabled="busy" @click="file('/statements')">{{ t("coachpay.runs.statements") }}</button>
          <button v-if="detail.status === 'final' && detail.may_send" type="button" :disabled="busy" @click="send">{{ t("coachpay.runs.send") }}</button>
        </div>
        <p v-if="sent" class="muted">{{ sent }}</p>
        <p v-if="detail.status === 'final' && !detail.may_send" class="muted small">{{ t("coachpay.runs.sendNeeds") }}</p>
        <template v-if="detail.status === 'final'">
          <form v-if="cancelling" class="stack" @submit.prevent="cancel">
            <p class="note warn">{{ t("coachpay.runs.cancelWarn") }}</p>
            <label class="field"><span>{{ t("coachpay.runs.reason") }}</span><input v-model="cancelReason" maxlength="500" required /></label>
            <div class="actions">
              <button type="submit" class="primary danger" :disabled="busy || !cancelReason.trim()">{{ t("coachpay.runs.cancelConfirm") }}</button>
              <button type="button" @click="cancelling = false">{{ t("common.cancel") }}</button>
            </div>
          </form>
          <div v-else class="actions">
            <button type="button" class="danger" @click="cancelling = true">{{ t("coachpay.runs.cancel") }}</button>
          </div>
        </template>
      </div>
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
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}
.runs,
.items {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 12px;
}
.run,
.item-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 4px 12px;
  width: 100%;
  white-space: normal;
  text-align: left;
  background: var(--panel);
}
.item-head {
  border: 0;
  padding: 0;
  min-height: 0;
}
.item-head strong:last-child,
.run .num {
  margin-left: auto;
}
.item-head strong:first-child,
.run span:first-child {
  min-width: 0;
  overflow-wrap: anywhere;
}
@media (max-width: 479px) {
  /* two lines: the period and its state, then the sum and the people */
  .run {
    display: grid;
    grid-template-columns: 1fr auto;
    justify-items: start;
    padding-block: 8px;
  }
  .run .num {
    margin-left: 0;
  }
}
.item {
  min-width: 0;
  overflow-wrap: anywhere;
}
.unpaid {
  margin: 4px 0 0;
  padding-left: 18px;
}
.run.active {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.badge {
  font-size: 0.8rem;
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--panel2);
}
.badge.final {
  color: var(--accent-text, var(--accent));
}
.badge.cancelled {
  color: var(--warn);
}
.total {
  margin-left: 8px;
}
.warnings {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin: 0;
}
.warn {
  color: var(--warn);
}
.grow {
  flex: 1;
}
.lines td {
  overflow-wrap: anywhere;
}
button.link {
  border: 0;
  background: none;
  padding: 0 0 0 6px;
  min-height: 0;
  color: var(--accent-text, var(--accent));
  text-decoration: underline;
}
</style>
