<script setup lang="ts">
// The Sports Badge (module "badges", right "badges": board and membership role): people and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
import PeopleTab from "./PeopleTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { people: PeopleTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => tabs.find((x) => x === route.params.tab) ?? "people");
</script>

<template>
  <h1>{{ t("nav.badges") }}</h1>
  <SectionTabs page="badges" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
