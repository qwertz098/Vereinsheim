<script setup lang="ts">
// The training plan in the administration: plans of the week, the exercise library, templates, the season,
// statistics, settings, and the coaches' links when the attendance lists (which have them too) are off.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="training" :tabs="shown" :active="tab" />
  <component :is="all[tab]" />
</template>
