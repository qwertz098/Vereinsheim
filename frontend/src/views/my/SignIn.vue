<script setup lang="ts">
// Signing in to the members' area with a password or by asking for a link by e-mail, as the club allows. The answer to
// an e-mail address is always the same, so nobody learns who is a member.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import type { Options } from "./types";

defineProps<{ options: Options; problem: unknown }>();
const emit = defineEmits<{ done: [] }>();
const { t } = useI18n();
const login = ref("");
const password = ref("");
const stay = ref(false);
const email = ref("");
const sent = ref(false);
const { error, busy, run } = useAction();
const mail = useAction();

const signIn = () =>
  run(async () => {
    await api.post("/public/my/login", { login: login.value.trim(), password: password.value, stay: stay.value });
    emit("done");
  });
const lookAround = () =>
  run(async () => {
    await api.post("/public/my/demo");
    emit("done");
  });
const send = () =>
  mail.run(async () => {
    sent.value = false;
    await api.post("/public/my/mail-link", { email: email.value.trim() });
    sent.value = true;
  });
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.signInTitle") }}</h1>
    <ErrorNote :error="problem" />
    <div v-if="options.demo" class="card stack">
      <p>{{ t("my.demoText") }}</p>
      <ErrorNote :error="error" />
      <div class="actions"><button type="button" class="primary" :disabled="busy" @click="lookAround">{{ t("my.demo") }}</button></div>
    </div>
    <form v-if="options.login" class="card stack" @submit.prevent="signIn">
      <label class="field"><span>{{ t("my.login") }}</span><input v-model="login" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" inputmode="email" required maxlength="200" /></label>
      <label class="field"><span>{{ t("my.password") }}</span><input v-model="password" type="password" autocomplete="current-password" required maxlength="200" /></label>
      <label class="check"><input v-model="stay" type="checkbox" /> {{ t("my.stay") }}</label>
      <ErrorNote :error="error" />
      <div class="actions"><button type="submit" class="primary" :disabled="busy">{{ t("my.signIn") }}</button></div>
    </form>
    <form v-if="options.mail" class="card stack" @submit.prevent="send">
      <h2>{{ t("my.byMail") }}</h2>
      <p class="muted">{{ t("my.byMailText") }}</p>
      <label class="field"><span>{{ t("my.email") }}</span><input v-model="email" type="email" autocomplete="email" required maxlength="200" @input="sent = false" /></label>
      <ErrorNote :error="mail.error.value" />
      <p v-if="sent" class="note ok" role="status">{{ t("my.linkSent") }}</p>
      <div class="actions"><button type="submit" :class="{ primary: !options.login }" :disabled="mail.busy.value || sent">{{ t("my.sendLink") }}</button></div>
    </form>
    <p v-if="!options.demo" :class="options.login || options.mail ? 'muted' : 'card'">{{ options.login || options.mail ? t("my.linkHint") : t("my.linkOnly") }}</p>
  </div>
</template>
