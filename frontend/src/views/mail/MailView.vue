<script setup lang="ts">
// The club's own mail server (module "mail"): overview and sync, addresses, lists, mailboxes, DNS, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="mail" :tabs="Object.keys(tabs)" :active="tab" />
  <component :is="tabs[tab]" />
</template>
