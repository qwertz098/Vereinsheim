<script setup lang="ts">
// Competitions in the administration: competitions with their results, the season's evaluation, club records,
// disciplines, settings, and the coaches' links when the attendance lists (which have them too) are off.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import CoachLinksTab from "../attendance/CoachLinksTab.vue";
import { modules } from "../../modules";
import { can } from "../../session";
import { look } from "../../theme";
import DisciplinesTab from "./DisciplinesTab.vue";
import EvaluationTab from "./EvaluationTab.vue";
import EventsTab from "./EventsTab.vue";
import RecordsTab from "./RecordsTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { events: EventsTab, evaluation: EvaluationTab, records: RecordsTab, disciplines: DisciplinesTab, settings: SettingsTab, links: CoachLinksTab } as const;
type Tab = keyof typeof all;
const shown = computed<Tab[]>(() => (Object.keys(all) as Tab[]).filter((n) => n !== "links" || (!look.local && !modules.attendance && can("attendance"))));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && shown.value.includes(value as Tab) ? (value as Tab) : "events";
});
</script>

<template>
  <h1>{{ t("nav.competitions") }}</h1>
  <nav class="tabs" :aria-label="t('nav.competitions')">
    <RouterLink
      v-for="name in shown"
      :key="name"
      :to="{ name: 'competitions', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`competitions.tabs.${name}`) }}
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
