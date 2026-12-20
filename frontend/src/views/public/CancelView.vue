<script setup lang="ts">
// A member cancels the membership through a personal link the club made (/cancel#<token>) and signs on screen.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import SignaturePad, { type Signature } from "../../components/SignaturePad.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { forgetLink, linkToken } from "../../publicLink";

interface Page {
  club: string;
  first_name: string;
  left_on: string;
}

const KIND = "cancel";
const { t, locale } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<Page | null>(null);
const state = ref<"loading" | "form" | "sent" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const signature = ref<Signature | null>(null);
const reason = ref("");
const { error, busy, run } = useAction();

async function load(): Promise<void> {
  state.value = "loading";
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    page.value = await api.post<Page>("/public/cancel/page", { token });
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
  if (!confirm(t("cancel.confirm", [formatDay(page.value?.left_on ?? "", locale.value)]))) return;
  const done = await run(() => api.post<Page>("/public/cancel/submit", { token, signature: signature.value, reason: reason.value }));
  if (done) {
    page.value = done;
    forgetLink(KIND);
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
    <div v-else-if="state === 'sent' && page" class="card">
      <h1>{{ t("cancel.doneTitle") }}</h1>
      <p>{{ t("cancel.done", [formatDay(page.left_on, locale)]) }}</p>
    </div>
    <form v-else-if="page" class="stack" @submit.prevent="send">
      <h1>{{ t("cancel.title", [page.club]) }}</h1>
      <p>{{ t("cancel.intro", [page.first_name, formatDay(page.left_on, locale)]) }}</p>
      <section class="card stack">
        <label class="field"><span>{{ t("cancel.reason") }}</span><textarea v-model="reason" rows="3" maxlength="1000" /></label>
        <SignaturePad v-model="signature" :label="t('join.sign')" />
      </section>
      <ErrorNote :error="error" />
      <div class="actions"><button class="primary danger" type="submit" :disabled="busy || !signature">{{ t("cancel.send") }}</button></div>
    </form>
  </PublicFrame>
</template>
