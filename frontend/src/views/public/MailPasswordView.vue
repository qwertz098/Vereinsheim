<script setup lang="ts">
// A volunteer chooses the password of their club mailbox through a personal link (/mail-password#<token>).
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";
import { forgetLink, linkToken } from "../../publicLink";

const KIND = "mail_password";
const { t } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<{ address: string; min_length: number; max_length: number } | null>(null);
const state = ref<"loading" | "form" | "sent" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const password = ref("");
const again = ref("");
const { error, busy, run } = useAction();

async function load(): Promise<void> {
  state.value = "loading";
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    page.value = await api.post("/public/mail/password/page", { token });
    state.value = "form";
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

async function send(): Promise<void> {
  await run(() => api.post("/public/mail/password", { token, password: password.value }));
  if (!error.value) {
    forgetLink(KIND);
    password.value = again.value = "";
    state.value = "sent";
  }
}
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("join.invalid") }}</p>
    </div>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="loadError" />
      <div class="actions"><button class="primary" type="button" @click="load">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="state === 'sent' && page" class="card stack">
      <h1>{{ t("mailPassword.done") }}</h1>
      <p>{{ t("mailPassword.doneText", [page.address]) }}</p>
    </div>
    <form v-else-if="page" class="card stack" @submit.prevent="send">
      <h1>{{ t("mailPassword.title") }}</h1>
      <p>{{ t("mailPassword.intro", [page.address]) }}</p>
      <input type="email" :value="page.address" autocomplete="username" hidden readonly />
      <label class="field">
        <span>{{ t("mailPassword.new", [page.min_length]) }}</span>
        <input v-model="password" type="password" autocomplete="new-password" required :minlength="page.min_length" />
      </label>
      <p v-if="password.length > page.max_length" class="note error">{{ t("mailPassword.tooLong", [page.max_length]) }}</p>
      <label class="field">
        <span>{{ t("mailPassword.again") }}</span>
        <input v-model="again" type="password" autocomplete="new-password" required />
      </label>
      <p v-if="again && again !== password" class="note error">{{ t("mailPassword.differ") }}</p>
      <ErrorNote :error="error" />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy || password !== again || password.length > page.max_length">{{ t("mailPassword.save") }}</button>
      </div>
    </form>
  </PublicFrame>
</template>
