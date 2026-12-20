<script setup lang="ts">
import { reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { LOCALES } from "../../i18n";
import { adopt, type Me, me } from "../../session";

const { t } = useI18n();
const form = reactive({ name: me.value?.name ?? "", email: me.value?.email ?? "", language: me.value?.language ?? "" });
const pw = reactive({ current_password: "", new_password: "" });
const error = ref<unknown>(null);
const saved = ref(false);

async function save(body: object): Promise<void> {
  error.value = null;
  saved.value = false;
  try {
    adopt(await api.patch<Me>("/me", body));
    saved.value = true;
  } catch (err) {
    error.value = err;
  }
}

async function changePassword(): Promise<void> {
  await save(pw);
  if (saved.value) Object.assign(pw, { current_password: "", new_password: "" });
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p v-if="saved" class="note ok">{{ t("common.saved") }}</p>
    <form class="card stack" @submit.prevent="save(form)">
      <div class="fields">
        <label class="field"><span>{{ t("settings.admins.name") }}</span><input v-model="form.name" /></label>
        <label class="field"><span>{{ t("settings.admins.email") }}</span><input v-model="form.email" type="email" /></label>
        <label class="field">
          <span>{{ t("common.language") }}</span>
          <select v-model="form.language">
            <option value="">{{ t("settings.account.browserLanguage") }}</option>
            <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <div class="actions"><button class="primary" type="submit">{{ t("common.save") }}</button></div>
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
      </div>
      <div class="actions"><button class="primary" type="submit">{{ t("settings.account.changePassword") }}</button></div>
    </form>
  </div>
</template>
