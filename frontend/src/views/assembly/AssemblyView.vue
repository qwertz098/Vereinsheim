<script setup lang="ts">
// Assemblies and bodies: meetings (agenda, invitation, check-in, votes, minutes), the bodies with their offices and
// holders, and the settings. The secretary (right "assembly.minutes") sees meetings only.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="assembly" :tabs="shown" :active="tab" />
  <component :is="all[tab]" />
</template>
