<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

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
  <nav class="tabs" :aria-label="t('nav.messages')">
    <RouterLink
      v-for="(_, name) in tabs"
      :key="name"
      :to="{ name: 'messages', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`messages.tabs.${name}`) }}
    </RouterLink>
  </nav>
  <component :is="tabs[tab]" />
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 16px;
  overflow-x: auto;
}
.tabs a {
  padding: 8px 12px;
  color: var(--muted);
  text-decoration: none;
  border-bottom: 2px solid transparent;
  white-space: nowrap;
}
.tabs a.active {
  color: var(--fg);
  border-bottom-color: var(--accent);
}
</style>
