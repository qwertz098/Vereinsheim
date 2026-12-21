<script setup lang="ts">
// The club's terms of use, privacy notice and imprint as links in the footer of public pages (portal, coach page,
// website); a document of the club's own opens /terms/<doc>, a link opens where the club points.
import { onMounted } from "vue";
import { useI18n } from "vue-i18n";

import { loadTerms, terms, termsHref } from "../terms";

const { locale } = useI18n();
onMounted(() => void loadTerms());
</script>

<template>
  <nav v-if="terms.items.length" class="terms-links" :aria-label="terms.items.map((d) => d.titles[locale] ?? d.titles.en).join(', ')">
    <template v-for="d in terms.items" :key="d.doc">
      <RouterLink v-if="d.mode === 'text'" :to="termsHref(d)">{{ d.titles[locale] ?? d.titles.en }}</RouterLink>
      <a v-else :href="termsHref(d)" :target="d.url.startsWith('/') ? undefined : '_blank'" rel="noopener">{{ d.titles[locale] ?? d.titles.en }}</a>
    </template>
  </nav>
</template>

<style scoped>
.terms-links {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 4px 16px;
  font-size: 0.85rem;
  padding-top: 16px;
}
.terms-links a {
  color: var(--muted);
}
</style>
