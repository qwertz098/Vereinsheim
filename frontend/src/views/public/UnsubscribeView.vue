<script setup lang="ts">
// Unsubscribe from the club's information messages through the personal link of an e-mail (/unsubscribe#<token>).
// Opening the page changes nothing; one click on the button does. Only the first name is shown.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";

const { t } = useI18n();
const token = window.location.hash.slice(1);
const firstName = ref("");
const state = ref<"loading" | "form" | "done" | "invalid">("loading");
const { error, busy, run } = useAction();

onMounted(async () => {
  history.replaceState(null, "", window.location.pathname);
  try {
    firstName.value = (await api.post<{ first_name: string }>("/public/unsubscribe/page", { token })).first_name;
    state.value = "form";
  } catch (err) {
    state.value = err instanceof ApiError && err.status === 404 ? "invalid" : "form";
    error.value = state.value === "form" ? err : null;
  }
});

async function confirmIt(): Promise<void> {
  await run(() => api.post("/public/unsubscribe/confirm", { token }));
  if (!error.value) state.value = "done";
}
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("join.invalid") }}</p>
    </div>
    <div v-else-if="state === 'done'" class="card">
      <h1>{{ t("unsubscribe.title") }}</h1>
      <p>{{ t("unsubscribe.done") }}</p>
    </div>
    <form v-else class="card stack" @submit.prevent="confirmIt">
      <h1>{{ t("unsubscribe.hello", { name: firstName }) }}</h1>
      <p>{{ t("unsubscribe.text") }}</p>
      <ErrorNote :error="error" />
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("unsubscribe.confirm") }}</button></div>
    </form>
  </PublicFrame>
</template>
