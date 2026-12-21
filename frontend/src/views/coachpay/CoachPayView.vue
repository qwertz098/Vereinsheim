<script setup lang="ts">
// Coach payments (module "coachpay", right "coachpay": board and treasurer): settlement runs from the attendance
// lists, the confirmation of sessions coaches added, rates, people with their allowance and declarations, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import ConfirmTab from "./ConfirmTab.vue";
import PeopleTab from "./PeopleTab.vue";
import RatesTab from "./RatesTab.vue";
import RunsTab from "./RunsTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { runs: RunsTab, confirm: ConfirmTab, rates: RatesTab, people: PeopleTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs as string[]).includes(value) ? (value as Tab) : "runs";
});
</script>

<template>
  <h1>{{ t("nav.coachpay") }}</h1>
  <nav class="tabs" :aria-label="t('nav.coachpay')">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: 'coachpay', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`coachpay.tabs.${name}`) }}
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
