<script setup lang="ts">
// The club's own mail server (module "mail"): overview and sync, addresses, lists, mailboxes, DNS, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import MailAddresses from "./MailAddresses.vue";
import MailboxesTab from "./MailboxesTab.vue";
import MailDns from "./MailDns.vue";
import MailLists from "./MailLists.vue";
import MailOverview from "./MailOverview.vue";
import MailSettings from "./MailSettings.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = {
  overview: MailOverview,
  addresses: MailAddresses,
  lists: MailLists,
  mailboxes: MailboxesTab,
  dns: MailDns,
  settings: MailSettings,
} as const;
type Tab = keyof typeof tabs;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in tabs ? (value as Tab) : "overview";
});
</script>

<template>
  <h1>{{ t("nav.mail") }}</h1>
  <nav class="tabs" :aria-label="t('nav.mail')">
    <RouterLink
      v-for="(_, name) in tabs"
      :key="name"
      :to="{ name: 'mail', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`mail.tabs.${name}`) }}
    </RouterLink>
  </nav>
  <component :is="tabs[tab]" />
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 16px;
  overflow-x: auto;
}
.tabs a {
  padding: 8px 12px;
  color: var(--muted);
  text-decoration: none;
  border-bottom: 2px solid transparent;
  white-space: nowrap;
}
.tabs a.active {
  color: var(--fg);
  border-bottom-color: var(--accent);
}
</style>
