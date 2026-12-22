<script setup lang="ts">
// The administration of the members' area (module and right "memberarea": board and membership role): who has an
// access, inviting, links, blocking; settings.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
import AccessTab from "./AccessTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { access: AccessTab, settings: SettingsTab } as const;
type Tab = keyof typeof all;
const tabs = Object.keys(all) as Tab[];
const tab = computed<Tab>(() => (route.params.tab === "settings" ? "settings" : "access"));
</script>

<template>
  <h1>{{ t("nav.memberarea") }}</h1>
  <SectionTabs page="memberarea" :tabs="tabs" :active="tab" />
  <component :is="all[tab]" />
</template>
