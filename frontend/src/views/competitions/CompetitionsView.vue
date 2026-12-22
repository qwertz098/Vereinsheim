<script setup lang="ts">
// Competitions in the administration: competitions with their results, the season's evaluation, club records,
// disciplines, settings, and the coaches' links when the attendance lists (which have them too) are off.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="competitions" :tabs="shown" :active="tab" />
  <component :is="all[tab]" />
</template>
