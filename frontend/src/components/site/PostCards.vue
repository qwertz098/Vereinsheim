<script setup lang="ts">
import { useI18n } from "vue-i18n";

import { formatDay } from "../../dates";
import { href, type PostCard } from "../../site/types";

defineProps<{ posts: PostCard[] }>();
const { locale } = useI18n();
</script>

<template>
  <div class="cards">
    <RouterLink v-for="p in posts" :key="p.path" :to="href(p.path)" class="post-card">
      <img v-if="p.cover" :src="p.cover.thumb_url" :alt="p.cover.alt" loading="lazy" :width="p.cover.width" :height="p.cover.height" />
      <div class="text">
        <span class="muted small">{{ formatDay(p.post_date, locale) }}<template v-if="p.department"> · {{ p.department.name }}</template></span>
        <strong>{{ p.title }}</strong>
        <span v-if="p.summary" class="summary">{{ p.summary }}</span>
      </div>
    </RouterLink>
  </div>
</template>

<style scoped>
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
.post-card {
  display: flex;
  flex-direction: column;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  overflow: hidden;
  color: var(--fg);
  text-decoration: none;
}
.post-card:hover {
  border-color: var(--accent-text);
}
.post-card img {
  width: 100%;
  height: 160px;
  object-fit: cover;
}
.text {
  min-width: 0;
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px 12px;
}
.small {
  font-size: 0.8rem;
}
.summary {
  color: var(--muted);
  font-size: 0.9rem;
}
</style>
