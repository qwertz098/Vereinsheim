<script setup lang="ts">
// The members' area (/my, module "memberarea"): signing in with a personal link (/my#<token>), a link that works once
// (/my#once=<token>, asked first: mail programs open links to check them), a password or a link by e-mail; then the
// start, one's data, the club's dates, pages of other modules (parts.ts) and the own access. The sign-in itself is an
// HttpOnly cookie this page never sees. Made for the phone.
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, ApiError, whenMemberSignedOut } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import SectionTabs from "../../components/SectionTabs.vue";
import { useAction } from "../../composables";
import MyAccess from "./MyAccess.vue";
import MyData from "./MyData.vue";
import MyDates from "./MyDates.vue";
import MyStart from "./MyStart.vue";
import { PARTS } from "./parts";
import SignIn from "./SignIn.vue";
import type { Options, Start } from "./types";

const ONCE = "once=";
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, busy, run } = useAction();
const state = ref<"loading" | "off" | "sign-in" | "once" | "in" | "failed">("loading");
const start = ref<Start | null>(null);
const options = ref<Options | null>(null);
const problem = ref<unknown>(null); // why the sign-in shows: a link that no longer works, nothing to see
let once = "";
const stay = ref(false);

const pages = Object.fromEntries(Object.entries(PARTS).map(([key, p]) => [key, defineAsyncComponent(p.page)]));
const tabs = computed(() => ["start", "data", ...(start.value?.dates ? ["dates"] : []),
  ...Object.keys(start.value?.parts ?? {}).filter((key) => key in PARTS), "access"]);
const tab = computed(() => (typeof route.params.tab === "string" && tabs.value.includes(route.params.tab) ? route.params.tab : "start"));
const concerned = computed(() => (start.value?.people ?? []).filter((p) => start.value?.parts[tab.value]?.includes(p.id)));

async function askSignIn(why: unknown = null): Promise<void> {
  start.value = null;
  // another problem than the usual "please sign in" is told
  problem.value = why instanceof ApiError && why.code === "ma_sign_in" ? null : why;
  try {
    options.value = await api.get<Options>("/public/my/options");
    state.value = "sign-in";
  } catch (err) {
    state.value = err instanceof ApiError && err.status === 404 ? "off" : "failed";
    problem.value = err;
  }
}

async function load(): Promise<void> {
  try {
    start.value = await api.get<Start>("/public/my/start");
    problem.value = null;
    state.value = "in";
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 404)) await askSignIn(err);
    else {
      problem.value = err;
      state.value = "failed";
    }
  }
}

async function open(token: string, keep = true): Promise<void> {
  try {
    await api.post("/public/my/open", { token, stay: keep });
  } catch (err) {
    // no connection or a server just starting: the link is still good, "try again" uses it
    if (err instanceof ApiError && (err.status === 0 || err.status >= 500)) {
      pending = { token, keep };
      problem.value = err;
      state.value = "failed";
    } else await stillIn(err);
    return;
  }
  await load();
}

/** A link that no longer works, on a device that is signed in all the same: the note stands above the start. */
async function stillIn(why: unknown): Promise<void> {
  try {
    start.value = await api.get<Start>("/public/my/start");
    problem.value = why;
    state.value = "in";
  } catch {
    await askSignIn(why);
  }
}

let pending: { token: string; keep: boolean } | null = null;
/** A token in the address is taken out at once, so it is on no screenshot and not in the history. */
async function arrive(): Promise<void> {
  const token = window.location.hash.slice(1);
  if (!token) return;
  state.value = "loading";
  problem.value = null;
  await router.replace({ hash: "" });
  if (token.startsWith(ONCE)) {
    once = token.slice(ONCE.length);
    state.value = "once";
  } else await open(token);
}
async function retry(): Promise<void> {
  state.value = "loading";
  const link = pending;
  pending = null;
  await (link ? open(link.token, link.keep) : load());
}
const useOnce = () => run(() => open(once, stay.value));
const signOut = () =>
  run(async () => {
    await api.post("/public/my/logout");
    await askSignIn();
    await router.replace({ name: "my" });
  });

watch(tab, () => (problem.value = null)); // the note was read

let here = true;
whenMemberSignedOut(() => {
  // expired, blocked or nothing to see meanwhile: asking again for the start tells which
  if (!here || state.value !== "in") return;
  state.value = "loading";
  void load();
});
onBeforeUnmount(() => (here = false));
onMounted(() => (window.location.hash ? arrive() : load()));
// a new page: a screen reader reads its heading, and Tab goes on from there
let seen = false;
watch([state, tab], async () => {
  if (state.value === "loading") return;
  if (!seen) {
    seen = true; // the first look at the page: the browser reads it from the top
    return;
  }
  await nextTick();
  const h1 = document.querySelector<HTMLElement>("main h1");
  h1?.setAttribute("tabindex", "-1");
  h1?.focus({ preventScroll: true });
});
watch(() => route.hash, (hash) => hash && void arrive()); // another link opened in the same tab
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted" role="status">…</p>
    <div v-else-if="state === 'off'" class="card"><p>{{ t("my.off") }}</p></div>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="problem" />
      <div class="actions"><button class="primary" type="button" @click="retry">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="state === 'once'" class="card stack">
      <h1>{{ t("my.onceTitle") }}</h1>
      <p>{{ t("my.onceText") }}</p>
      <label class="check"><input v-model="stay" type="checkbox" /> {{ t("my.stay") }}</label>
      <div class="actions"><button class="primary" type="button" :disabled="busy" @click="useOnce">{{ t("my.signIn") }}</button></div>
    </div>
    <SignIn v-else-if="state === 'sign-in' && options" :options="options" :problem="problem" @done="load" />
    <template v-else-if="start">
      <SectionTabs page="my" :tabs="tabs" :active="tab" />
      <ErrorNote :error="error ?? (tab === 'start' ? problem : null)" />
      <MyStart v-if="tab === 'start'" :start="start" />
      <MyData v-else-if="tab === 'data'" :people="start.people" />
      <MyDates v-else-if="tab === 'dates'" />
      <MyAccess v-else-if="tab === 'access'" :busy="busy" @changed="load" @sign-out="signOut" />
      <component :is="pages[tab]" v-else :people="concerned" />
    </template>
  </PublicFrame>
</template>

<style scoped>
:deep(h1:focus) {
  outline: none; /* focused by the page, not by the reader */
}
</style>
