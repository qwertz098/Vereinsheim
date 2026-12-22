<script setup lang="ts">
import { reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { type Locale, LOCALES, setLocale } from "../../i18n";
import { type Me, me } from "../../session";

const { t } = useI18n();
const form = reactive({ name: me.value?.name ?? "", email: me.value?.email ?? "", language: me.value?.language ?? "" });
const pw = reactive({ current_password: "", new_password: "", repeat: "" });
const mismatch = ref(false);
const { error, done, busy, run } = useAction();

async function save(): Promise<void> {
  const user = await run(() => api.patch<Me>("/me", form));
  if (user) {
    me.value = user;
    if (user.language) await setLocale(user.language as Locale);
  }
}

async function changePassword(): Promise<void> {
  mismatch.value = pw.new_password !== pw.repeat;
  if (mismatch.value) return;
  const user = await run(() =>
    api.patch<Me>("/me", { current_password: pw.current_password, new_password: pw.new_password }),
  );
  if (user) Object.assign(pw, { current_password: "", new_password: "", repeat: "" });
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <form class="card stack" @submit.prevent="save">
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="form.name" maxlength="200" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="form.email" type="email" /></label>
        <label class="field">
          <span>{{ t("common.language") }}</span>
          <select v-model="form.language">
            <option value="">{{ t("settings.account.browserLanguage") }}</option>
            <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>
    </form>
    <form class="card stack" @submit.prevent="changePassword">
      <h2>{{ t("settings.account.password") }}</h2>
      <div class="fields">
        <label class="field">
          <span>{{ t("settings.account.currentPassword") }}</span>
          <input v-model="pw.current_password" type="password" autocomplete="current-password" required />
        </label>
        <label class="field">
          <span>{{ t("settings.account.newPassword") }}</span>
          <input v-model="pw.new_password" type="password" autocomplete="new-password" minlength="10" required />
        </label>
        <label class="field">
          <span>{{ t("common.repeatPassword") }}</span>
          <input v-model="pw.repeat" type="password" autocomplete="new-password" required />
        </label>
      </div>
      <p class="muted">{{ t("settings.account.otherDevices") }}</p>
      <p v-if="mismatch" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("settings.account.changePassword") }}</button>
      </div>
    </form>
  </div>
</template>
