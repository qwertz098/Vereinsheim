<script setup lang="ts">
// Every address of the website goes through here: the server says what it shows (paths.resolve: a page of the
// club's structure, a post or date below it, or where an old address or short link leads now).
import { ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import EventCard from "../../components/site/EventCard.vue";
import EventResults from "../../components/site/EventResults.vue";
import { modules } from "../../modules";
import { setHead } from "../../site/state";
import { href, type Resolved } from "../../site/types";
import NotFound from "../NotFound.vue";
import SiteCalendar from "./SiteCalendar.vue";
import SiteHome from "./SiteHome.vue";
import SitePage from "./SitePage.vue";
import SitePost from "./SitePost.vue";

const route = useRoute();
const router = useRouter();
const shown = ref<Resolved | null>(null);
const missing = ref(false);
const error = ref<unknown>(null);

watch(
  () => route.path,
  async (path) => {
    missing.value = false;
    error.value = null;
    try {
      const found = await api.get<Resolved>("/public/homepage/resolve", { path: decodeURIComponent(path).replace(/^\/+|\/+$/g, "") });
      if (route.path !== path) return; // the reader went on meanwhile: this answer is for another page
      if (found.kind === "redirect") {
        await router.replace({ path: href(found.to), query: route.query, hash: route.hash });
        return;
      }
      shown.value = found;
      if (found.kind === "page" && found.page) setHead(found.page.title, found.page.summary);
      else if (found.kind === "post" && found.post) setHead(found.post.title, found.post.summary);
      else if (found.kind === "event" && found.event) setHead(found.event.title);
      else setHead("", found.home?.page?.summary);
    } catch (err) {
      if (route.path !== path) return;
      shown.value = null;
      if (err instanceof ApiError && err.status === 404) missing.value = true;
      else error.value = err;
    }
  },
  { immediate: true },
);
</script>

<template>
  <NotFound v-if="missing" />
  <ErrorNote :error="error" />
  <template v-if="shown">
    <SiteHome v-if="shown.kind === 'home' && shown.home" :home="shown.home" />
    <SiteCalendar v-else-if="shown.kind === 'page' && shown.page?.kind === 'calendar'" :page="shown.page" />
    <SitePage v-else-if="shown.kind === 'page' && shown.page" :page="shown.page" />
    <SitePost v-else-if="shown.kind === 'post' && shown.post" :post="shown.post" />
    <article v-else-if="shown.kind === 'event' && shown.event" class="event-page">
      <nav v-if="shown.page" class="crumbs"><RouterLink :to="href(shown.page.path)">{{ shown.page.title }}</RouterLink> ›</nav>
      <EventCard :event="shown.event" open />
      <EventResults v-if="modules.competitions" :event-id="shown.event.id" />
    </article>
  </template>
</template>

<style scoped>
.crumbs {
  font-size: 0.9rem;
  margin-bottom: 8px;
}
</style>
