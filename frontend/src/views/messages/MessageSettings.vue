<script setup lang="ts">
// E-mail (SMTP) and WhatsApp settings. Password and token are write-only: the server says only whether one is stored.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import AutoMails from "./AutoMails.vue";

interface Settings {
  smtp_host: string;
  smtp_port: number;
  smtp_security: "starttls" | "tls" | "none";
  smtp_user: string;
  has_smtp_password: boolean;
  sender_address: string;
  sender_name: string;
  reply_to: string;
  email_per_minute: number;
  email_ready: boolean;
  whatsapp_mode: "links" | "api";
  whatsapp_phone_number_id: string;
  has_whatsapp_token: boolean;
  whatsapp_template: string;
  whatsapp_template_language: string;
  whatsapp_api_version: string;
  whatsapp_api_version_default: string;
  whatsapp_per_minute: number;
  whatsapp_api_ready: boolean;
  keep_days: number;
}
type Editable = Omit<Settings, "has_smtp_password" | "has_whatsapp_token" | "email_ready" | "whatsapp_api_ready" | "whatsapp_api_version_default">;

const { t } = useI18n();
const loaded = ref<Settings | null>(null);
const form = ref<Editable | null>(null);
const password = ref("");
const token = ref("");
const testTo = ref("");
const tested = ref(false);
const { error, busy, done, run } = useAction();
const test = useAction();

function adopt(s: Settings): void {
  loaded.value = s;
  const { has_smtp_password: _p, has_whatsapp_token: _t, email_ready: _e, whatsapp_api_ready: _w, whatsapp_api_version_default: _v, ...rest } = s;
  form.value = rest;
  password.value = "";
  token.value = "";
}

onMounted(async () => {
  await run(async () => adopt(await api.get<Settings>("/messages/settings")));
  done.value = false;
});

// A test uses the stored settings: while the form has unsaved changes it would test the old ones.
const dirty = computed(() => {
  if (!form.value || !loaded.value) return false;
  return !!password.value || !!token.value || Object.keys(changed(loaded.value as Editable, form.value)).length > 0;
});

const save = (extra: Record<string, string> = {}) =>
  run(async () => {
    if (!form.value || !loaded.value) return;
    const body: Record<string, unknown> = { ...changed(loaded.value as Editable, form.value), ...extra };
    if (password.value) body.smtp_password = password.value;
    if (token.value) body.whatsapp_token = token.value;
    adopt(await api.patch<Settings>("/messages/settings", body));
  });

const sendTest = (channel: "email" | "whatsapp") =>
  test.run(async () => {
    tested.value = false;
    await api.post("/messages/settings/test", { channel, to: testTo.value });
    tested.value = true;
  });
</script>

<template>
  <form v-if="form && loaded" class="stack" autocomplete="off" @submit.prevent="save()">
    <section class="card stack">
      <h2>{{ t("messages.settings.email") }} <span class="muted state">· {{ loaded.email_ready ? t("messages.settings.ready") : t("messages.settings.notReady") }}</span></h2>
      <p class="muted">{{ t("messages.settings.emailIntro") }}</p>
      <div class="fields">
        <label class="field"><span>{{ t("messages.settings.host") }}</span><input v-model="form.smtp_host" placeholder="smtp.example.org" spellcheck="false" /></label>
        <label class="field">
          <span>{{ t("messages.settings.security") }}</span>
          <select v-model="form.smtp_security">
            <option value="starttls">{{ t("messages.settings.starttls") }}</option>
            <option value="tls">{{ t("messages.settings.tls") }}</option>
            <option value="none">{{ t("messages.settings.none") }}</option>
          </select>
        </label>
        <label class="field"><span>{{ t("messages.settings.port") }}</span><input v-model.number="form.smtp_port" type="number" min="1" max="65535" /></label>
        <label class="field"><span>{{ t("messages.settings.user") }}</span><input v-model="form.smtp_user" autocomplete="off" spellcheck="false" /></label>
        <label class="field">
          <span>{{ t("messages.settings.password") }}</span>
          <input v-model="password" type="password" autocomplete="new-password" :placeholder="loaded.has_smtp_password ? '••••••••' : ''" />
        </label>
        <label class="field wide"><span>{{ t("messages.settings.sender") }}</span><input v-model="form.sender_address" type="email" placeholder="info@example.org" /></label>
        <label class="field">
          <span>{{ t("messages.settings.senderName") }}</span>
          <input v-model="form.sender_name" maxlength="200" :placeholder="t('messages.settings.senderNameHint')" />
        </label>
        <label class="field"><span>{{ t("messages.settings.replyTo") }}</span><input v-model="form.reply_to" type="email" /></label>
        <label class="field">
          <span>{{ t("messages.settings.perMinute") }}</span><input v-model.number="form.email_per_minute" type="number" min="1" max="600" />
        </label>
      </div>
      <p v-if="loaded.has_smtp_password" class="muted">
        {{ t("messages.settings.passwordSet") }}
        <button type="button" class="link danger" :disabled="busy" @click="save({ smtp_password: '' })">{{ t("messages.settings.removePassword") }}</button>
      </p>
    </section>

    <section class="card stack">
      <h2>{{ t("messages.settings.whatsapp") }}</h2>
      <fieldset class="modes">
        <legend>{{ t("messages.settings.mode") }}</legend>
        <label class="mode">
          <input v-model="form.whatsapp_mode" type="radio" value="links" />
          <span><strong>{{ t("messages.settings.modeLinks") }}</strong><span class="muted">{{ t("messages.settings.modeLinksText") }}</span></span>
        </label>
        <label class="mode">
          <input v-model="form.whatsapp_mode" type="radio" value="api" />
          <span><strong>{{ t("messages.settings.modeApi") }}</strong><span class="muted">{{ t("messages.settings.modeApiText") }}</span></span>
        </label>
      </fieldset>
      <template v-if="form.whatsapp_mode === 'api'">
        <p class="muted">{{ loaded.whatsapp_api_ready ? t("messages.settings.ready") : t("messages.settings.notReady") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("messages.settings.phoneNumberId") }}</span><input v-model="form.whatsapp_phone_number_id" inputmode="numeric" /></label>
          <label class="field">
            <span>{{ t("messages.settings.token") }}</span>
            <input v-model="token" type="password" autocomplete="new-password" :placeholder="loaded.has_whatsapp_token ? '••••••••' : ''" />
          </label>
          <label class="field"><span>{{ t("messages.settings.template") }}</span><input v-model="form.whatsapp_template" spellcheck="false" /></label>
          <label class="field">
            <span>{{ t("messages.settings.templateLanguage") }}</span>
            <input v-model="form.whatsapp_template_language" :placeholder="t('messages.settings.templateLanguageHint')" />
          </label>
          <label class="field">
            <span>{{ t("messages.settings.apiVersion") }}</span>
            <input v-model="form.whatsapp_api_version" :placeholder="loaded.whatsapp_api_version_default" spellcheck="false" />
          </label>
          <label class="field">
            <span>{{ t("messages.settings.perMinute") }}</span><input v-model.number="form.whatsapp_per_minute" type="number" min="1" max="600" />
          </label>
        </div>
        <p class="muted">{{ t("messages.settings.templateHint") }}</p>
        <p class="muted">{{ t("messages.settings.apiVersionHint", { version: loaded.whatsapp_api_version_default }) }}</p>
        <p v-if="loaded.has_whatsapp_token" class="muted">
          {{ t("messages.settings.tokenSet") }}
          <button type="button" class="link danger" :disabled="busy" @click="save({ whatsapp_token: '' })">{{ t("messages.settings.removeToken") }}</button>
        </p>
      </template>
    </section>

    <section class="card stack">
      <h2>{{ t("messages.settings.keep") }}</h2>
      <label class="field narrow">
        <span>{{ t("messages.settings.keepDays") }}</span><input v-model.number="form.keep_days" type="number" min="7" max="3650" />
      </label>
      <p class="muted">{{ t("messages.settings.keepHint") }}</p>
    </section>

    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions"><button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button></div>

  </form>
  <ErrorNote v-else :error="error" />
  <AutoMails v-if="loaded" :key="String(loaded.email_ready)" class="test" />
  <form v-if="form && loaded" class="stack test" data-not-saved @submit.prevent>
    <section class="card stack">
      <h2>{{ t("messages.settings.test") }}</h2>
      <label class="field"><span>{{ t("messages.settings.testTo") }}</span><input v-model="testTo" autocomplete="off" @keydown.enter.prevent /></label>
      <p v-if="dirty" class="note">{{ t("messages.settings.saveFirst") }}</p>
      <ErrorNote :error="test.error.value" />
      <p v-if="tested" class="note ok">{{ t("messages.settings.testSent") }}</p>
      <div class="actions">
        <button type="button" :disabled="dirty || test.busy.value || !testTo || !loaded.email_ready" @click="sendTest('email')">{{ t("messages.settings.testEmail") }}</button>
        <button
          v-if="loaded.whatsapp_mode === 'api'"
          type="button"
          :disabled="dirty || test.busy.value || !testTo || !loaded.whatsapp_api_ready"
          @click="sendTest('whatsapp')"
        >
          {{ t("messages.settings.testWhatsapp") }}
        </button>
      </div>
    </section>
  </form>
</template>

<style scoped>
.state {
  font-weight: 400;
  font-size: 0.9rem;
}
.modes {
  border: 0;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.modes legend {
  font-size: 0.85rem;
  color: var(--muted);
  margin-bottom: 6px;
}
.mode {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.mode input {
  margin-top: 4px;
}
.mode > span {
  display: flex;
  flex-direction: column;
}
.test {
  margin-top: 16px;
}
button.link {
  border: 0;
  background: none;
  padding: 0 4px;
  min-height: 0;
  text-decoration: underline;
}
</style>
