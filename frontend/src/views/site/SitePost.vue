<script setup lang="ts">
// One blog post with its photos (only those that may be shown; the server leaves the others out).
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import EventCard from "../../components/site/EventCard.vue";
import { formatDay } from "../../dates";
import { href, type PublicPhoto, type PublicPost } from "../../site/types";
import WbIcon from "../../components/WbIcon.vue";

const props = defineProps<{ post: PublicPost }>();
const { t, locale } = useI18n();
const big = ref<PublicPhoto | null>(null);
const index = computed(() => (big.value ? props.post.photos.findIndex((p) => p.id === big.value?.id) : -1));

function step(by: number): void {
  const photos = props.post.photos;
  if (index.value < 0 || !photos.length) return;
  big.value = photos[(index.value + by + photos.length) % photos.length] ?? null;
}

</script>

<template>
  <article class="post">
    <p class="muted">
      {{ formatDay(post.post_date, locale) }}
      <template v-if="post.department">
        ·
        <RouterLink v-if="post.department.path" :to="href(post.department.path)">{{ post.department.name }}</RouterLink>
        <span v-else>{{ post.department.name }}</span>
      </template>
    </p>
    <h1>{{ post.title }}</h1>
    <p v-if="post.summary" class="lead">{{ post.summary }}</p>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
    <div class="prose" v-html="post.html" />
    <section v-if="post.photos.length" class="gallery" :aria-label="t('site.photos')">
      <button v-for="p in post.photos" :key="p.id" type="button" class="thumb" @click="big = p">
        <img :src="p.thumb_url" :alt="p.alt" loading="lazy" />
      </button>
    </section>
    <section v-if="post.event">
      <h2 class="section-title">{{ t("site.theDate") }}</h2>
      <EventCard :event="post.event" />
    </section>
    <p v-if="post.page"><RouterLink :to="href(post.page.path)">{{ post.page.title }}</RouterLink></p>
    <div v-if="big" class="viewer" role="dialog" :aria-label="big.caption || t('site.photos')" @click.self="big = null" @keydown.esc="big = null">
      <figure>
        <img :src="big.url" :alt="big.alt" />
        <figcaption v-if="big.caption">{{ big.caption }}</figcaption>
      </figure>
      <div class="viewer-actions">
        <button v-if="post.photos.length > 1" type="button" :aria-label="t('site.previousPhoto')" @click="step(-1)"><WbIcon name="chevLeft" /></button>
        <button type="button" @click="big = null">{{ t("common.close") }}</button>
        <button v-if="post.photos.length > 1" type="button" :aria-label="t('site.nextPhoto')" @click="step(1)"><WbIcon name="chevRight" /></button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.post {
  min-width: 0;
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
}
.lead {
  font-size: 1.1rem;
}
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 8px;
  margin-top: 16px;
}
.thumb {
  padding: 0;
  border: 0;
  min-height: 0;
  background: none;
}
.thumb img {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: var(--radius);
}
.viewer {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgba(0, 0, 0, 0.88);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 12px;
}
.viewer figure {
  margin: 0;
  text-align: center;
  color: #fff;
}
.viewer img {
  max-width: 100%;
  max-height: 80vh;
}
.viewer-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
</style>
