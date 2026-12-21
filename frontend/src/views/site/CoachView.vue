<script setup lang="ts">
// A coach writes for the website through a personal link (/redaktion#<token>): posts and dates of their own
// departments, with photos and the people on them. Everything goes to the editors for review.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import EventForm from "../../components/homepage/EventForm.vue";
import PhotoPanel from "../../components/homepage/PhotoPanel.vue";
import PostForm from "../../components/homepage/PostForm.vue";
import PublicFrame from "../../components/PublicFrame.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { forgetLink, linkToken } from "../../publicLink";
import { eventDraft, eventPayload, postDraft, type EventDraft, type PostDraft } from "../../site/drafts";
import { coachEditing } from "../../site/editing";
import type { EventItem, PostDetail, PostItem } from "../../site/types";
import StatusBadge from "../homepage/StatusBadge.vue";

interface Start {
  first_name: string;
  departments: { id: number; name: string }[];
  club_wide: boolean;
  pages: { id: number; title: string }[];
  groups: { id: number; title: string }[];
  posts: PostItem[];
  events: EventItem[];
  expires_at: string | null;
}

const KIND = "homepage";
const { t, locale } = useI18n();
const token = linkToken(KIND, useRouter());
const start = ref<Start | null>(null);
const editing = coachEditing(token, () => start.value?.groups ?? []);
const state = ref<"loading" | "ready" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const post = ref<{ item: PostDetail | null; draft: PostDraft } | null>(null);
const event = ref<{ item: EventItem | null; draft: EventDraft } | null>(null);
const { error, busy, run } = useAction();
const today = todayIso();
const departments = computed(() => (start.value?.departments ?? []).map((d) => ({ id: d.id, label: d.name })));
const pages = computed(() => (start.value?.pages ?? []).map((p) => ({ id: p.id, label: p.title })));
const ownEvents = computed(() => (start.value?.events ?? []).map((e) => ({ id: e.id, label: `${formatDay(e.start_date, locale.value)} ${e.title}` })));
const firstDepartment = () => start.value?.departments[0]?.id ?? null;

async function load(): Promise<void> {
  if (!token) {
    state.value = "invalid";
    return;
  }
  try {
    start.value = await api.post<Start>("/public/homepage/coach/start", { token });
    state.value = "ready";
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      forgetLink(KIND);
      state.value = "invalid";
    } else {
      loadError.value = err;
      state.value = "failed";
    }
  }
}

const openPost = (id: number | null) =>
  run(async () => {
    event.value = null;
    const item = id ? await api.post<PostDetail>("/public/homepage/coach/post", { token, id }) : null;
    const draft = postDraft(item, today);
    if (!item) draft.department_id = firstDepartment();
    post.value = { item, draft };
  });

function openEvent(e: EventItem | null): void {
  post.value = null;
  const draft = eventDraft(e, today);
  if (!e) draft.department_id = firstDepartment();
  event.value = { item: e, draft };
}

const savePost = (submit: boolean) =>
  run(async () => {
    const p = post.value;
    if (!p) return;
    if (submit && !confirm(t("homepage.coach.confirmSubmit"))) return;
    const item = await api.post<PostDetail>("/public/homepage/coach/post/save", { token, ...p.draft, ...(p.item ? { id: p.item.id } : {}), submit });
    post.value = { item, draft: postDraft(item, today) };
    await load();
  });

const saveEvent = (submit: boolean) =>
  run(async () => {
    const e = event.value;
    if (!e) return;
    if (submit && !confirm(t("homepage.coach.confirmSubmit"))) return;
    const item = await api.post<EventItem>("/public/homepage/coach/event/save", { token, ...eventPayload(e.draft), ...(e.item ? { id: e.item.id } : {}), submit });
    event.value = { item, draft: eventDraft(item, today) };
    await load();
  });

// A contribution waiting for review is the editors' until the coach takes it back to change it.
const takeBack = (kind: "post" | "event", id: number) =>
  run(async () => {
    await api.post("/public/homepage/coach/take-back", { token, kind, id });
    await load();
    if (kind === "post") await openPost(id);
    else openEvent(start.value?.events.find((e) => e.id === id) ?? null);
  });

const removeItem = (kind: "post" | "event", id: number) =>
  run(async () => {
    if (!confirm(t("homepage.coach.confirmDelete"))) return;
    await api.post(`/public/homepage/coach/${kind}/delete`, { token, id });
    post.value = null;
    event.value = null;
    await load();
  });

function insert(text: string): void {
  if (post.value) post.value.draft.body = `${post.value.draft.body.trimEnd()}\n\n${text}\n`;
}

onMounted(load);
</script>

<template>
  <PublicFrame>
    <p v-if="state === 'loading'" class="muted">…</p>
    <div v-else-if="state === 'invalid'" class="card">
      <h1>{{ t("join.invalidTitle") }}</h1>
      <p>{{ t("join.invalid") }}</p>
    </div>
    <div v-else-if="state === 'failed'" class="card stack">
      <ErrorNote :error="loadError" />
      <div class="actions"><button class="primary" type="button" @click="load">{{ t("common.retry") }}</button></div>
    </div>
    <div v-else-if="start" class="stack">
      <h1>{{ t("homepage.coach.hello", [start.first_name]) }}</h1>
      <p class="muted">{{ t("homepage.coach.intro", [start.departments.map((d) => d.name).join(", ") || "–"]) }}</p>
      <p v-if="!start.departments.length && !start.club_wide" class="note error">{{ t("homepage.coach.noDepartments") }}</p>
      <ErrorNote :error="error" />

      <form v-if="post" class="card stack" @submit.prevent="savePost(false)">
        <h2>{{ post.item ? post.item.title : t("homepage.posts.new") }}</h2>
        <p v-if="post.item?.review_note" class="note">{{ t("homepage.note") }}: {{ post.item.review_note }}</p>
        <p v-if="post.item?.status === 'published'" class="note ok">{{ t("homepage.coach.published") }}</p>
        <div v-else-if="post.item?.status === 'review'" class="note">
          {{ t("homepage.coach.waiting") }}
          <button type="button" @click="takeBack('post', post.item.id)">{{ t("homepage.coach.takeBack") }}</button>
          <button type="button" @click="post = null">{{ t("common.close") }}</button>
        </div>
        <template v-else>
          <PostForm v-model="post.draft" :editing="editing" :departments="departments" :pages="pages" :events="ownEvents" :no-department="start.club_wide" />
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("homepage.coach.saveDraft") }}</button>
            <button type="button" :disabled="busy" @click="savePost(true)">{{ t("homepage.coach.submit") }}</button>
            <button v-if="post.item" type="button" class="danger" @click="removeItem('post', post.item.id)">{{ t("common.delete") }}</button>
            <button type="button" @click="post = null">{{ t("common.close") }}</button>
          </div>
          <section v-if="post.item" class="stack">
            <h3>{{ t("homepage.tabs.photos") }}</h3>
            <PhotoPanel :editing="editing" :post-id="post.item.id" :photos="post.item.photos" :cover-id="post.draft.cover_photo_id" @insert="insert" @cover="post.draft.cover_photo_id = $event; savePost(false)" />
          </section>
          <p v-else class="muted">{{ t("homepage.posts.photosAfterSave") }}</p>
        </template>
      </form>

      <form v-if="event" class="card stack" @submit.prevent="saveEvent(false)">
        <h2>{{ event.item ? event.item.title : t("homepage.events.new") }}</h2>
        <p v-if="event.item?.review_note" class="note">{{ t("homepage.note") }}: {{ event.item.review_note }}</p>
        <p v-if="event.item?.status === 'published'" class="note ok">{{ t("homepage.coach.published") }}</p>
        <div v-else-if="event.item?.status === 'review'" class="note">
          {{ t("homepage.coach.waiting") }}
          <button type="button" @click="takeBack('event', event.item.id)">{{ t("homepage.coach.takeBack") }}</button>
          <button type="button" @click="event = null">{{ t("common.close") }}</button>
        </div>
        <template v-else>
          <EventForm v-model="event.draft" :editing="editing" :departments="departments" :no-department="start.club_wide" />
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("homepage.coach.saveDraft") }}</button>
            <button type="button" :disabled="busy" @click="saveEvent(true)">{{ t("homepage.coach.submit") }}</button>
            <button v-if="event.item" type="button" class="danger" @click="removeItem('event', event.item.id)">{{ t("common.delete") }}</button>
            <button type="button" @click="event = null">{{ t("common.close") }}</button>
          </div>
        </template>
      </form>

      <div v-if="!post && !event" class="actions">
        <button type="button" class="primary" :disabled="!start.departments.length && !start.club_wide" @click="openPost(null)">{{ t("homepage.posts.new") }}</button>
        <button type="button" :disabled="!start.departments.length && !start.club_wide" @click="openEvent(null)">{{ t("homepage.events.new") }}</button>
      </div>

      <section class="card stack">
        <h2>{{ t("homepage.coach.mine") }}</h2>
        <p v-if="!start.posts.length && !start.events.length" class="muted">{{ t("homepage.coach.nothingYet") }}</p>
        <div v-for="p in start.posts" :key="`p${p.id}`" class="row">
          <button type="button" class="link" @click="openPost(p.id)">{{ p.title }}</button>
          <span class="muted">{{ t("homepage.review.post") }} · {{ formatDay(p.post_date, locale) }}</span>
          <StatusBadge :status="p.status" />
          <span v-if="p.review_note" class="note-mark" :title="p.review_note">{{ t("homepage.note") }}</span>
        </div>
        <div v-for="e in start.events" :key="`e${e.id}`" class="row">
          <button type="button" class="link" @click="openEvent(e)">{{ e.title }}</button>
          <span class="muted">{{ t("homepage.review.date") }} · {{ formatDay(e.start_date, locale) }}</span>
          <StatusBadge :status="e.status" />
          <span v-if="e.review_note" class="note-mark" :title="e.review_note">{{ t("homepage.note") }}</span>
        </div>
      </section>
      <p v-if="start.expires_at" class="muted small">{{ t("homepage.coaches.until", [formatDay(start.expires_at.slice(0, 10), locale)]) }}</p>
    </div>
  </PublicFrame>
</template>

<style scoped>
.row {
  overflow-wrap: anywhere;
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  white-space: normal;
  text-align: left;
  font-weight: 500;
}
.note-mark {
  font-size: 0.75rem;
  color: var(--warn);
}
.small {
  font-size: 0.8rem;
}
h3 {
  margin: 8px 0 0;
}
</style>
