<script setup lang="ts">
// Honours (module "honours", right "honours": board and membership role): the year's anniversaries and (the board)
// round birthdays, honours given with certificates and the list for the general assembly, kinds of honours, settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="honours" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
