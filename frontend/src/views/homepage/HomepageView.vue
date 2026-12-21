<script setup lang="ts">
// The website in the administration: review queue, pages, calendar, blog, photos, coaches' links and design.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import BlogTab from "./BlogTab.vue";
import CalendarTab from "./CalendarTab.vue";
import CoachesTab from "./CoachesTab.vue";
import DesignTab from "./DesignTab.vue";
import PagesTab from "./PagesTab.vue";
import PhotosTab from "./PhotosTab.vue";
import ReviewTab from "./ReviewTab.vue";

const { t } = useI18n();
const route = useRoute();
const tabs = {
  review: ReviewTab,
  pages: PagesTab,
  calendar: CalendarTab,
  blog: BlogTab,
  photos: PhotosTab,
  coaches: CoachesTab,
  design: DesignTab,
} as const;
type Tab = keyof typeof tabs;
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && value in tabs ? (value as Tab) : "review";
});
</script>

<template>
  <div class="title-row">
    <h1>{{ t("nav.homepage") }}</h1>
    <a href="/" target="_blank" rel="noopener" class="button">{{ t("homepage.open") }}</a>
  </div>
  <nav class="tabs" :aria-label="t('nav.homepage')">
    <RouterLink
      v-for="(_, name) in tabs"
      :key="name"
      :to="{ name: 'homepage', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`homepage.tabs.${name}`) }}
    </RouterLink>
  </nav>
  <component :is="tabs[tab]" :key="tab" />
</template>

<style scoped>
.title-row {
  display: flex;
  align-items: center;
  gap: 12px;
  justify-content: space-between;
}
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
