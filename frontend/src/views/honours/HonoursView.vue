<script setup lang="ts">
// Honours (module "honours", right "honours": board and membership role): the year's anniversaries and (the board)
// round birthdays, honours given with certificates and the list for the general assembly, kinds of honours, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import DueTab from "./DueTab.vue";
import GivenTab from "./GivenTab.vue";
import SettingsTab from "./SettingsTab.vue";
import TypesTab from "./TypesTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { due: DueTab, given: GivenTab, types: TypesTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs as string[]).includes(value) ? (value as Tab) : "due";
});
</script>

<template>
  <h1>{{ t("nav.honours") }}</h1>
  <nav class="tabs" :aria-label="t('nav.honours')">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: 'honours', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`honours.tabs.${name}`) }}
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
