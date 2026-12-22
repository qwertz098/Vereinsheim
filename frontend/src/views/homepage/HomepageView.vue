<script setup lang="ts">
// The website in the administration: review queue, pages, calendar, blog, photos, coaches' links and design.
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import SectionTabs from "../../components/SectionTabs.vue";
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
  <SectionTabs page="homepage" :tabs="Object.keys(tabs)" :active="tab" />
  <component :is="tabs[tab]" :key="tab" />
</template>
