<script setup lang="ts">
// Qualifications: the dashboard with traffic lights and each person's licences, cards and courses (with the police
// certificate notes for the board and the child protection officer), the kinds of qualifications, the settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="qualifications" :tabs="names" :active="tab" />
  <component :is="all[tab]" />
</template>
