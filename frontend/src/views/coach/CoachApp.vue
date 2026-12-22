<script setup lang="ts">
// The coach's personal link (/coach#<token>): one page for the phone with the attendance lists of the groups the
// coach leads today, their address book, messages to them, statistics, their competitions, the Sports Badge, the shifts they lead,
// the halls, and the website part. Installable as an app
// (manifest and service worker: backend/app/pwa.py, public/coach-sw.js); the link stays on this device
// (coachLink.ts: stored only once the server took it, replaced only when the coach says so, removed only by
// "Remove from this device"). The start is asked again when the page comes back to the front, after midnight and
// when the link is opened again in this tab.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { addressToken, forgetCoach, openCoach, registerCoachWorker, storedToken, storeLink, type Auth } from "../../coachLink";
import { loadQueue } from "../../coachQueue";
import { formatDay } from "../../dates";
import CoachAttendance from "./CoachAttendance.vue";
import CoachBadges from "./CoachBadges.vue";
import CoachBook from "./CoachBook.vue";
import CoachCompetitions from "./CoachCompetitions.vue";
import CoachHalls from "./CoachHalls.vue";
import CoachMessages from "./CoachMessages.vue";
import CoachPayments from "./CoachPayments.vue";
import CoachQualifications from "./CoachQualifications.vue";
import CoachStats from "./CoachStats.vue";
import CoachTraining from "./CoachTraining.vue";
import CoachWebsite from "./CoachWebsite.vue";
import CoachWorkhours from "./CoachWorkhours.vue";
import type { CoachStart } from "./types";

type Tab = "attendance" | "training" | "book" | "messages" | "stats" | "payments" | "competitions" | "workhours" | "facilities" | "qualifications" | "badges" | "website";
type State = "loading" | "ready" | "pin" | "ask" | "none" | "newInvalid" | "unavailable" | "failed";
const { t, locale } = useI18n();
const auth = ref<Auth>({ token: "", pin: "" });
const candidate = ref(addressToken());
const start = ref<CoachStart | null>(null);
const state = ref<State>("loading");
const loadError = ref<unknown>(null);
const pinInput = ref("");
const pinError = ref<unknown>(null);
const tab = ref<Tab>("attendance");
const training = ref<InstanceType<typeof CoachTraining> | null>(null);
const confirmForget = ref(false);
const hasStored = ref(Boolean(storedToken()));
const waiting = ref(0);

const tabs = computed<Tab[]>(() => {
  const s = start.value;
  if (!s) return [];
  const out: Tab[] = [];
  if (s.attendance) out.push("attendance");
  if (s.training) out.push("training");
  if (s.attendance) out.push("book");
  if (s.messages) out.push("messages");
  if (s.attendance) out.push("stats");
  if (s.payments) out.push("payments");
  if (s.competitions) out.push("competitions");
  if (s.badges) out.push("badges");
  if (s.workhours) out.push("workhours");
  if (s.facilities) out.push("facilities");
  if (s.qualifications) out.push("qualifications");
  if (s.website) out.push("website");
  return out;
});

const statusOf = (err: unknown) => (err instanceof ApiError ? err.status : null);
const callStart = (a: Auth) => api.post<CoachStart>("/public/coach/start", { ...a });

function ready(a: Auth, s: CoachStart): void {
  auth.value = a;
  start.value = s;
  candidate.value = "";
  hasStored.value = true;
  if (!tabs.value.includes(tab.value)) tab.value = tabs.value[0] ?? "attendance";
  state.value = "ready";
  registerCoachWorker();
}

async function load(pin = ""): Promise<void> {
  const opened = await openCoach(candidate.value, pin, callStart, statusOf);
  hasStored.value = Boolean(storedToken());
  switch (opened.state) {
    case "ready":
      ready(opened.auth, opened.start);
      return;
    case "pin":
      auth.value = opened.auth;
      pinError.value = pin ? opened.error : null;
      state.value = "pin";
      return;
    case "ask":
      auth.value = opened.auth;
      start.value = opened.start;
      state.value = "ask";
      return;
    case "failed":
      auth.value = opened.auth;
      if (state.value === "pin") {
        pinError.value = opened.error; // too many tries, a locked link: say so at the PIN
        return;
      }
      loadError.value = opened.error;
      waiting.value = (await loadQueue()).length;
      if (state.value !== "ready") state.value = "failed"; // a reload that failed keeps the page as it is
      return;
    default:
      if (opened.state === "newInvalid") candidate.value = "";
      state.value = opened.state;
  }
}

/** Another part of the page; a plan that is not saved is left only after asking. */
function choose(name: Tab): void {
  if (name === tab.value || (training.value && !training.value.mayLeave())) return;
  tab.value = name;
}

async function sendPin(): Promise<void> {
  pinError.value = null;
  const pin = pinInput.value.trim();
  pinInput.value = "";
  await load(pin);
}

function useNew(): void {
  if (!start.value) return;
  storeLink(auth.value.token, auth.value.pin);
  ready(auth.value, start.value);
}

async function keepStored(): Promise<void> {
  candidate.value = "";
  state.value = "loading";
  await load();
}

async function forget(): Promise<void> {
  await forgetCoach();
  auth.value = { token: "", pin: "" };
  start.value = null;
  hasStored.value = false;
  confirmForget.value = false;
  state.value = "none";
}

// the start again: when the page comes back to the front (a new day, a role changed), after midnight, and when the
// link is opened again in a tab that has the page open already (only the fragment changes: no new page load)
function visible(): void {
  if (document.visibilityState === "visible" && (state.value === "ready" || state.value === "failed")) void load(auth.value.pin);
}
function reopened(): void {
  const token = addressToken();
  if (!token) return;
  candidate.value = token;
  state.value = "loading";
  void load();
}
let midnight: ReturnType<typeof setTimeout> | undefined;
function atMidnight(): void {
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 30);
  midnight = setTimeout(() => {
    if (state.value === "ready") void load(auth.value.pin);
    atMidnight();
  }, next.getTime() - now.getTime());
}

onMounted(async () => {
  document.addEventListener("visibilitychange", visible);
  window.addEventListener("hashchange", reopened);
  atMidnight();
  await load();
});
onBeforeUnmount(() => {
  document.removeEventListener("visibilitychange", visible);
  window.removeEventListener("hashchange", reopened);
  clearTimeout(midnight);
});
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'none'" class="card stack">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("coachApp.none") }}</p>
    </div>
    <div v-else-if="state === 'newInvalid'" class="card stack">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("coachApp.newInvalid") }}</p>
      <div v-if="hasStored" class="actions"><button class="primary" type="button" @click="keepStored">{{ t("coachApp.keepStored") }}</button></div>
    </div>
    <div v-else-if="state === 'unavailable'" class="card stack">
      <h1>{{ t("coachApp.unavailableTitle") }}</h1>
      <p>{{ t("coachApp.unavailable") }}</p>
      <div class="actions">
        <button class="primary" type="button" @click="load()">{{ t("common.retry") }}</button>
      </div>
    </div>
    <div v-else-if="state === 'ask'" class="card stack">
      <h1>{{ t("coachApp.askTitle") }}</h1>
      <p>{{ t("coachApp.ask", [start?.first_name ?? ""]) }}</p>
      <div class="actions">
        <button class="primary" type="button" @click="useNew">{{ t("coachApp.useNew") }}</button>
        <button type="button" @click="keepStored">{{ t("coachApp.keepStored") }}</button>
      </div>
    </div>
    <form v-else-if="state === 'pin'" class="card stack" @submit.prevent="sendPin">
      <h1>{{ t("coachApp.pinTitle") }}</h1>
      <p class="muted">{{ t("coachApp.pinIntro") }}</p>
      <ErrorNote :error="pinError" />
      <label class="field">
        <span>{{ t("coachApp.pin") }}</span>
        <input v-model="pinInput" type="password" inputmode="numeric" autocomplete="off" pattern="[0-9]{4,8}" maxlength="8" required />
      </label>
      <div class="actions"><button class="primary" type="submit">{{ t("coachApp.unlock") }}</button></div>
    </form>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="loadError" />
      <p v-if="waiting" class="note warn">{{ t("coachApp.waiting", [waiting], waiting) }}</p>
      <p class="muted">{{ t("coachApp.offlineStart") }}</p>
      <div class="actions"><button class="primary" type="button" @click="load(auth.pin)">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="start" class="stack">
      <h1>{{ t("homepage.coach.hello", [start.first_name]) }}</h1>
      <nav class="coach-tabs" :aria-label="t('coachApp.sections')">
        <button v-for="name in tabs" :key="name" type="button" :class="{ active: tab === name }" :aria-current="tab === name ? 'page' : undefined" @click="choose(name)">
          {{ t(`coachApp.tabs.${name}`) }}
        </button>
      </nav>
      <!-- keyed by the day: after midnight the parts load anew (the training by itself, an unsaved plan stays) -->
      <CoachAttendance v-if="tab === 'attendance'" :key="`a${start.today}`" :auth="auth" :start="start" />
      <CoachTraining v-else-if="tab === 'training'" ref="training" :auth="auth" :start="start" />
      <CoachBook v-else-if="tab === 'book'" :key="`b${start.today}`" :auth="auth" :start="start" />
      <CoachMessages v-else-if="tab === 'messages'" :key="`m${start.today}`" :auth="auth" :start="start" />
      <CoachStats v-else-if="tab === 'stats'" :key="`s${start.today}`" :auth="auth" :start="start" />
      <CoachPayments v-else-if="tab === 'payments'" :key="`p${start.today}`" :auth="auth" :start="start" />
      <CoachCompetitions v-else-if="tab === 'competitions'" :key="`c${start.today}`" :auth="auth" :start="start" />
      <CoachBadges v-else-if="tab === 'badges'" :key="`g${start.today}`" :auth="auth" :start="start" />
      <CoachWorkhours v-else-if="tab === 'workhours'" :key="`w${start.today}`" :auth="auth" />
      <CoachHalls v-else-if="tab === 'facilities'" :key="`f${start.today}`" :auth="auth" :start="start" />
      <CoachQualifications v-else-if="tab === 'qualifications'" :key="`q${start.today}`" :auth="auth" />
      <CoachWebsite v-else-if="tab === 'website'" :auth="auth" @invalid="load(auth.pin)" />
    </div>
    <footer v-if="hasStored && state !== 'loading'" class="muted small stack coach-foot">
      <p v-if="state === 'ready' && start?.expires_at">{{ t("homepage.coaches.until", [formatDay(start.expires_at.slice(0, 10), locale)]) }}</p>
      <p v-if="state === 'ready'">{{ t("coachApp.install") }}</p>
      <ConfirmBox v-if="confirmForget" :text="t('coachApp.confirmForget')" :yes="t('coachApp.forget')" danger @yes="forget" @no="confirmForget = false" />
      <button v-else type="button" class="link-button" @click="confirmForget = true">{{ t("coachApp.forget") }}</button>
    </footer>
  </PublicFrame>
</template>

<style scoped>
/* rows, not one that scrolls sideways: with many modules a coach would not see that there is more */
.coach-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  padding-bottom: 4px;
  border-bottom: 1px solid var(--line);
}
.coach-tabs button {
  padding: 0 10px;
  border: 0;
  background: none;
  color: var(--muted);
}
.coach-tabs button.active {
  background: var(--accent-soft);
  color: var(--fg);
}
@media (max-width: 719px) {
  /* equal columns, so the rows do not end anywhere */
  .coach-tabs {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
  }
  .coach-tabs button {
    padding: 0 4px;
    font-size: 0.9rem;
  }
}
.small {
  font-size: 0.85rem;
}
.coach-foot {
  margin-top: 16px;
}
.link-button {
  border: 0;
  background: none;
  padding: 0;
  min-height: 40px;
  justify-content: flex-start;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
