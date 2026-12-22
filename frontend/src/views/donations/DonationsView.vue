<script setup lang="ts">
// Donations (module "donations", right "donations": board and treasurer): donations of money, in kind and
// expense waivers, receipts after the official German samples, donors and the club's tax data.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
import DonationsTab from "./DonationsTab.vue";
import DonorsTab from "./DonorsTab.vue";
import ReceiptsTab from "./ReceiptsTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { donations: DonationsTab, receipts: ReceiptsTab, donors: DonorsTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs as string[]).includes(value) ? (value as Tab) : "donations";
});
</script>

<template>
  <h1>{{ t("nav.donations") }}</h1>
  <SectionTabs page="donations" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
