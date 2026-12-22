<script setup lang="ts">
// Assemblies and bodies: meetings (agenda, invitation, check-in, votes, minutes), the bodies with their offices and
// holders, and the settings. The secretary (right "assembly.minutes") sees meetings only.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import BodiesTab from "./BodiesTab.vue";
import MeetingsTab from "./MeetingsTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { meetings: MeetingsTab, bodies: BodiesTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const shown = computed<Tab[]>(() => (Object.keys(all) as Tab[]).filter((n) => n !== "settings" || can("assembly")));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && shown.value.includes(value as Tab) ? (value as Tab) : "meetings";
});
</script>

<template>
  <h1>{{ t("nav.assembly") }}</h1>
  <nav class="tabs" :aria-label="t('nav.assembly')">
    <RouterLink
      v-for="name in shown"
      :key="name"
      :to="{ name: 'assembly', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`assembly.tabs.${name}`) }}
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
