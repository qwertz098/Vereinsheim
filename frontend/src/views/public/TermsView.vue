<script setup lang="ts">
// One of the club's terms (/terms/terms, /terms/privacy, /terms/imprint): its text as HTML made by the server's safe
// Markdown renderer (no raw HTML, safe links only), with version and day; a link of the club's is followed.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { look } from "../../theme";

interface Page {
  doc: string;
  mode: "none" | "text" | "link";
  title: string;
  html: string;
  url: string;
  version: number;
  stamp: string;
}

const { t, locale } = useI18n();
const route = useRoute();
const page = ref<Page | null>(null);
const error = ref<unknown>(null);

async function load(): Promise<void> {
  error.value = null;
  const doc = String(route.params.doc ?? "");
  if (!["terms", "privacy", "imprint"].includes(doc)) {
    page.value = { doc, mode: "none", title: "", html: "", url: "", version: 0, stamp: "" };
    return;
  }
  try {
    page.value = await api.get<Page>("/public/club/terms/page", { doc });
    if (page.value.mode === "link" && page.value.url.startsWith("https://")) window.location.replace(page.value.url);
  } catch (err) {
    error.value = err;
  }
}

const print = () => window.print();

watch([() => route.params.doc, locale], load, { immediate: true });
</script>

<template>
  <PublicFrame>
    <ErrorNote :error="error" />
    <article v-if="page && page.mode === 'text'" class="card stack terms">
      <!-- eslint-disable-next-line vue/no-v-html -- the server's renderer allows no raw HTML (homepage/markdown.py) -->
      <div class="terms-text" v-html="page.html" />
      <p class="muted small">{{ page.stamp }}</p>
      <!-- the desktop app gives the notice out on paper -->
      <div v-if="look.local" class="actions print"><button type="button" @click="print">{{ t("terms.print") }}</button></div>
    </article>
    <div v-else-if="page && page.mode === 'link'" class="card">
      <a :href="page.url" rel="noopener">{{ page.title }}</a>
    </div>
    <div v-else-if="page" class="card">
      <p>{{ t("terms.notPublished") }}</p>
    </div>
  </PublicFrame>
</template>

<style scoped>
@media print {
  .print {
    display: none;
  }
  .terms {
    border: 0;
    box-shadow: none;
    padding: 0;
  }
}
.terms-text {
  overflow-wrap: anywhere;
}
.terms-text :deep(blockquote) {
  border-left: 4px solid var(--warn, #a86400);
  margin: 0;
  padding: 4px 12px;
}
</style>
