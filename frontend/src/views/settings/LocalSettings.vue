<script setup lang="ts">
// The desktop app (backend app/local.py): the optional password and where the data is on this computer.
import { onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";

interface LocalState {
  password: boolean;
  data_dir: string;
}

const { t } = useI18n();
const state = ref<LocalState | null>(null);
const pw = reactive({ current: "", next: "", repeat: "" });
const mismatch = ref(false);
const { error, done, busy, run } = useAction();

onMounted(async () => {
  state.value = await api.get<LocalState>("/local");
});

async function send(next: string | null): Promise<void> {
  mismatch.value = next !== null && pw.next !== pw.repeat;
  if (mismatch.value) return;
  const got = await run(() => api.put<LocalState>("/local/password", { current_password: pw.current || null, new_password: next }));
  if (!got) return;
  state.value = got;
  Object.assign(pw, { current: "", next: "", repeat: "" });
}
</script>

<template>
  <div v-if="state" class="stack">
    <p class="muted">{{ t("settings.local.intro") }}</p>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <form class="card stack" @submit.prevent="send(pw.next)">
      <h2>{{ t("settings.local.password") }}</h2>
      <p>{{ state.password ? t("settings.local.isOn") : t("settings.local.isOff") }}</p>
      <div class="fields">
        <label v-if="state.password" class="field">
          <span>{{ t("settings.local.current") }}</span>
          <input v-model="pw.current" type="password" autocomplete="current-password" required />
        </label>
        <label class="field">
          <span>{{ t("settings.local.new") }}</span>
          <input v-model="pw.next" type="password" autocomplete="new-password" minlength="10" required />
        </label>
        <label class="field">
          <span>{{ t("common.repeatPassword") }}</span>
          <input v-model="pw.repeat" type="password" autocomplete="new-password" required />
        </label>
      </div>
      <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ state.password ? t("settings.local.change") : t("settings.local.turnOn") }}</button>
        <button v-if="state.password" type="button" :disabled="busy || !pw.current" @click="send(null)">{{ t("settings.local.turnOff") }}</button>
      </div>
    </form>
    <section class="card stack">
      <h2>{{ t("settings.local.folder") }}</h2>
      <p>{{ t("settings.local.folderText") }}</p>
      <code class="path">{{ state.data_dir }}</code>
      <p>{{ t("settings.local.backupText") }}</p>
      <div class="actions">
        <RouterLink class="button" :to="{ name: 'settings', params: { tab: 'backup' } }">{{ t("settings.local.openBackup") }}</RouterLink>
      </div>
    </section>
  </div>
</template>

<style scoped>
.path {
  overflow-wrap: anywhere;
  user-select: all;
}
</style>
