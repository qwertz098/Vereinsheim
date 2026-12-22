<script setup lang="ts">
// Attendance lists in the administration: the month per group (with corrections and export), the training plan with
// breaks, the coaches' links, statistics and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { look } from "../../theme";
import SectionTabs from "../../components/SectionTabs.vue";
import CoachLinksTab from "./CoachLinksTab.vue";
import MonthTab from "./MonthTab.vue";
import PlanTab from "./PlanTab.vue";
import SettingsTab from "./SettingsTab.vue";
import StatsTab from "./StatsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { month: MonthTab, plan: PlanTab, links: CoachLinksTab, statistics: StatsTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
// the desktop app makes no links: nobody could open them from outside; the settings are about what the links may do
const names = computed(() => (Object.keys(all) as Tab[]).filter((n) => !look.local || (n !== "links" && n !== "settings")));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && names.value.includes(value as Tab) ? (value as Tab) : "month";
});
</script>

<template>
  <h1>{{ t("nav.attendance") }}</h1>
  <SectionTabs page="attendance" :tabs="names" :active="tab" />
  <component :is="all[tab]" />
</template>
