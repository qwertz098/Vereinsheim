<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../session";
import { look } from "../theme";

import AccountSettings from "./settings/AccountSettings.vue";
import AdminUsers from "./settings/AdminUsers.vue";
import ApiReference from "./settings/ApiReference.vue";
import ApiTokens from "./settings/ApiTokens.vue";
import BackupSettings from "./settings/BackupSettings.vue";
import LocalSettings from "./settings/LocalSettings.vue";
import LetterheadSettings from "./settings/LetterheadSettings.vue";
import LookSettings from "./settings/LookSettings.vue";
import ModuleSettings from "./settings/ModuleSettings.vue";
import PrivacySettings from "./settings/PrivacySettings.vue";
import SetupView from "./settings/SetupView.vue";
import TermsSettings from "./settings/TermsSettings.vue";
import TextsSettings from "./settings/TextsSettings.vue";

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
  tokens: ApiTokens,
  api: ApiReference,
  account: AccountSettings,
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
};
// the desktop app has one account with every right: its page takes the place of accounts, passwords and tokens
const SERVER_TABS: Tab[] = ["admins", "tokens", "api", "account"];
const shown = computed(() =>
  (Object.keys(tabs) as Tab[]).filter((name) => can(needs[name] ?? "any") && (look.local ? !SERVER_TABS.includes(name) : name !== "local")),
);
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  if (typeof value === "string" && shown.value.includes(value as Tab)) return value as Tab;
  return shown.value[0] ?? (look.local ? "local" : "account");
});
</script>

<template>
  <h1>{{ t("nav.settings") }}</h1>
  <nav class="tabs" :aria-label="t('nav.settings')">
    <RouterLink
      v-for="name in shown"
      :key="name"
      :to="{ name: 'settings', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`settings.tabs.${name}`) }}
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
