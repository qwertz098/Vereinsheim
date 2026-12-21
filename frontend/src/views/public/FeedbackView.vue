<script setup lang="ts">
// The participants' anonymous feedback on a training session (/feedback#<token>, module "training"). No name is
// asked; the page keeps a random key of its own in this browser (one answer per device, which can be changed) and the
// token for this tab only. A field people never see catches bots.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";

interface Page {
  group_name: string;
  day: string;
  start_time: string;
  who: string;
  min_age: number;
  rating: number | null;
  comment: string;
}
const TOKEN_KEY = "vh-feedback-token";
const DEVICE_KEY = "vh-feedback-device";
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const page = ref<Page | null>(null);
const state = ref<"loading" | "form" | "done" | "invalid">("loading");
const rating = ref<number | null>(null);
const comment = ref("");
const website = ref("");
let token = "";

function device(): string {
  let key = localStorage.getItem(DEVICE_KEY);
  if (!key || !/^[A-Za-z0-9_-]{16,64}$/.test(key)) {
    const bytes = crypto.getRandomValues(new Uint8Array(24));
    key = btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    localStorage.setItem(DEVICE_KEY, key);
  }
  return key;
}

onMounted(async () => {
  token = window.location.hash.slice(1) || sessionStorage.getItem(TOKEN_KEY) || "";
  if (window.location.hash) {
    sessionStorage.setItem(TOKEN_KEY, token);
    history.replaceState(null, "", window.location.pathname);
  }
  try {
    page.value = await api.post<Page>("/public/training/feedback/page", { token, device: device() });
    rating.value = page.value.rating;
    comment.value = page.value.comment;
    state.value = "form";
  } catch (err) {
    state.value = err instanceof ApiError && (err.status === 404 || err.status === 409 || err.status === 422) ? "invalid" : "form";
    error.value = state.value === "form" ? err : null;
  }
});
const who = computed(() => (page.value ? t(`training.feedbackWho.${page.value.who}`, [page.value.min_age]) : ""));

async function send(): Promise<void> {
  if (rating.value === null) return;
  await run(() => api.post("/public/training/feedback", { token, device: device(), rating: rating.value, comment: comment.value, website: website.value }));
  if (!error.value) state.value = "done";
}
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card stack">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("feedbackPage.invalid") }}</p>
    </div>
    <div v-else-if="state === 'done'" class="card stack">
      <h1>{{ t("feedbackPage.thanks") }}</h1>
      <p>{{ t("feedbackPage.thanksText") }}</p>
      <div class="actions"><button type="button" @click="state = 'form'">{{ t("feedbackPage.change") }}</button></div>
    </div>
    <form v-else class="card stack" @submit.prevent="send">
      <h1>{{ t("feedbackPage.title") }}</h1>
      <p v-if="page" class="lead">{{ page.group_name }} · {{ formatDay(page.day, locale) }} {{ page.start_time }}</p>
      <p class="muted">{{ who }} {{ t("feedbackPage.anonymous") }}</p>
      <p v-if="page?.rating" class="note">{{ t("feedbackPage.answered") }}</p>
      <ErrorNote :error="error" />
      <fieldset class="stars">
        <legend>{{ t("feedbackPage.question") }}</legend>
        <label v-for="n in 5" :key="n" :class="{ on: rating === n }">
          <input v-model="rating" type="radio" name="rating" :value="n" required />
          <span>{{ n }}</span>
          <small>{{ t(`feedbackPage.scale.${n}`) }}</small>
        </label>
      </fieldset>
      <label class="field">
        <span>{{ t("feedbackPage.comment") }}</span>
        <textarea v-model="comment" rows="3" maxlength="500" />
        <small class="muted">{{ t("feedbackPage.commentHint") }}</small>
      </label>
      <label class="trap" aria-hidden="true">Website <input v-model="website" tabindex="-1" autocomplete="off" /></label>
      <div class="actions"><button class="primary" type="submit" :disabled="busy || rating === null">{{ t("feedbackPage.send") }}</button></div>
    </form>
  </PublicFrame>
</template>

<style scoped>
.lead,
h1 {
  overflow-wrap: anywhere;
}
.stars {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6px;
  border: 0;
  padding: 0;
  margin: 0;
}
.stars legend {
  margin-bottom: 8px;
}
.stars label {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 8px 2px;
  border: 1px solid var(--line);
  border-radius: 6px;
  cursor: pointer;
  text-align: center;
}
.stars label.on {
  border-color: var(--accent);
  background: var(--accent-soft, rgba(31, 111, 209, 0.12));
}
.stars label:focus-within {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.stars input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}
.stars span {
  font-size: 1.3rem;
  font-weight: 600;
}
.stars small {
  font-size: 0.75rem;
  overflow-wrap: anywhere;
}
.trap {
  position: absolute;
  left: -10000px;
  width: 1px;
  height: 1px;
  overflow: hidden;
}
</style>
