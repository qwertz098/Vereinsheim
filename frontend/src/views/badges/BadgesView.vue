<script setup lang="ts">
// The Sports Badge (module "badges", right "badges": board and membership role): people and settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { look } from "../../theme";
import SectionTabs from "../../components/SectionTabs.vue";
import PeopleTab from "./PeopleTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { people: PeopleTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
// the only setting is what coaches enter through their link, which the desktop app does not have
const tabs = computed(() => (Object.keys(all) as Tab[]).filter((x) => x !== "settings" || !look.local));
const tab = computed<Tab>(() => tabs.value.find((x) => x === route.params.tab) ?? "people");
</script>

<template>
  <h1>{{ t("nav.badges") }}</h1>
  <SectionTabs page="badges" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
