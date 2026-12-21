<script setup lang="ts">
// The petty cash (module "pettycash"): the cash book of each box for its keepers; boxes, reports and settings for the
// board and the treasurer (right "pettycash.all").
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import BoxesTab from "./BoxesTab.vue";
import CashBook from "./CashBook.vue";
import ReportTab from "./ReportTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { book: CashBook, boxes: BoxesTab, report: ReportTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = computed<Tab[]>(() => (can("pettycash.all") ? ["book", "boxes", "report", "settings"] : ["book"]));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs.value as string[]).includes(value) ? (value as Tab) : "book";
});
</script>

<template>
  <h1>{{ t("nav.pettycash") }}</h1>
  <nav v-if="tabs.length > 1" class="tabs" :aria-label="t('nav.pettycash')">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: 'pettycash', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`pettycash.tabs.${name}`) }}
    </RouterLink>
  </nav>
  <component :is="all[tab]" />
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
