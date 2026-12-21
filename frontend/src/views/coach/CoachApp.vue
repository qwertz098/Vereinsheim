<script setup lang="ts">
// The coach's personal link (/coach#<token>): one page for the phone with the attendance lists of the groups the
// coach leads today, their address book, messages to them, statistics, and the website part. Installable as an app
// (manifest and service worker: backend/app/pwa.py, public/coach-sw.js); the link stays on this device
// (coachLink.ts).
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { coachPin, coachToken, forgetCoach, registerCoachWorker, rememberPin } from "../../coachLink";
import { formatDay } from "../../dates";
import CoachAttendance from "./CoachAttendance.vue";
import CoachBook from "./CoachBook.vue";
import CoachMessages from "./CoachMessages.vue";
import CoachStats from "./CoachStats.vue";
import CoachWebsite from "./CoachWebsite.vue";
import type { CoachAuth, CoachStart } from "./types";

type Tab = "attendance" | "book" | "messages" | "stats" | "website";
const { t, locale } = useI18n();
const auth = ref<CoachAuth>({ token: coachToken(useRouter()), pin: coachPin() });
const start = ref<CoachStart | null>(null);
const state = ref<"loading" | "ready" | "pin" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const pinInput = ref("");
const pinError = ref<unknown>(null);
const tab = ref<Tab>("attendance");
const confirmForget = ref(false);

const tabs = computed<Tab[]>(() => {
  const s = start.value;
  if (!s) return [];
  const out: Tab[] = [];
  if (s.attendance) out.push("attendance", "book");
  if (s.messages) out.push("messages");
  if (s.attendance) out.push("stats");
  if (s.website) out.push("website");
  return out;
});

async function load(): Promise<void> {
  if (!auth.value.token) {
    state.value = "invalid";
    return;
  }
  try {
    start.value = await api.post<CoachStart>("/public/coach/start", { ...auth.value });
    if (!tabs.value.includes(tab.value)) tab.value = tabs.value[0] ?? "attendance";
    state.value = "ready";
    registerCoachWorker();
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      if (auth.value.pin) pinError.value = err;
      rememberPin("");
      auth.value = { ...auth.value, pin: "" };
      state.value = "pin";
    } else if (err instanceof ApiError && err.status === 404) {
      await forgetCoach();
      state.value = "invalid";
    } else if (err instanceof ApiError && err.status === 429 && state.value === "pin") {
      pinError.value = err;
    } else {
      loadError.value = err;
      state.value = "failed";
    }
  }
}

async function sendPin(): Promise<void> {
  pinError.value = null;
  auth.value = { ...auth.value, pin: pinInput.value.trim() };
  rememberPin(auth.value.pin);
  pinInput.value = "";
  await load();
}

async function forget(): Promise<void> {
  await forgetCoach();
  auth.value = { token: "", pin: "" };
  start.value = null;
  state.value = "invalid";
}

onMounted(load);
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card stack">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("coachApp.invalid") }}</p>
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
      <div class="actions"><button class="primary" type="button" @click="load">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="start" class="stack">
      <h1>{{ t("homepage.coach.hello", [start.first_name]) }}</h1>
      <nav class="coach-tabs" :aria-label="t('coachApp.sections')">
        <button v-for="name in tabs" :key="name" type="button" :class="{ active: tab === name }" :aria-current="tab === name ? 'page' : undefined" @click="tab = name">
          {{ t(`coachApp.tabs.${name}`) }}
        </button>
      </nav>
      <CoachAttendance v-if="tab === 'attendance'" :auth="auth" :start="start" />
      <CoachBook v-else-if="tab === 'book'" :auth="auth" :start="start" />
      <CoachMessages v-else-if="tab === 'messages'" :auth="auth" :start="start" />
      <CoachStats v-else-if="tab === 'stats'" :auth="auth" :start="start" />
      <CoachWebsite v-else-if="tab === 'website'" :auth="auth" @invalid="load" />
      <footer class="muted small stack">
        <p v-if="start.expires_at">{{ t("homepage.coaches.until", [formatDay(start.expires_at.slice(0, 10), locale)]) }}</p>
        <p>{{ t("coachApp.install") }}</p>
        <div v-if="confirmForget" class="note warn">
          <p>{{ t("coachApp.confirmForget") }}</p>
          <div class="actions">
            <button type="button" class="danger" @click="forget">{{ t("coachApp.forget") }}</button>
            <button type="button" @click="confirmForget = false">{{ t("common.cancel") }}</button>
          </div>
        </div>
        <button v-else type="button" class="link-button" @click="confirmForget = true">{{ t("coachApp.forget") }}</button>
      </footer>
    </div>
  </PublicFrame>
</template>

<style scoped>
.coach-tabs {
  display: flex;
  gap: 4px;
  overflow-x: auto;
  border-bottom: 1px solid var(--line);
}
.coach-tabs button {
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  background: none;
  white-space: nowrap;
  color: var(--muted);
}
.coach-tabs button.active {
  color: var(--fg);
  border-bottom-color: var(--accent);
}
.small {
  font-size: 0.85rem;
}
.link-button {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
