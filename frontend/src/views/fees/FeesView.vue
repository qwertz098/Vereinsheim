<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import BankImport from "./BankImport.vue";
import FeeRates from "./FeeRates.vue";
import FeeRuns from "./FeeRuns.vue";
import FeeSettings from "./FeeSettings.vue";
import OpenItems from "./OpenItems.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = { runs: FeeRuns, open: OpenItems, import: BankImport, rates: FeeRates, settings: FeeSettings } as const;
type Tab = keyof typeof tabs;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in tabs ? (value as Tab) : "runs";
});
</script>

<template>
  <h1>{{ t("nav.fees") }}</h1>
  <nav class="tabs" :aria-label="t('nav.fees')">
    <RouterLink
      v-for="(_, name) in tabs"
      :key="name"
      :to="{ name: 'fees', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`fees.tabs.${name}`) }}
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
