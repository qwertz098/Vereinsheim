<script setup lang="ts">
// The e-mails the club sends by itself (sign-ups, consent requests, cancellations): one switch each, saved at once.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";

const KINDS = ["join", "consents", "cancellation"] as const;
type Kind = (typeof KINDS)[number];
type State = Record<Kind, boolean> & { email_ready: boolean; links_ready: boolean };

const { t } = useI18n();
const state = ref<State | null>(null);
const { error, busy, done, run } = useAction();

onMounted(async () => {
  await run(async () => { state.value = await api.get<State>("/messages/automatic"); });
  done.value = false;
});

const set = (kind: Kind, on: boolean) =>
  run(async () => { state.value = await api.patch<State>("/messages/automatic", { [kind]: on }); });
</script>

<template>
  <section class="card stack" aria-labelledby="automails">
    <h2 id="automails">{{ t("messages.auto.title") }}</h2>
    <p class="muted">{{ t("messages.auto.intro") }}</p>
    <ErrorNote :error="error" />
    <template v-if="state">
      <p v-if="!state.email_ready" class="note warn">{{ t("messages.auto.notReady") }}</p>
      <p v-else-if="!state.links_ready" class="note warn">{{ t("messages.auto.noAddress") }}</p>
      <label v-for="kind in KINDS" :key="kind" class="check">
        <input type="checkbox" :checked="state[kind]" :disabled="busy || !can('club')" @change="set(kind, ($event.target as HTMLInputElement).checked)" />
        <span><strong>{{ t(`messages.auto.${kind}`) }}</strong><br /><span class="muted">{{ t(`messages.auto.${kind}Text`) }}</span></span>
      </label>
      <p v-if="done" class="note ok" role="status">{{ t("common.saved") }}</p>
      <p class="muted">{{ t("messages.auto.texts") }}</p>
    </template>
  </section>
</template>
