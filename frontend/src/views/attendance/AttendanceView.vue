<script setup lang="ts">
// Attendance lists in the administration: the month per group (with corrections and export), the training plan with
// breaks, the coaches' links, statistics and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import CoachLinksTab from "./CoachLinksTab.vue";
import MonthTab from "./MonthTab.vue";
import PlanTab from "./PlanTab.vue";
import SettingsTab from "./SettingsTab.vue";
import StatsTab from "./StatsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { month: MonthTab, plan: PlanTab, links: CoachLinksTab, statistics: StatsTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in all ? (value as Tab) : "month";
});
</script>

<template>
  <h1>{{ t("nav.attendance") }}</h1>
  <nav class="tabs" :aria-label="t('nav.attendance')">
    <RouterLink
      v-for="name in Object.keys(all) as Tab[]"
      :key="name"
      :to="{ name: 'attendance', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`attendance.tabs.${name}`) }}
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
