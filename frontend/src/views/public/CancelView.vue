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
  outcome: "leave" | "withdraw"; // withdraw: the membership has not begun and never takes effect
  left_on: string | null;
  joined_on: string;
  minor: boolean; // a parent or guardian cancels and signs
}

const KIND = "cancel";
const { t, locale } = useI18n();
const token = linkToken(KIND, useRouter());
const page = ref<Page | null>(null);
const state = ref<"loading" | "form" | "sent" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const signature = ref<Signature | null>(null);
const reason = ref("");
const signer = ref("");
const asking = ref(false); // the confirmation in the form (no browser dialog, like the administration)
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

function question(p: Page): string {
  return p.outcome === "withdraw" ? t("cancel.confirmWithdraw", [formatDay(p.joined_on, locale.value)]) : t("cancel.confirm", [formatDay(p.left_on, locale.value)]);
}

async function send(): Promise<void> {
  const p = page.value;
  if (!p) return;
  if (!asking.value) {
    asking.value = true; // first ask in the form, then send
    return;
  }
  asking.value = false;
  const done = await run(() =>
    api.post<Page>("/public/cancel/submit", { token, signature: signature.value, signed_by: signer.value.trim(), reason: reason.value }),
  );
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
      <p v-if="page.outcome === 'withdraw'">{{ t("cancel.doneWithdraw", [formatDay(page.joined_on, locale)]) }}</p>
      <p v-else>{{ t("cancel.done", [formatDay(page.left_on, locale)]) }}</p>
    </div>
    <form v-else-if="page" class="stack" @submit.prevent="send">
      <h1>{{ t("cancel.title", [page.club]) }}</h1>
      <p v-if="page.outcome === 'withdraw'">{{ t("cancel.introWithdraw", [page.first_name, formatDay(page.joined_on, locale)]) }}</p>
      <p v-else>{{ t("cancel.intro", [page.first_name, formatDay(page.left_on, locale)]) }}</p>
      <section class="card stack">
        <label class="field"><span>{{ t("cancel.reason") }}</span><textarea v-model="reason" rows="3" maxlength="1000" /></label>
        <label class="field">
          <span>{{ page.minor ? t("cancel.guardianName") : t("join.signer") }}</span>
          <input v-model="signer" required maxlength="200" autocomplete="name" />
        </label>
        <p v-if="page.minor" class="muted">{{ t("cancel.minorHint", [page.first_name]) }}</p>
        <SignaturePad v-model="signature" :label="page.minor ? t('join.signGuardian') : t('join.sign')" :name="signer" />
      </section>
      <ErrorNote :error="error" :labels="{ signed_by: t('join.signer'), signature: t('join.sign') }" />
      <div v-if="asking" class="confirm-box" role="alert">
        <p>{{ question(page) }}</p>
        <div class="actions">
          <button class="primary danger" type="submit" :disabled="busy || !signature || !signer.trim()">{{ t("cancel.confirmYes") }}</button>
          <button type="button" @click="asking = false">{{ t("cancel.keep") }}</button>
        </div>
      </div>
      <div v-else class="actions"><button class="primary danger" type="submit" :disabled="busy || !signature || !signer.trim()">{{ page.outcome === "withdraw" ? t("cancel.sendWithdraw") : t("cancel.send") }}</button></div>
    </form>
  </PublicFrame>
</template>

<style scoped>
.confirm-box {
  padding: 10px;
  border-radius: var(--radius);
  background: var(--panel2);
}
.confirm-box p {
  margin: 0 0 8px;
}
</style>
