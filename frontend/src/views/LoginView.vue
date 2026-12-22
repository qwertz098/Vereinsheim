<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, ApiError } from "../api";
import BrandMark from "../components/BrandMark.vue";
import ErrorNote from "../components/ErrorNote.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import MadeWith from "../components/MadeWith.vue";
import { useAction } from "../composables";
import { setUp, signIn } from "../session";
import { look, shownName } from "../theme";

const { t, locale } = useI18n();
// the desktop app: the help says how to get in again (docs/ops/desktop.md)
const forgotUrl = computed(() => (locale.value === "de" ? "/help/de/ops/desktop/#passwort" : "/help/ops/desktop/#password"));
const route = useRoute();
const router = useRouter();
const wide = ref(false);
const state = ref<"loading" | "login" | "setup" | "unreachable" | "reopen">("loading");
const login = ref("");
const name = ref("");
const password = ref("");
const repeat = ref("");
const mismatch = ref(false);
const { busy, error, run } = useAction();

onMounted(async () => {
  // Ask the server each time: the same page shows the sign-in on the administration site and a hint elsewhere.
  try {
    const { needs_setup, reopen } = await api.get<{ needs_setup: boolean; reopen: boolean }>("/auth/setup");
    state.value = reopen ? "reopen" : needs_setup ? "setup" : "login";
  } catch (err) {
    state.value = err instanceof ApiError && err.status === 404 ? "unreachable" : "login";
  }
});

async function goOn(): Promise<void> {
  if (state.value === "setup") {
    // a new club: straight into the guided set-up (it can be left at any time)
    const guide = await api.post<{ id: number }>("/guides", { kind: "setup" }).catch(() => null);
    if (guide) return void (await router.replace({ name: "guide", params: { id: guide.id } }));
  }
  const next = typeof route.query.next === "string" && route.query.next.startsWith("/admin") ? route.query.next : "/admin";
  await router.replace(next);
}

async function submit(): Promise<void> {
  mismatch.value = state.value === "setup" && password.value !== repeat.value;
  if (mismatch.value) return;
  await run(() =>
    state.value === "setup" ? setUp(login.value, name.value, password.value) : signIn(look.local ? "local" : login.value, password.value),
  );
  if (!error.value) await goOn();
}
</script>

<template>
  <div class="login">
    <main>
      <form class="card stack" @submit.prevent="submit">
        <div class="head">
          <BrandMark :size="40" @wide="wide = $event" />
          <h1 :class="{ 'name-beside-wide': wide }">{{ shownName() }}</h1>
          <LanguageSwitch />
        </div>
        <template v-if="state === 'unreachable'">
          <p class="note">{{ t("login.unreachable") }}</p>
          <p v-if="look.admin_url">
            {{ t("login.adminAt") }} <a :href="look.admin_url">{{ look.admin_url }}</a>
          </p>
        </template>
        <p v-else-if="state === 'reopen'" class="note">{{ t("login.reopen") }}</p>
        <template v-else-if="state !== 'loading'">
          <p v-if="state === 'setup'" class="note">{{ t("login.setupIntro") }}</p>
          <label v-if="!look.local" class="field">
            <span>{{ t("login.login") }}</span>
            <input v-model="login" autocomplete="username" required autofocus maxlength="200" />
          </label>
          <label v-if="state === 'setup'" class="field">
            <span>{{ t("settings.admins.name") }}</span>
            <input v-model="name" autocomplete="name" maxlength="200" />
          </label>
          <label class="field">
            <span>{{ state === "setup" ? t("settings.admins.password") : t("login.password") }}</span>
            <input
              v-model="password"
              type="password"
              :autocomplete="state === 'setup' ? 'new-password' : 'current-password'"
              :minlength="state === 'setup' ? 10 : undefined"
              required
            />
          </label>
          <label v-if="state === 'setup'" class="field">
            <span>{{ t("common.repeatPassword") }}</span>
            <input v-model="repeat" type="password" autocomplete="new-password" required />
          </label>
          <p v-if="look.local"><a :href="forgotUrl" target="_blank">{{ t("login.localForgot") }}</a></p>
          <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
          <ErrorNote :error="error" />
          <button class="primary" type="submit" :disabled="busy">
            {{ state === "setup" ? t("login.setupSubmit") : t("login.submit") }}
          </button>
        </template>
      </form>
    </main>
    <MadeWith />
  </div>
</template>

<style scoped>
.login {
  max-width: 400px;
  margin: 10vh auto;
  padding: 0 16px;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.head h1 {
  flex: 1 1 auto;
  max-width: calc(100% - 48px);
  margin: 0;
  overflow-wrap: break-word; /* the language goes below before the name breaks */
}
</style>
