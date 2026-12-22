<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../session";
import { look } from "../theme";

import SectionTabs from "../components/SectionTabs.vue";
import AccountSettings from "./settings/AccountSettings.vue";
import AdminUsers from "./settings/AdminUsers.vue";
import ApiReference from "./settings/ApiReference.vue";
import ApiTokens from "./settings/ApiTokens.vue";
import BackupSettings from "./settings/BackupSettings.vue";
import DocsSettings from "./settings/DocsSettings.vue";
import LocalSettings from "./settings/LocalSettings.vue";
import LetterheadSettings from "./settings/LetterheadSettings.vue";
import LookSettings from "./settings/LookSettings.vue";
import ModuleSettings from "./settings/ModuleSettings.vue";
import SharedSettings from "./settings/SharedSettings.vue";
import PrivacySettings from "./settings/PrivacySettings.vue";
import SetupView from "./settings/SetupView.vue";
import TermsSettings from "./settings/TermsSettings.vue";
import TextsSettings from "./settings/TextsSettings.vue";
import VpnSettings from "./settings/VpnSettings.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = {
  look: LookSettings,
  texts: TextsSettings,
  letterhead: LetterheadSettings,
  terms: TermsSettings,
  setup: SetupView,
  modules: ModuleSettings,
  privacy: PrivacySettings,
  admins: AdminUsers,
  backup: BackupSettings,
  docs: DocsSettings,
  vpn: VpnSettings,
  tokens: ApiTokens,
  api: ApiReference,
  account: AccountSettings,
  shared: SharedSettings,
  local: LocalSettings,
} as const;
type Tab = keyof typeof tabs;
// what each tab needs (backend app/roles.py); the others are for every account
const needs: Partial<Record<Tab, string>> = {
  look: "club",
  texts: "club",
  letterhead: "club",
  terms: "club",
  setup: "club",
  modules: "club",
  privacy: "club",
  admins: "club",
  backup: "backup",
  docs: "club",
  vpn: "club",
  shared: "backup",
};
// the desktop app has one account with every right: its page takes the place of accounts, passwords and tokens; it has
// no public pages, so no terms and no imprint on them
const SERVER_TABS: Tab[] = ["terms", "admins", "docs", "vpn", "tokens", "api", "account"];
const LOCAL_TABS: Tab[] = ["shared", "local"];
const shown = computed(() =>
  (Object.keys(tabs) as Tab[]).filter((name) => can(needs[name] ?? "any") && !(look.local ? SERVER_TABS : LOCAL_TABS).includes(name)),
);
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  if (typeof value === "string" && shown.value.includes(value as Tab)) return value as Tab;
  return shown.value[0] ?? (look.local ? "local" : "account");
});
</script>

<template>
  <h1>{{ t("nav.settings") }}</h1>
  <SectionTabs page="settings" :tabs="shown" :active="tab" />
  <component :is="tabs[tab]" />
</template>
