<script setup lang="ts">
// Domain, server name, outgoing mail, sending for Vereinsheim, and Vereinsheim's own account on the mail server.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import type { MailSettings } from "./types";

const { t } = useI18n();
const loaded = ref<MailSettings | null>(null);
const form = ref<MailSettings | null>(null);
const relaySecret = ref("");
const connected = ref(false);
const { error, busy, done, run } = useAction();

function adopt(s: MailSettings): void {
  loaded.value = s;
  form.value = { ...s };
  relaySecret.value = "";
}

onMounted(async () => {
  await run(async () => adopt(await api.get<MailSettings>("/mail/settings")));
  done.value = false;
});

const save = () =>
  run(async () => {
    if (!form.value || !loaded.value) return;
    const body: Record<string, unknown> = changed(loaded.value, form.value);
    for (const key of ["relay_secret_set", "domain_from_env", "api_url", "api_account"]) delete body[key];
    if (form.value.domain_from_env) {
      delete body.domain;
      delete body.hostname;
    }
    if (relaySecret.value) body.relay_secret = relaySecret.value;
    adopt(await api.patch<MailSettings>("/mail/settings", body));
  });

const connect = () =>
  run(async () => {
    adopt(await api.post<MailSettings>("/mail/connect"));
    connected.value = true;
  });
</script>

<template>
  <form v-if="form" class="stack" @submit.prevent="save">
    <section class="card stack">
      <h2>{{ t("mail.settings.domain") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("mail.settings.domainName") }}</span><input v-model="form.domain" placeholder="tsv-beispiel.de" autocapitalize="off" :readonly="form.domain_from_env" /></label>
        <label class="field"><span>{{ t("mail.settings.hostname") }}</span><input v-model="form.hostname" placeholder="mail.tsv-beispiel.de" autocapitalize="off" :readonly="form.domain_from_env" /></label>
      </div>
      <p class="muted">{{ form.domain_from_env ? t("mail.settings.fromEnv") : t("mail.settings.domainHint") }}</p>
    </section>

    <section class="card stack">
      <h2>{{ t("mail.settings.outgoing") }}</h2>
      <label class="check"><input v-model="form.outgoing" type="radio" value="relay" /> {{ t("mail.settings.relay") }}</label>
      <label class="check"><input v-model="form.outgoing" type="radio" value="direct" /> {{ t("mail.settings.direct") }}</label>
      <div v-if="form.outgoing === 'relay'" class="fields">
        <label class="field"><span>{{ t("mail.settings.relayHost") }}</span><input v-model="form.relay_host" placeholder="smtp.provider.de" autocapitalize="off" /></label>
        <label class="field"><span>{{ t("mail.settings.relayPort") }}</span><input v-model.number="form.relay_port" type="number" min="1" max="65535" /></label>
        <label class="field">
          <span>{{ t("mail.settings.relayTls") }}</span>
          <select v-model="form.relay_tls">
            <option value="starttls">STARTTLS</option>
            <option value="tls">TLS</option>
          </select>
        </label>
        <label class="field"><span>{{ t("mail.settings.relayUser") }}</span><input v-model="form.relay_user" autocomplete="off" autocapitalize="off" /></label>
        <label class="field">
          <span>{{ t("mail.settings.relaySecret") }}</span>
          <input v-model="relaySecret" type="password" autocomplete="new-password" :placeholder="form.relay_secret_set ? t('mail.settings.secretKept') : ''" />
        </label>
      </div>
      <p v-else class="muted">{{ t("mail.settings.directHint") }}</p>
    </section>

    <section class="card stack">
      <h2>{{ t("mail.settings.behaviour") }}</h2>
      <label class="check"><input v-model="form.send_via_own" type="checkbox" /> {{ t("mail.settings.sendViaOwn") }}</label>
      <div class="fields">
        <label class="field"><span>{{ t("mail.settings.senderLocal") }}</span><input v-model="form.sender_local" maxlength="64" autocapitalize="off" /></label>
        <label class="field"><span>{{ t("mail.settings.defaultQuota") }}</span><input v-model.number="form.default_quota_mb" type="number" min="0" /></label>
      </div>
      <label class="check"><input v-model="form.lock_when_left" type="checkbox" /> {{ t("mail.settings.lockWhenLeft") }}</label>
      <label class="check"><input v-model="form.auto_sync" type="checkbox" /> {{ t("mail.settings.autoSync") }}</label>
    </section>

    <ErrorNote :error="error" />
    <p v-if="done && !connected" class="note ok">{{ t("mail.settings.saved") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
    </div>

    <section class="card stack">
      <h2>{{ t("mail.settings.access") }}</h2>
      <p class="muted">{{ t("mail.settings.apiAt", [form.api_url]) }}</p>
      <p v-if="form.api_account">{{ t("mail.settings.ownAccount", [form.api_account]) }}</p>
      <p v-else class="muted">{{ t("mail.settings.recovery") }}</p>
      <p v-if="connected" class="note ok">{{ t("mail.settings.connected") }}</p>
      <div class="actions">
        <button type="button" :disabled="busy" @click="connect">{{ form.api_account ? t("mail.settings.renew") : t("mail.settings.connect") }}</button>
      </div>
    </section>
  </form>
  <ErrorNote v-else :error="error" />
</template>
