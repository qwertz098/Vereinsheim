<script setup lang="ts">
// What waits for the editors: coaches' contributions to review, photos that cannot be shown, missing settings.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { setStatus } from "../../site/admin";
import type { EventItem, PostItem } from "../../site/types";

interface Overview {
  pages: number;
  pages_published: number;
  events_upcoming: number;
  posts: number;
  review_posts: PostItem[];
  review_events: EventItem[];
  photos_blocked: number;
  photos_topic_ok: boolean;
  contact_topic_ok: boolean;
  has_calendar_page: boolean;
  has_blog_page: boolean;
}

const { t, locale } = useI18n();
const overview = ref<Overview | null>(null);
// sending back: the note for the coach is written here, below the contribution
const back = ref<{ key: string; note: string } | null>(null);
const { error, run } = useAction();
const load = () => run(async () => (overview.value = await api.get<Overview>("/homepage/overview")));

const decide = (kind: "post" | "event", item: PostItem | EventItem, publish: boolean, note = "") =>
  run(async () => {
    await setStatus(kind, item, publish ? "published" : "draft", note);
    back.value = null;
    await load();
  });

onMounted(load);
</script>

<template>
  <ErrorNote :error="error" />
  <div v-if="overview" class="stack">
    <p v-if="!overview.photos_topic_ok" class="note error">
      {{ t("homepage.review.noPhotosTopic") }} <RouterLink :to="{ name: 'homepage', params: { tab: 'photos' } }">{{ t("homepage.review.toSettings") }}</RouterLink>
    </p>
    <p v-if="!overview.contact_topic_ok" class="note">
      {{ t("homepage.review.noContactTopic") }} <RouterLink :to="{ name: 'homepage', params: { tab: 'photos' } }">{{ t("homepage.review.toSettings") }}</RouterLink>
    </p>
    <p v-if="!overview.has_calendar_page || !overview.has_blog_page" class="note">
      {{ t("homepage.review.noSpecialPages") }} <RouterLink :to="{ name: 'homepage', params: { tab: 'pages' } }">{{ t("homepage.tabs.pages") }}</RouterLink>
    </p>
    <div class="counts">
      <RouterLink class="card" :to="{ name: 'homepage', params: { tab: 'pages' } }"><strong>{{ overview.pages_published }}/{{ overview.pages }}</strong> {{ t("homepage.review.pagesPublished") }}</RouterLink>
      <RouterLink class="card" :to="{ name: 'homepage', params: { tab: 'calendar' } }"><strong>{{ overview.events_upcoming }}</strong> {{ t("homepage.review.upcoming") }}</RouterLink>
      <RouterLink class="card" :to="{ name: 'homepage', params: { tab: 'blog' } }"><strong>{{ overview.posts }}</strong> {{ t("homepage.review.posts") }}</RouterLink>
      <RouterLink class="card" :class="{ warn: overview.photos_blocked }" :to="{ name: 'homepage', params: { tab: 'photos' } }"><strong>{{ overview.photos_blocked }}</strong> {{ t("homepage.review.blocked") }}</RouterLink>
    </div>
    <section class="card stack">
      <h2>{{ t("homepage.review.queue") }}</h2>
      <p v-if="!overview.review_posts.length && !overview.review_events.length" class="muted">{{ t("homepage.review.nothing") }}</p>
      <template v-for="entry in [...overview.review_posts.map((item) => ({ kind: 'post' as const, item })), ...overview.review_events.map((item) => ({ kind: 'event' as const, item }))]" :key="`${entry.kind}${entry.item.id}`">
        <div class="item">
          <div class="grow">
            <strong>{{ entry.item.title }}</strong>
            <span class="muted">
              · {{ entry.kind === "post" ? t("homepage.review.post") : t("homepage.review.date") }}
              · {{ entry.kind === "event" ? formatDay((entry.item as EventItem).start_date, locale) : "" }} {{ entry.item.author_name }} · {{ entry.item.department_name }}
              <template v-if="entry.kind === 'post'"> · {{ t("homepage.photos.count", (entry.item as PostItem).photo_count) }}</template>
            </span>
          </div>
          <RouterLink class="button" :to="{ name: 'homepage', params: { tab: entry.kind === 'post' ? 'blog' : 'calendar' }, query: { id: entry.item.id } }">{{ t("homepage.review.open") }}</RouterLink>
          <button type="button" class="primary" @click="decide(entry.kind, entry.item, true)">{{ t("homepage.publish") }}</button>
          <button type="button" @click="back = { key: `${entry.kind}${entry.item.id}`, note: '' }">{{ t("homepage.review.sendBack") }}</button>
        </div>
        <form v-if="back?.key === `${entry.kind}${entry.item.id}`" class="stack send-back" @submit.prevent="decide(entry.kind, entry.item, false, back.note)">
          <label class="field"><span>{{ t("homepage.review.notePrompt") }}</span><textarea v-model="back.note" rows="3" maxlength="1000" /></label>
          <div class="actions">
            <button class="primary" type="submit">{{ t("homepage.review.sendBack") }}</button>
            <button type="button" @click="back = null">{{ t("common.cancel") }}</button>
          </div>
        </form>
      </template>
    </section>
  </div>
</template>

<style scoped>
.counts {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 10px;
}
.counts a {
  color: var(--fg);
  text-decoration: none;
}
.counts strong {
  font-size: 1.4rem;
  display: block;
}
.counts .warn strong {
  color: var(--warn);
}
.item {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  padding: 8px 0;
  border-top: 1px solid var(--line);
}
.grow {
  flex: 1;
  min-width: 200px;
  overflow-wrap: anywhere;
}
.send-back {
  padding: 0 0 8px;
}
</style>
