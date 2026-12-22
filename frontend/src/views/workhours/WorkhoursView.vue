<script setup lang="ts">
// Work hours (module "workhours", right "workhours": board and membership role): tasks and festivals with shift lists,
// hours, the year with exemptions and its close (the board), helper links and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { look } from "../../theme";
import SectionTabs from "../../components/SectionTabs.vue";
import HoursTab from "./HoursTab.vue";
import LinksTab from "./LinksTab.vue";
import SettingsTab from "./SettingsTab.vue";
import TasksTab from "./TasksTab.vue";
import YearTab from "./YearTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { tasks: TasksTab, hours: HoursTab, year: YearTab, links: LinksTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
// the desktop app makes no links: nobody could open them from outside
const tabs = computed(() => (Object.keys(all) as Tab[]).filter((n) => n !== "links" || !look.local));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && tabs.value.includes(value as Tab) ? (value as Tab) : "tasks";
});
</script>

<template>
  <h1>{{ t("nav.workhours") }}</h1>
  <SectionTabs page="workhours" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
