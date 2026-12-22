<script setup lang="ts">
// Open items: every claim of the final fee runs with its payment state (filtered by state, name and period), the
// totals, reminders (level 1 or 2, by e-mail, WhatsApp or to print) for the chosen claims, the export, and further claims
// (return fees, charges by hand) waiting for the next run or asked for at once.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, fetchFile, saveFile } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction, useLatest } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { money, toMinor } from "../../money";
import { can } from "../../session";
import type { MemberHit } from "../../types";
import ClaimPanel from "./ClaimPanel.vue";
import type { Claim, ClaimDetail } from "./payments";
import { periodLabel } from "./payments";

interface Page {
  items: Claim[];
  total: number;
  totals: { count: number; amount_cents: number; paid_cents: number; open_cents: number; credit_cents: number; overdue: number };
  pending: number;
}
interface Further {
  id: number;
  member_id: number | null;
  payer_name: string;
  kind: string;
  amount_cents: number;
  note: string;
  created_at: string;
}
interface Job {
  id: number;
  target_id: number;
  status: string;
  done: number;
  total: number;
}

const { t, locale } = useI18n();
const router = useRouter();
const filter = ref({ state: "owed", q: "", period_from: "", period_to: "" });
const page = ref<Page | null>(null);
const chosen = ref<Set<number>>(new Set());
const openId = ref<number | null>(null);
const further = ref<Further[]>([]);
const { error, busy, run } = useAction();
const remind = ref({ level: 1, way: "email" as "email" | "whatsapp" | "print", due_on: "" });
const remindNote = ref<{ text: string; id: number } | null>(null);
const printJob = ref<Job | null>(null);
const exportFormat = ref<"xlsx" | "csv">("xlsx");
const newClaim = ref<{ member: MemberHit | null; amount: string; note: string } | null>(null);
const day = (iso: string) => formatDay(iso, locale.value);

const limit = ref(200); // a page; "Show more" asks for the next ones
const query = () => ({ ...filter.value, period_from: filter.value.period_from || undefined, period_to: filter.value.period_to || undefined });
const search = useLatest(
  () => api.get<Page>("/payments/claims", { ...query(), limit: limit.value }),
  (p) => {
    page.value = p;
    chosen.value = new Set([...chosen.value].filter((id) => p.items.some((c) => c.item_id === id)));
  },
);

async function loadFurther(): Promise<void> {
  further.value = (await api.get<{ items: Further[] }>("/payments/further", { pending: true })).items;
}
onMounted(() => run(async () => Promise.all([search.now(), loadFurther()])));

const owed = (c: Claim) => ["open", "part", "returned"].includes(c.state) && c.open_cents > 0 && !!c.payer_member_id;
const remindable = computed(() => page.value?.items.filter(owed) ?? []);
const allChosen = computed(() => remindable.value.length > 0 && remindable.value.every((c) => chosen.value.has(c.item_id)));
function toggle(id: number): void {
  const next = new Set(chosen.value);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  chosen.value = next;
}
function toggleAll(): void {
  chosen.value = allChosen.value ? new Set() : new Set(remindable.value.map((c) => c.item_id));
}
function chooseDue(): void {
  chosen.value = new Set(remindable.value.filter((c) => c.reminder_due).map((c) => c.item_id));
}
const ofPayer = computed(() => {
  const c = page.value?.items.find((x) => x.item_id === openId.value);
  return c ? (page.value?.items ?? []).filter((x) => x.payer_member_id === c.payer_member_id) : [];
});
function changed(c: ClaimDetail): void {
  const items = page.value?.items;
  const i = items?.findIndex((x) => x.item_id === c.item_id) ?? -1;
  if (items && i >= 0) items[i] = { ...items[i], ...c };
  void search.now();
  void loadFurther();
}

// reminders by e-mail go through the messages; to print they are made in the background and fetched once
let timer: ReturnType<typeof setTimeout> | undefined;
function follow(id: number): void {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      printJob.value = await api.get<Job>(`/jobs/${id}`);
    } catch (err) {
      error.value = err;
      return;
    }
    if (["queued", "running"].includes(printJob.value.status)) follow(id);
  }, 600);
}
const remindQuestion = computed(() =>
  t({ email: "payments.confirmRemindEmail", whatsapp: "payments.confirmRemindWhatsapp", print: "payments.confirmRemindPrint" }[remind.value.way], { n: chosen.value.size, level: remind.value.level }, chosen.value.size),
);
async function sendReminders(): Promise<void> {
  const ids = [...chosen.value];
  if (!ids.length) return;
  await run(async () => {
    const body = { item_ids: ids, level: remind.value.level, way: remind.value.way, due_on: remind.value.due_on || undefined };
    const out = await api.post<{ reminded: number; without_email: number; without_whatsapp: number; skipped_waiting: number; message_id: number | null; job_id: number | null }>("/payments/reminders", body);
    const byWhatsapp = body.way === "whatsapp";
    const without = byWhatsapp ? out.without_whatsapp : out.without_email;
    const waiting = out.skipped_waiting ? ` ${t("payments.remindWaiting", { n: out.skipped_waiting }, out.skipped_waiting)}` : "";
    remindNote.value = out.message_id
      ? { text: t(byWhatsapp ? "payments.remindSentWhatsapp" : "payments.remindSent", { n: out.reminded, without }, out.reminded) + waiting, id: out.message_id }
      : null;
    if (out.job_id) {
      printJob.value = { id: out.job_id, target_id: 0, status: "queued", done: 0, total: ids.length };
      follow(out.job_id);
    }
    chosen.value = new Set();
    await search.now();
  });
}
const savePrint = () =>
  run(async () => {
    if (!printJob.value) return;
    saveFile(await fetchFile(`/payments/files/${printJob.value.target_id}`));
    printJob.value = null;
  });

// the export is made in the background (many claims take a while), then fetched once
const exportJob = ref<Job | null>(null);
let exportTimer: ReturnType<typeof setTimeout> | undefined;
function followExport(id: number): void {
  clearTimeout(exportTimer);
  exportTimer = setTimeout(async () => {
    try {
      exportJob.value = await api.get<Job>(`/jobs/${id}`);
    } catch (err) {
      error.value = err;
      return;
    }
    if (["queued", "running"].includes(exportJob.value.status)) followExport(id);
  }, 500);
}
const exportList = () =>
  run(async () => {
    exportJob.value = await api.post<Job>("/payments/claims/export", { ...query(), format: exportFormat.value });
    followExport(exportJob.value.id);
  });
const saveExport = () =>
  run(async () => {
    if (!exportJob.value) return;
    saveFile(await fetchFile(`/payments/files/${exportJob.value.target_id}`));
    exportJob.value = null;
  });
function more(): void {
  limit.value += 200;
  void search.now();
}

const amountWrong = ref(false);
const createClaim = () =>
  run(async () => {
    const c = newClaim.value;
    if (!c?.member) return;
    const amount = toMinor(c.amount);
    amountWrong.value = amount === null || amount <= 0;
    if (amountWrong.value) return;
    await api.post("/payments/further", { member_id: c.member.id, amount_cents: amount, note: c.note });
    newClaim.value = null;
    await loadFurther();
  });
const dropClaim = (id: number) =>
  run(async () => {
    await api.del(`/payments/further/${id}`);
    await loadFurther();
  });
const requestNow = () =>
  run(async () => {
    if (!further.value.length) return;
    const out = await api.post<{ run_id: number }>("/payments/further/request", { ids: further.value.map((f) => f.id) });
    await loadFurther();
    await router.push({ name: "fees", params: { tab: "runs" }, query: { run: String(out.run_id) } });
  });
const furtherKind = (f: Further) => (f.kind === "return_fee" ? t("payments.further.returnFee", [f.note]) : f.note);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error ?? search.error.value" />
    <form class="card filters" @submit.prevent="search.now()">
      <label class="field">
        <span>{{ t("payments.filter.state") }}</span>
        <select v-model="filter.state" @change="search.now()">
          <option v-for="s in ['owed', 'overdue', 'expected', 'open', 'part', 'returned', 'credit', 'paid', 'written_off', 'carried', 'all']" :key="s" :value="s">
            {{ t(`payments.filter.states.${s}`) }}
          </option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("common.search") }}</span>
        <input v-model="filter.q" type="search" maxlength="100" @input="search.soon()" />
      </label>
      <label class="field">
        <span>{{ t("payments.filter.from") }}</span>
        <input v-model="filter.period_from" type="date" @change="search.now()" />
      </label>
      <label class="field">
        <span>{{ t("payments.filter.to") }}</span>
        <input v-model="filter.period_to" type="date" @change="search.now()" />
      </label>
    </form>

    <p v-if="page" class="totals card">
      <span>{{ t("payments.totals.count", { n: page.totals.count }, page.totals.count) }}</span>
      <span>{{ t("payments.amount") }} <b class="num">{{ money(page.totals.amount_cents, locale) }}</b></span>
      <span>{{ t("payments.paid") }} <b class="num">{{ money(page.totals.paid_cents, locale) }}</b></span>
      <span>{{ t("payments.open") }} <b class="num">{{ money(page.totals.open_cents, locale) }}</b></span>
      <span v-if="page.totals.credit_cents">{{ t("payments.credit") }} <b class="num">{{ money(page.totals.credit_cents, locale) }}</b></span>
      <span v-if="page.totals.overdue" class="warn">{{ t("payments.totals.overdue", { n: page.totals.overdue }, page.totals.overdue) }}</span>
    </p>

    <ClaimPanel v-if="openId" :item-id="openId" :owed-of-payer="ofPayer" @changed="changed" @close="openId = null" />

    <section class="card">
      <p v-if="page && !page.items.length" class="muted">{{ t("payments.none") }}</p>
      <table v-else-if="page" class="list claims">
        <thead>
          <tr>
            <th><input type="checkbox" :checked="allChosen" :disabled="!remindable.length" :aria-label="t('payments.chooseAll')" @change="toggleAll" /></th>
            <th>{{ t("fees.runs.payer") }}</th>
            <th>{{ t("payments.period") }}</th>
            <th class="num">{{ t("payments.amount") }}</th>
            <th class="num">{{ t("payments.open") }}</th>
            <th>{{ t("payments.stateCol") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in page.items" :key="c.item_id" :class="{ chosen: openId === c.item_id }">
            <td><input v-if="owed(c)" type="checkbox" :checked="chosen.has(c.item_id)" :aria-label="t('payments.choose', [c.payer_name])" @change="toggle(c.item_id)" /></td>
            <td>
              <a href="#" class="text" @click.prevent="openId = c.item_id">{{ c.payer_name || t("fees.runs.deletedPerson") }}</a>
              <div class="muted small text">{{ c.names }}</div>
            </td>
            <td :data-label="t('payments.period')">
              {{ periodLabel(c, day) }}
              <span v-if="c.run_kind === 'extra'" class="muted small"> · {{ t("payments.further.short") }}</span>
            </td>
            <td :data-label="t('payments.amount')" class="num">{{ money(c.amount_cents, locale) }}</td>
            <td :data-label="t('payments.open')" class="num">{{ money(c.open_cents, locale) }}</td>
            <td :data-label="t('payments.stateCol')">
              <span class="state" :class="c.state">{{ t(`payments.state.${c.state}`) }}</span>
              <span v-if="c.overdue" class="warn small"> {{ t("payments.overdue") }}</span>
              <span v-if="c.reminder_level" class="muted small"> · {{ t("payments.level", [c.reminder_level]) }}</span>
              <span v-if="c.reminder_due" class="muted small"> · {{ t("payments.reminderDue") }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="page && page.total > page.items.length" class="actions">
        <span class="muted small">{{ t("payments.shown", [page.items.length, page.total]) }}</span>
        <button type="button" @click="more">{{ t("payments.more") }}</button>
      </div>
    </section>

    <section v-if="remindable.length" class="card stack">
      <h2>{{ t("payments.reminders") }}</h2>
      <p class="muted small">{{ t("payments.remindHint") }}</p>
      <div class="actions bottom">
        <button type="button" @click="chooseDue">{{ t("payments.chooseDue") }}</button>
        <label class="field">
          <span>{{ t("payments.levelLabel") }}</span>
          <select v-model.number="remind.level">
            <option :value="1">{{ t("payments.level", [1]) }}</option>
            <option :value="2">{{ t("payments.level", [2]) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("payments.remindBy") }}</span>
          <select v-model="remind.way">
            <option value="email">{{ t("payments.remindWay.email") }}</option>
            <option value="whatsapp">{{ t("payments.remindWay.whatsapp") }}</option>
            <option value="print">{{ t("payments.remindWay.print") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("payments.payBy") }}</span>
          <input v-model="remind.due_on" type="date" :min="todayIso()" />
        </label>
        <DeleteButton
          :label="t('payments.remindChosen', { n: chosen.size }, chosen.size)"
          :question="remindQuestion"
          tone="primary"
          :busy="busy || !chosen.size || (remind.way !== 'print' && !can('messages'))"
          @confirm="sendReminders"
        />
      </div>
      <p v-if="remind.way !== 'print' && !can('messages')" class="muted small">{{ t("fees.runs.requests.noRight") }}</p>
      <p v-if="printJob && ['queued', 'running'].includes(printJob.status)" class="muted" role="status">{{ t("fees.runs.requests.making", [printJob.done, printJob.total]) }}</p>
      <button v-if="printJob?.status === 'done'" type="button" class="primary" :disabled="busy" @click="savePrint">{{ t("fees.runs.requests.save") }}</button>
      <p v-if="remindNote" class="note ok">{{ remindNote.text }} <RouterLink :to="{ name: 'message', params: { id: remindNote.id } }">{{ t("fees.runs.requests.follow") }}</RouterLink></p>
    </section>

    <section class="card actions bottom">
      <label class="field">
        <span>{{ t("payments.export") }}</span>
        <select v-model="exportFormat">
          <option value="xlsx">Excel (XLSX)</option>
          <option value="csv">CSV</option>
        </select>
      </label>
      <button v-if="!exportJob" type="button" :disabled="busy" @click="exportList">{{ t("payments.exportDownload") }}</button>
      <span v-else-if="['queued', 'running'].includes(exportJob.status)" class="muted" role="status">{{ t("payments.exportMaking") }}</span>
      <button v-else-if="exportJob.status === 'done'" type="button" class="primary" :disabled="busy" @click="saveExport">{{ t("fees.runs.requests.save") }}</button>
    </section>

    <section class="card stack">
      <h2>{{ t("payments.further.title") }}</h2>
      <p class="muted small">{{ t("payments.further.hint") }}</p>
      <table v-if="further.length" class="list">
        <tbody>
          <tr v-for="f in further" :key="f.id">
            <td>
              <RouterLink v-if="f.member_id" :to="{ name: 'member', params: { id: f.member_id } }">{{ f.payer_name }}</RouterLink>
              <span v-else>{{ f.payer_name }}</span>
            </td>
            <td>{{ furtherKind(f) }}</td>
            <td class="muted small">{{ formatDay(f.created_at.slice(0, 10), locale) }}</td>
            <td class="num">{{ money(f.amount_cents, locale) }}</td>
            <td><DeleteButton :label="t('common.delete')" :question="t('payments.further.confirmDelete')" :busy="busy" @confirm="dropClaim(f.id)" /></td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">{{ t("payments.further.none") }}</p>
      <div class="actions">
        <DeleteButton v-if="further.length" :label="t('payments.further.requestNow')" :question="t('payments.further.confirmRequest', { n: further.length }, further.length)" tone="" :busy="busy" @confirm="requestNow" />
        <button v-if="!newClaim" type="button" @click="newClaim = { member: null, amount: '', note: '' }">{{ t("payments.further.add") }}</button>
      </div>
      <form v-if="newClaim" class="inline-box stack" @submit.prevent="createClaim">
        <MemberPicker v-if="!newClaim.member" :label="t('payments.further.payer')" @pick="(m) => newClaim && (newClaim.member = m)" />
        <p v-else>{{ newClaim.member.first_name }} {{ newClaim.member.last_name }} <button type="button" class="link" @click="newClaim.member = null">{{ t("common.change") }}</button></p>
        <div class="fields">
          <label class="field">
            <span>{{ t("payments.amount") }}</span>
            <input v-model="newClaim.amount" inputmode="decimal" required :aria-invalid="amountWrong" />
          </label>
          <label class="field">
            <span>{{ t("payments.further.what") }}</span>
            <input v-model="newClaim.note" maxlength="140" required />
          </label>
        </div>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || !newClaim.member">{{ t("common.add") }}</button>
          <button type="button" @click="newClaim = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
    </section>
  </div>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-end;
}
.totals {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 18px;
  margin: 0;
}
.warn {
  color: var(--warn);
}
.small {
  font-size: 0.9rem;
}
.bottom {
  align-items: flex-end;
}
.text {
  overflow-wrap: anywhere;
}
select {
  max-width: 100%;
  min-width: 0;
}
tr.chosen td {
  background: var(--accent-soft);
}
.inline-box {
  padding: 10px;
  border-radius: var(--radius);
  background: var(--panel2);
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
