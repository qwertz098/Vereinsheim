<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import FederationReport from "./FederationReport.vue";
import MemberExport from "./MemberExport.vue";
import StatisticsTab from "./StatisticsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { statistics: StatisticsTab, report: FederationReport, export: MemberExport } as const;
type Tab = keyof typeof all;
// the member export needs the export right (board, treasurer); statistics and the report the statistics right
const tabs = computed(() => (Object.keys(all) as Tab[]).filter((k) => k !== "export" || can("exports")));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && tabs.value.includes(value as Tab) ? (value as Tab) : "statistics";
});
</script>

<template>
  <h1>{{ t("nav.reports") }}</h1>
  <nav class="tabs" :aria-label="t('nav.reports')">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: 'reports', params: { tab: name }, query: name === 'export' ? route.query : {} }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`reports.tabs.${name}`) }}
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
