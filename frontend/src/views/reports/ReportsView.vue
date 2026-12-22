<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="reports" :tabs="tabs" :active="tab" :query="tab === 'export' ? route.query : undefined" />
  <component :is="all[tab]" />
</template>
