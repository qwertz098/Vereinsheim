<script setup lang="ts">
// The website part of the coach's link (/coach#<token>, CoachApp.vue): posts and dates of the coach's own
// departments, with photos and the people on them. Everything goes to the editors for review.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import EventForm from "../../components/homepage/EventForm.vue";
import PhotoPanel from "../../components/homepage/PhotoPanel.vue";
import PostForm from "../../components/homepage/PostForm.vue";
import { useAction } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import type { CoachAuth } from "./types";
import { postDraft, type PostDraft } from "../../site/drafts";
import { coachEditing } from "../../site/editing";
import { useEventEditing } from "../../site/eventEditing";
import type { EventDetail, EventItem, PostDetail, PostItem } from "../../site/types";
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

const props = defineProps<{ auth: CoachAuth }>();
const emit = defineEmits<{ invalid: [] }>();
const { t, locale } = useI18n();
const auth = props.auth;
const start = ref<Start | null>(null);
const editing = coachEditing(auth, () => start.value?.groups ?? []);
const state = ref<"loading" | "ready" | "invalid" | "failed">("loading");
const loadError = ref<unknown>(null);
const post = ref<{ item: PostDetail | null; draft: PostDraft } | null>(null);
const { error, busy, run } = useAction();
const today = todayIso();
const calls = <T,>(path: string, data: object) => api.post<T>(`/public/homepage/coach/${path}`, { ...auth, ...data });
const eventForm = ref<InstanceType<typeof EventForm> | null>(null);
const event = useEventEditing({
  load: (id) => calls<EventDetail>("event", { id }),
  save: (payload, was, submit) => calls<EventDetail>("event/save", { ...payload, ...(was ? { id: was.id } : {}), submit }),
  attach: (id, file) => calls<EventDetail>("event/attachment/upload", { id, ...file }),
  detach: (id, attachmentId) => calls<EventDetail>("event/attachment/delete", { id, attachment_id: attachmentId }),
}, today);
const { draft: eventDraft, item: eventItem } = event;
const departments = computed(() => (start.value?.departments ?? []).map((d) => ({ id: d.id, label: d.name })));
const pages = computed(() => (start.value?.pages ?? []).map((p) => ({ id: p.id, label: p.title })));
const ownEvents = computed(() => (start.value?.events ?? []).map((e) => ({ id: e.id, label: `${formatDay(e.start_date, locale.value)} ${e.title}` })));
const firstDepartment = () => start.value?.departments[0]?.id ?? null;

async function load(): Promise<void> {
  try {
    start.value = await api.post<Start>("/public/homepage/coach/start", { ...auth });
    state.value = "ready";
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      emit("invalid");
      state.value = "invalid";
    } else {
      loadError.value = err;
      state.value = "failed";
    }
  }
}

const openPost = (id: number | null) =>
  run(async () => {
    event.close();
    const item = id ? await api.post<PostDetail>("/public/homepage/coach/post", { ...auth, id }) : null;
    const draft = postDraft(item, today);
    if (!item) draft.department_id = firstDepartment();
    post.value = { item, draft };
  });

const openEvent = (id: number | null) =>
  run(async () => {
    post.value = null;
    if (id) await event.open(id);
    else event.show(null);
    if (!id && eventDraft.value) eventDraft.value.department_id = firstDepartment();
  });

const savePost = (submit: boolean) =>
  run(async () => {
    const p = post.value;
    if (!p) return;
    const item = await api.post<PostDetail>("/public/homepage/coach/post/save", { ...auth, ...p.draft, ...(p.item ? { id: p.item.id } : {}), submit });
    post.value = { item, draft: postDraft(item, today) };
    await load();
  });

const saveEvent = (submit: boolean) =>
  run(async () => {
    try {
      await event.save(submit);
    } finally {
      await load(); // it is saved, even if a file was refused
    }
  });

// A contribution waiting for review is the editors' until the coach takes it back to change it.
const takeBack = (kind: "post" | "event", id: number) =>
  run(async () => {
    await api.post("/public/homepage/coach/take-back", { ...auth, kind, id });
    await load();
    if (kind === "post") await openPost(id);
    else await openEvent(id);
  });

const removeItem = (kind: "post" | "event", id: number) =>
  run(async () => {
    await api.post(`/public/homepage/coach/${kind}/delete`, { ...auth, id });
    post.value = null;
    event.close();
    await load();
  });

function insert(text: string): void {
  if (post.value) post.value.draft.body = `${post.value.draft.body.trimEnd()}\n\n${text}\n`;
}

onMounted(load);
</script>

<template>
  <div>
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
            <DeleteButton :key="`send ${post.item?.id}`" :label="t('homepage.coach.submit')" :question="t('homepage.coach.confirmSubmit')" tone="" :busy="busy" @confirm="savePost(true)" />
            <button type="button" @click="post = null">{{ t("common.close") }}</button>
            <DeleteButton :key="post.item.id" v-if="post.item" :label="t('common.delete')" :question="t('homepage.coach.confirmDelete')" :busy="busy" @confirm="removeItem('post', post.item.id)" />
          </div>
          <section v-if="post.item" class="stack">
            <h3>{{ t("homepage.tabs.photos") }}</h3>
            <PhotoPanel :editing="editing" :post-id="post.item.id" :photos="post.item.photos" :cover-id="post.draft.cover_photo_id" @insert="insert" @cover="post.draft.cover_photo_id = $event; savePost(false)" />
          </section>
          <p v-else class="muted">{{ t("homepage.posts.photosAfterSave") }}</p>
        </template>
      </form>

      <form v-if="eventDraft" class="card stack" @submit.prevent="saveEvent(false)">
        <h2>{{ eventItem ? eventItem.title : t("homepage.events.new") }}</h2>
        <p v-if="eventItem?.review_note" class="note">{{ t("homepage.note") }}: {{ eventItem.review_note }}</p>
        <p v-if="eventItem?.status === 'published'" class="note ok">{{ t("homepage.coach.published") }}</p>
        <div v-else-if="eventItem?.status === 'review'" class="note">
          {{ t("homepage.coach.waiting") }}
          <button type="button" @click="takeBack('event', eventItem.id)">{{ t("homepage.coach.takeBack") }}</button>
          <button type="button" @click="event.close()">{{ t("common.close") }}</button>
        </div>
        <template v-else>
          <EventForm
            ref="eventForm"
            v-model="eventDraft"
            :editing="editing"
            :departments="departments"
            :attachments="eventItem?.attachments ?? []"
            :busy="busy"
            :no-department="start.club_wide"
            @attach="(files) => run(() => event.addFiles(files))"
            @detach="(id) => run(() => event.detach(id))"
          />
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">{{ t("homepage.coach.saveDraft") }}</button>
            <DeleteButton :key="`send ${eventItem?.id}`" :label="t('homepage.coach.submit')" :question="t('homepage.coach.confirmSubmit')" tone="" :busy="busy" @confirm="saveEvent(true)" />
            <button type="button" @click="event.close()">{{ t("common.close") }}</button>
            <DeleteButton :key="eventItem.id" v-if="eventItem" :label="t('common.delete')" :question="t('homepage.coach.confirmDelete')" :busy="busy" @confirm="removeItem('event', eventItem.id)" />
          </div>
          <section v-if="eventItem" class="stack">
            <h3>{{ t("homepage.tabs.photos") }}</h3>
            <p class="muted">{{ t("homepage.events.photosIntro") }}</p>
            <PhotoPanel :editing="editing" :event-id="eventItem.id" :photos="eventItem.photos" @insert="eventForm?.insert($event)" @changed="run(event.refresh)" />
          </section>
          <p v-else class="muted">{{ t("homepage.events.photosAfterSave") }}</p>
        </template>
      </form>

      <div v-if="!post && !eventDraft" class="actions">
        <button type="button" class="primary" :disabled="!start.departments.length && !start.club_wide" @click="openPost(null)">{{ t("homepage.posts.new") }}</button>
        <button type="button" :disabled="!start.departments.length && !start.club_wide" @click="openEvent(null)">{{ t("homepage.events.new") }}</button>
      </div>

      <section class="card stack">
        <h2>{{ t("homepage.coach.mine") }}</h2>
        <p v-if="!start.posts.length && !start.events.length" class="muted">{{ t("homepage.coach.nothingYet") }}</p>
        <div v-for="p in start.posts" :key="`p${p.id}`" class="row">
          <button type="button" class="link grow" @click="openPost(p.id)">{{ p.title }}</button>
          <span class="muted">{{ t("homepage.review.post") }} · {{ formatDay(p.post_date, locale) }}</span>
          <StatusBadge :status="p.status" />
          <span v-if="p.review_note" class="note-mark" :title="p.review_note">{{ t("homepage.note") }}</span>
        </div>
        <div v-for="e in start.events" :key="`e${e.id}`" class="row">
          <button type="button" class="link grow" @click="openEvent(e.id)">{{ e.title }}</button>
          <span class="muted">{{ t("homepage.review.date") }} · {{ formatDay(e.start_date, locale) }}</span>
          <StatusBadge :status="e.status" />
          <span v-if="e.review_note" class="note-mark" :title="e.review_note">{{ t("homepage.note") }}</span>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.note-mark {
  font-size: 0.75rem;
  color: var(--warn);
}
h3 {
  margin: 8px 0 0;
}
</style>
