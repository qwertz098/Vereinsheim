<script setup lang="ts">
// The blog in the administration: posts with their photos and the pages that show them.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import PhotoPanel from "../../components/homepage/PhotoPanel.vue";
import PostForm from "../../components/homepage/PostForm.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { departmentChoices, loadStructure, setStatus } from "../../site/admin";
import { postDraft, type PostDraft } from "../../site/drafts";
import { adminEditing } from "../../site/editing";
import { href, type EventItem, type PostDetail, type PostItem } from "../../site/types";
import { publicBase } from "../../theme";
import CopyLink from "../../components/CopyLink.vue";
import StatusBadge from "./StatusBadge.vue";

const { t, locale } = useI18n();
const route = useRoute();
const posts = ref<PostItem[]>([]);
const total = ref(0);
const pages = ref<{ id: number; label: string }[]>([]);
const events = ref<{ id: number; label: string }[]>([]);
const current = ref<PostDetail | null>(null);
const draft = ref<PostDraft | null>(null);
const { error, busy, run } = useAction();
const today = todayIso();
const isNew = computed(() => draft.value !== null && current.value === null);

const load = () =>
  run(async () => {
    const res = await api.get<{ items: PostItem[]; total: number }>("/homepage/posts", { limit: 200 });
    posts.value = res.items;
    total.value = res.total;
  });

const open = (id: number) =>
  run(async () => {
    current.value = await api.get<PostDetail>(`/homepage/posts/${id}`);
    draft.value = postDraft(current.value, today);
  });

function startNew(): void {
  current.value = null;
  draft.value = postDraft(null, today);
}

const save = (publish = false) =>
  run(async () => {
    if (!draft.value) return;
    current.value = await api.post<PostDetail>("/homepage/posts", {
      ...draft.value,
      ...(current.value ? { id: current.value.id, updated_at: current.value.updated_at } : {}),
      publish,
    });
    draft.value = postDraft(current.value, today);
    await load();
  });
const unpublish = () =>
  run(async () => {
    if (!current.value) return;
    await setStatus("post", current.value, "draft");
    await open(current.value.id);
    await load();
  });
const remove = () =>
  run(async () => {
    if (!current.value) return;
    await api.del(`/homepage/posts/${current.value.id}`);
    current.value = null;
    draft.value = null;
    await load();
  });

function insert(text: string): void {
  if (draft.value) draft.value.body = `${draft.value.body.trimEnd()}\n\n${text}\n`;
}

onMounted(async () => {
  await run(loadStructure);
  await run(async () => {
    const [p, e] = await Promise.all([
      api.get<{ items: { id: number; title: string; parent_id: number | null }[] }>("/homepage/pages"),
      api.get<{ items: EventItem[] }>("/homepage/events"),
    ]);
    pages.value = p.items.map((x) => ({ id: x.id, label: x.parent_id ? `– ${x.title}` : x.title }));
    events.value = e.items.map((x) => ({ id: x.id, label: `${formatDay(x.start_date, locale.value)} ${x.title}` }));
  });
  await load();
  const wanted = Number(route.query.id);
  if (wanted) await open(wanted);
});
</script>

<template>
  <ErrorNote :error="error" />
  <div class="stack">
    <form v-if="draft" v-reveal="current?.id ?? 'new'" class="card stack" @submit.prevent="save()">
      <h2>{{ current ? current.title : t("homepage.posts.new") }}</h2>
      <p v-if="current" class="muted">
        <StatusBadge :status="current.status" /> {{ t("homepage.by", [current.author_name]) }}
        <template v-if="current.review_note"> · {{ t("homepage.note") }}: {{ current.review_note }}</template>
      </p>
      <PostForm v-model="draft" :editing="adminEditing" :departments="departmentChoices()" :pages="pages" :events="events" no-department />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button v-if="current?.status !== 'published'" type="button" :disabled="busy" @click="save(true)">{{ t("homepage.saveAndPublish") }}</button>
        <button v-else type="button" @click="unpublish">{{ t("homepage.unpublish") }}</button>
        <a v-if="current?.status === 'published' && current.path" class="button" :href="href(current.path)" target="_blank" rel="noopener">{{ t("homepage.view") }}</a>
        <button type="button" @click="draft = null; current = null">{{ t("common.close") }}</button>
        <span v-if="current" class="spacer" />
        <DeleteButton :key="current.id" v-if="current" :label="t('common.delete')" :question="t('homepage.posts.confirmDelete', [current.title])" :busy="busy" @confirm="remove" />
      </div>
      <section v-if="current" class="stack">
        <h3>{{ t("homepage.tabs.photos") }}</h3>
        <PhotoPanel
          :editing="adminEditing"
          :post-id="current.id"
          :photos="current.photos"
          :cover-id="draft.cover_photo_id"
          @insert="insert"
          @cover="draft.cover_photo_id = $event; save()"
        />
      </section>
      <p v-else-if="isNew" class="muted">{{ t("homepage.posts.photosAfterSave") }}</p>
      <CopyLink v-if="current" :link="`${publicBase()}/p/${current.code}`" :intro="t('homepage.shortLink')" />
    </form>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("homepage.tabs.blog") }}</h2>
        <button type="button" class="primary" @click="startNew">{{ t("homepage.posts.new") }}</button>
      </div>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("homepage.posts.date") }}</th>
            <th>{{ t("homepage.posts.title") }}</th>
            <th>{{ t("homepage.posts.about") }}</th>
            <th>{{ t("homepage.statusLabel") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in posts" :key="p.id">
            <td :data-label="t('homepage.posts.date')">{{ formatDay(p.post_date, locale) }}</td>
            <td class="wrap"><button type="button" class="link" @click="open(p.id)">{{ p.title }}</button></td>
            <td class="muted wrap">{{ [p.department_name, p.author_name, t("homepage.photos.count", p.photo_count)].filter(Boolean).join(" · ") }}</td>
            <td><StatusBadge :status="p.status" /></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!posts.length" class="muted">{{ t("homepage.posts.none") }}</p>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.head h2 {
  flex: 1;
  margin: 0;
}
h3 {
  margin: 8px 0 0;
}
.wrap {
  overflow-wrap: anywhere;
  hyphens: auto;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  white-space: normal;
  text-align: left;
}
</style>
