<script setup lang="ts">
// The e-mails the club sends by itself (sign-ups, consent requests, cancellations): one switch each, saved at once.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import { look } from "../../theme";

type Kind = "join" | "consents" | "cancellation";
// the desktop app has no sign-ups from outside and no links
const KINDS: Kind[] = look.local ? ["cancellation"] : ["join", "consents", "cancellation"];
type State = Record<Kind, boolean> & { email_ready: boolean; links_ready: boolean; waiting: number };

const { t } = useI18n();
const state = ref<State | null>(null);
const { error, busy, run } = useAction();

const saved = ref(false);

onMounted(() => run(async () => { state.value = await api.get<State>("/messages/automatic"); }));

async function set(kind: Kind, box: HTMLInputElement): Promise<void> {
  saved.value = false;
  const now = await run(() => api.patch<State>("/messages/automatic", { [kind]: box.checked }));
  if (now) state.value = now;
  else box.checked = state.value?.[kind] ?? false; // refused: the box shows what holds
  saved.value = Boolean(now);
}
</script>

<template>
  <section class="card stack" aria-labelledby="automails">
    <h2 id="automails">{{ t("messages.auto.title") }}</h2>
    <p class="muted">{{ t("messages.auto.intro") }}</p>
    <ErrorNote :error="error" />
    <template v-if="state">
      <p v-if="!state.email_ready" class="note warn">{{ t("messages.auto.notReady") }}</p>
      <p v-else-if="!state.links_ready && !look.local" class="note warn">{{ t("messages.auto.noAddress") }}</p>
      <p v-if="state.waiting" class="note warn">{{ t("messages.auto.waiting", { n: state.waiting }, state.waiting) }} <RouterLink :to="{ name: 'messages', params: { tab: 'log' } }">{{ t("messages.auto.waitingLink") }}</RouterLink></p>
      <label v-for="kind in KINDS" :key="kind" class="check">
        <input type="checkbox" :checked="state[kind]" :disabled="busy || !can('club')" @change="set(kind, $event.target as HTMLInputElement)" />
        <span><strong>{{ t(`messages.auto.${kind}`) }}</strong><br /><span class="muted">{{ t(`messages.auto.${kind}Text`) }}</span></span>
      </label>
      <p v-if="saved" class="note ok" role="status">{{ t("common.saved") }}</p>
      <p v-if="saved && can('club')" class="note">{{ t("messages.auto.privacy") }} <RouterLink :to="{ name: 'settings', params: { tab: 'privacy' } }">{{ t("messages.auto.privacyLink") }}</RouterLink></p>
      <p class="muted">{{ t("messages.auto.texts") }}</p>
    </template>
  </section>
</template>
