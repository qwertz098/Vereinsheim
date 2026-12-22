<script setup lang="ts">
// Coach payments (module "coachpay", right "coachpay": board and treasurer): settlement runs from the attendance
// lists, the confirmation of sessions coaches added, rates, people with their allowance and declarations, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { look } from "../../theme";
import SectionTabs from "../../components/SectionTabs.vue";
import ConfirmTab from "./ConfirmTab.vue";
import PeopleTab from "./PeopleTab.vue";
import RatesTab from "./RatesTab.vue";
import RunsTab from "./RunsTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { runs: RunsTab, confirm: ConfirmTab, rates: RatesTab, people: PeopleTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
// without coach links (desktop app) no coach adds sessions that would have to be confirmed; those of a restored backup
// are reached from the run they belong to
const tabs = computed(() => (Object.keys(all) as Tab[]).filter((x) => x !== "confirm" || !look.local || route.params.tab === "confirm"));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs.value as string[]).includes(value) ? (value as Tab) : "runs";
});
</script>

<template>
  <h1>{{ t("nav.coachpay") }}</h1>
  <SectionTabs page="coachpay" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
