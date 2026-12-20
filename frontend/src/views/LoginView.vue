<script setup lang="ts">
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import ErrorNote from "../components/ErrorNote.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import { signIn } from "../session";
import { look } from "../theme";

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const login = ref("");
const password = ref("");
const busy = ref(false);
const error = ref<unknown>(null);
const unreachable = route.query.unreachable === "1";

async function submit(): Promise<void> {
  busy.value = true;
  error.value = null;
  try {
    await signIn(login.value, password.value);
    const next = typeof route.query.next === "string" && route.query.next.startsWith("/admin") ? route.query.next : "/admin";
    await router.replace(next);
  } catch (err) {
    error.value = err;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <main class="login">
    <form class="card stack" @submit.prevent="submit">
      <div class="head">
        <h1>{{ look.short_name || look.name || "Vereinsheim" }}</h1>
        <LanguageSwitch />
      </div>
      <p v-if="unreachable" class="note">{{ t("login.unreachable") }}</p>
      <template v-else>
        <label class="field">
          <span>{{ t("login.login") }}</span>
          <input v-model="login" autocomplete="username" required autofocus />
        </label>
        <label class="field">
          <span>{{ t("login.password") }}</span>
          <input v-model="password" type="password" autocomplete="current-password" required />
        </label>
        <ErrorNote :error="error" />
        <button class="primary" type="submit" :disabled="busy">{{ t("login.submit") }}</button>
      </template>
    </form>
  </main>
</template>

<style scoped>
.login {
  max-width: 380px;
  margin: 10vh auto;
  padding: 0 16px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.head h1 {
  margin: 0;
}
</style>
