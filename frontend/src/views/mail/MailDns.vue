<script setup lang="ts">
// The DNS records the club sets at its domain provider, with copy buttons and a checklist.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { copy, type DnsRecord } from "./types";

const { t } = useI18n();
const dns = ref<{ records: DnsRecord[]; zone_file: string; server_error: string } | null>(null);
const done = ref<Record<number, boolean>>({});
const { error, run } = useAction();

onMounted(() =>
  run(async () => {
    dns.value = await api.get("/mail/dns");
  }),
);

const shown = (text: string) => text.replace("{ip}", t("mail.dns.ip")).replace("{provider}", t("mail.dns.provider"));
</script>

<template>
  <p class="muted">{{ t("mail.dns.intro") }}</p>
  <p class="note">{{ t("mail.dns.wholeDomain") }}</p>
  <ErrorNote :error="error" />
  <template v-if="dns">
    <p v-if="dns.server_error" class="note error">{{ t("mail.dns.noServer") }} {{ dns.server_error }}</p>
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("mail.dns.set") }}</th>
          <th>{{ t("mail.dns.type") }}</th>
          <th>{{ t("mail.dns.name") }}</th>
          <th>{{ t("mail.dns.value") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in dns.records" :key="i">
          <td :data-label="t('mail.dns.set')"><input v-model="done[i]" type="checkbox" :aria-label="t('mail.dns.set')" /></td>
          <td :data-label="t('mail.dns.type')"><strong>{{ r.type }}</strong></td>
          <td :data-label="t('mail.dns.name')">
            <div class="copyable">
              <code>{{ shown(r.name) }}</code>
              <button type="button" class="small" @click="copy(r.name)">{{ t("mail.copy") }}</button>
            </div>
          </td>
          <td :data-label="t('mail.dns.value')">
            <div class="copyable">
              <code class="value">{{ shown(r.value) }}</code>
              <button v-if="!r.value.includes('{')" type="button" class="small" @click="copy(r.value)">{{ t("mail.copy") }}</button>
            </div>
            <div v-if="r.note" class="muted">{{ t(r.note) }}</div>
          </td>
        </tr>
      </tbody>
    </table>
    <p class="muted">{{ t("mail.dns.check") }}</p>
    <details v-if="dns.zone_file" class="card">
      <summary>{{ t("mail.dns.zone") }}</summary>
      <pre>{{ dns.zone_file }}</pre>
    </details>
  </template>
</template>

<style scoped>
code {
  overflow-wrap: anywhere;
}
.value {
  user-select: all;
}
.copyable {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.copyable code {
  flex: 1;
}
button.small {
  min-height: 28px;
  padding: 0 8px;
  font-size: 0.8rem;
}
@media (pointer: coarse) {
  button.small {
    min-height: 40px;
  }
}
details {
  margin-top: 12px;
}
pre {
  overflow-x: auto;
  font-size: 0.85rem;
}
</style>
