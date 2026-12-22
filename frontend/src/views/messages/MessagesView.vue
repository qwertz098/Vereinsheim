<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
import MessageCompose from "./MessageCompose.vue";
import MessageLog from "./MessageLog.vue";
import MessageSettings from "./MessageSettings.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = { new: MessageCompose, log: MessageLog, settings: MessageSettings } as const;
type Tab = keyof typeof tabs;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in tabs ? (value as Tab) : "new";
});
</script>

<template>
  <h1>{{ t("nav.messages") }}</h1>
  <SectionTabs page="messages" :tabs="Object.keys(tabs)" :active="tab" />
  <component :is="tabs[tab]" />
</template>
