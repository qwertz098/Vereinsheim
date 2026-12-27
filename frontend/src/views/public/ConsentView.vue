<script setup lang="ts">
// A member confirms the current texts through a personal link (/consent#<token>).
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ConsentTexts, { type PublicText } from "../../components/ConsentTexts.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";
import { loadPortalTexts, portalHtml } from "../../portalTexts";
import { forgetLink, linkToken } from "../../publicLink";

const KIND = "consent";
const { t } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<{ first_name: string; texts: PublicText[] } | null>(null);
const state = ref<"loading" | "form" | "sent" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const answers = reactive<Record<number, boolean | null>>({});
const { error, busy, run } = useAction();

async function load(): Promise<void> {
  state.value = "loading";
  loadError.value = null;
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    page.value = await api.post("/public/consent/page", { token });
    for (const text of page.value?.texts ?? []) if (!(text.id in answers)) answers[text.id] = text.agreed;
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

onMounted(() => {
  void loadPortalTexts();
  void load();
});

async function send(): Promise<void> {
  await run(() => api.post("/public/consent/answer", { token, answers: Object.fromEntries(Object.entries(answers).filter(([, v]) => v !== null)) }));
  if (!error.value) {
    forgetLink(KIND);
    state.value = "sent";
  } else if (error.value instanceof ApiError && error.value.code === "consent_outdated") {
    for (const key of Object.keys(answers)) delete answers[Number(key)];
    await load();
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
    <div v-else-if="state === 'sent'" class="card">
      <h1>{{ t("consents.thanks") }}</h1>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div class="prose" v-html="portalHtml('own_consent_done')" />
    </div>
    <form v-else-if="page" class="stack" @submit.prevent="send">
      <h1>{{ t("consents.hello", [page.first_name]) }}</h1>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
      <div class="muted prose" v-html="portalHtml('own_consent_intro')" />
      <ConsentTexts :texts="page.texts" :answers="answers" />
      <ErrorNote :error="error" />
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("consents.send") }}</button></div>
    </form>
  </PublicFrame>
</template>
