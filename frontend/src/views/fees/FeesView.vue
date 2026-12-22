<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
import BankImport from "./BankImport.vue";
import FeeRates from "./FeeRates.vue";
import FeeRuns from "./FeeRuns.vue";
import FeeSettings from "./FeeSettings.vue";
import OpenItems from "./OpenItems.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = { runs: FeeRuns, open: OpenItems, import: BankImport, rates: FeeRates, settings: FeeSettings } as const;
type Tab = keyof typeof tabs;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in tabs ? (value as Tab) : "runs";
});
</script>

<template>
  <h1>{{ t("nav.fees") }}</h1>
  <SectionTabs page="fees" :tabs="Object.keys(tabs)" :active="tab" />
  <component :is="tabs[tab]" />
</template>
