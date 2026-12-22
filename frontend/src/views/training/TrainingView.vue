<script setup lang="ts">
// The training plan in the administration: plans of the week, the exercise library, templates, the season,
// statistics, settings, and the coaches' links when the attendance lists (which have them too) are off.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import CoachLinksTab from "../attendance/CoachLinksTab.vue";
import { modules } from "../../modules";
import { can } from "../../session";
import { look } from "../../theme";
import ExercisesTab from "./ExercisesTab.vue";
import PlansTab from "./PlansTab.vue";
import SeasonTab from "./SeasonTab.vue";
import SettingsTab from "./SettingsTab.vue";
import StatsTab from "./StatsTab.vue";
import TemplatesTab from "./TemplatesTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { plans: PlansTab, exercises: ExercisesTab, templates: TemplatesTab, season: SeasonTab, statistics: StatsTab, settings: SettingsTab, links: CoachLinksTab } as const;
type Tab = keyof typeof all;
const shown = computed<Tab[]>(() => (Object.keys(all) as Tab[]).filter((n) => n !== "links" || (!look.local && !modules.attendance && can("attendance"))));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && shown.value.includes(value as Tab) ? (value as Tab) : "plans";
});
</script>

<template>
  <h1>{{ t("nav.training") }}</h1>
  <nav class="tabs" :aria-label="t('nav.training')">
    <RouterLink v-for="name in shown" :key="name" :to="{ name: 'training', params: { tab: name } }" :aria-current="tab === name ? 'page' : undefined" :class="{ active: tab === name }">
      {{ t(`training.tabs.${name}`) }}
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
