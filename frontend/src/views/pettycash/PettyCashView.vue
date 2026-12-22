<script setup lang="ts">
// The petty cash (module "pettycash"): the cash book of each box for its keepers; boxes, reports and settings for the
// board and the treasurer (right "pettycash.all").
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { can } from "../../session";
import SectionTabs from "../../components/SectionTabs.vue";
import BoxesTab from "./BoxesTab.vue";
import CashBook from "./CashBook.vue";
import ReportTab from "./ReportTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { book: CashBook, boxes: BoxesTab, report: ReportTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = computed<Tab[]>(() => (can("pettycash.all") ? ["book", "boxes", "report", "settings"] : ["book"]));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && (tabs.value as string[]).includes(value) ? (value as Tab) : "book";
});
</script>

<template>
  <h1>{{ t("nav.pettycash") }}</h1>
  <SectionTabs v-if="tabs.length > 1" page="pettycash" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
