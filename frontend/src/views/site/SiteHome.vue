<script setup lang="ts">
// The start page: start picture with title and text, the club's introduction, departments, next dates, newest posts.
import { useI18n } from "vue-i18n";

import EventCard from "../../components/site/EventCard.vue";
import PostCards from "../../components/site/PostCards.vue";
import { site } from "../../site/state";
import { href, type Home } from "../../site/types";

defineProps<{ home: Home }>();
const { t } = useI18n();
</script>

<template>
  <div class="home">
    <section class="hero" :class="{ 'with-picture': home.hero }">
      <img v-if="home.hero" :src="home.hero.url" :alt="home.hero.alt" :width="home.hero.width" :height="home.hero.height" />
      <div class="hero-text">
        <h1>{{ home.title }}</h1>
        <p v-if="home.text">{{ home.text }}</p>
      </div>
    </section>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
    <section v-if="home.page" class="prose intro" v-html="home.page.html" />
    <section v-if="home.departments.length">
      <h2 class="section-title">{{ t("site.departments") }}</h2>
      <div class="departments">
        <RouterLink v-for="d in home.departments" :key="d.path" :to="href(d.path)" class="department">
          <img v-if="d.photo" :src="d.photo.thumb_url" :alt="d.photo.alt" loading="lazy" />
          <strong>{{ d.title }}</strong>
          <span v-if="d.summary" class="muted">{{ d.summary }}</span>
        </RouterLink>
      </div>
    </section>
    <div class="columns">
      <section v-if="home.events.length" class="home-events">
        <h2 class="section-title">{{ t("site.nextDates") }}</h2>
        <EventCard v-for="e in home.events" :key="e.id" :event="e" />
        <RouterLink v-if="site?.calendar_path" :to="href(site.calendar_path)">{{ t("site.allDates") }}</RouterLink>
      </section>
      <section v-if="home.posts.length">
        <h2 class="section-title">{{ t("site.news") }}</h2>
        <PostCards :posts="home.posts" />
        <p v-if="site?.blog_path"><RouterLink :to="href(site.blog_path)">{{ t("site.allPosts") }}</RouterLink></p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.departments {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
}
.department {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0 0 12px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  overflow: hidden;
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
  color: var(--fg);
  text-decoration: none;
}
.department > :not(img) {
  padding: 0 12px;
}
.department strong {
  padding-top: 10px;
}
.department img {
  width: 100%;
  height: 130px;
  object-fit: cover;
}
.columns {
  display: flex;
  flex-direction: column;
}
</style>
