<script setup lang="ts">
// Qualifications: the dashboard with traffic lights and each person's licences, cards and courses (with the police
// certificate notes for the board and the child protection officer), the kinds of qualifications, the settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import OverviewTab from "./OverviewTab.vue";
import SettingsTab from "./SettingsTab.vue";
import TypesTab from "./TypesTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { overview: OverviewTab, types: TypesTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const names = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && names.includes(value as Tab) ? (value as Tab) : "overview";
});
</script>

<template>
  <h1>{{ t("nav.qualifications") }}</h1>
  <nav class="tabs" :aria-label="t('nav.qualifications')">
    <RouterLink
      v-for="name in names"
      :key="name"
      :to="{ name: 'qualifications', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`qualifications.tabs.${name}`) }}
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
