<script setup lang="ts">
// A page of the website: its content, the pages above and below, the next dates of a department and the page's
// blog (a blog page shows every post).
import { useI18n } from "vue-i18n";

import BlogList from "../../components/site/BlogList.vue";
import EventCard from "../../components/site/EventCard.vue";
import { site } from "../../site/state";
import { href, type PublicPage } from "../../site/types";

defineProps<{ page: PublicPage }>();
const { t } = useI18n();
</script>

<template>
  <article class="page">
    <nav v-if="page.parent" class="crumbs"><RouterLink :to="href(page.parent.path)">{{ page.parent.title }}</RouterLink> ›</nav>
    <figure v-if="page.photo" class="hero with-picture">
      <img :src="page.photo.url" :alt="page.photo.alt" :width="page.photo.width" :height="page.photo.height" />
    </figure>
    <h1>{{ page.title }}</h1>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
    <div class="prose" v-html="page.html" />
    <nav v-if="page.children.length" class="children" :aria-label="t('site.subPages')">
      <RouterLink v-for="c in page.children" :key="c.path" :to="href(c.path)" class="button">{{ c.title }}</RouterLink>
    </nav>
    <section v-if="page.events.length">
      <h2 class="section-title">{{ t("site.nextDates") }}</h2>
      <EventCard v-for="e in page.events" :key="e.id" :event="e" />
      <p v-if="site?.calendar_path"><RouterLink :to="{ path: href(site.calendar_path), query: { department: page.path } }">{{ t("site.allDates") }}</RouterLink></p>
    </section>
    <section v-if="page.blog">
      <h2 v-if="page.kind !== 'blog'" class="section-title">{{ t("site.news") }}</h2>
      <BlogList :page="page.path" :first="page.blog" />
    </section>
  </article>
</template>

<style scoped>
.page {
  min-width: 0;
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
}
.crumbs {
  font-size: 0.9rem;
  margin-bottom: 8px;
}
.children {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}
.children .button {
  white-space: normal;
}
</style>
