<script setup lang="ts">
// Work hours (module "workhours", right "workhours": board and membership role): tasks and festivals with shift lists,
// hours, the year with exemptions and its close (the board), helper links and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { look } from "../../theme";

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
  <nav class="tabs" :aria-label="t('nav.workhours')">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: 'workhours', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`workhours.tabs.${name}`) }}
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
