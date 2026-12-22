<script setup lang="ts">
// Pages in two levels: the start page, department pages (with their groups' pages below), and free pages. Every
// page has its content and can show a blog.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import CopyLink from "../../components/CopyLink.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import WbIcon from "../../components/WbIcon.vue";
import MarkdownEditor from "../../components/homepage/MarkdownEditor.vue";
import PhotoChooser from "../../components/homepage/PhotoChooser.vue";
import { useAction, vReveal } from "../../composables";
import { setStatus } from "../../site/admin";
import { adminEditing } from "../../site/editing";
import { href, type Status } from "../../site/types";
import { publicBase } from "../../theme";
import StatusBadge from "./StatusBadge.vue";

interface Page {
  id: number;
  kind: "home" | "department" | "page" | "calendar" | "blog";
  slug: string;
  path: string;
  code: string;
  updated_at: string;
  department_id: number | null;
  department_name: string;
  group_id: number | null;
  parent_id: number | null;
  title: string;
  summary: string;
  body: string;
  photo_id: number | null;
  in_menu: boolean;
  in_footer: boolean;
  show_blog: boolean;
  sort: number;
  status: Status;
}
interface PageList {
  items: Page[];
  departments_without_page: { id: number; name: string }[];
  groups_without_page: { id: number; name: string; department_id: number | null }[];
}
interface Redirect {
  id: number;
  path: string;
  to: string | null;
  created_at: string;
}
type Draft = Omit<Page, "id" | "status" | "department_name" | "path" | "code" | "updated_at"> & { id: number | null; updated_at: string | null };

const { t } = useI18n();
const list = ref<PageList | null>(null);
const redirects = ref<Redirect[]>([]);
const draft = ref<Draft | null>(null);
const { error, busy, run } = useAction();
const tops = computed(() => (list.value?.items ?? []).filter((p) => p.parent_id === null && p.kind !== "home" && p.id !== draft.value?.id));
const hasChildren = (id: number | null) => !!id && (list.value?.items ?? []).some((p) => p.parent_id === id);
const current = computed(() => list.value?.items.find((p) => p.id === draft.value?.id) ?? null);

const load = () =>
  run(async () => {
    const [pages, moved] = await Promise.all([api.get<PageList>("/homepage/pages"), api.get<{ items: Redirect[] }>("/homepage/redirects")]);
    list.value = pages;
    redirects.value = moved.items;
  });
const has = (kind: string) => (list.value?.items ?? []).some((p) => p.kind === kind);

function edit(p: Page | null, preset: Partial<Draft> = {}): void {
  draft.value = p
    ? {
        id: p.id, updated_at: p.updated_at, kind: p.kind, slug: p.slug, department_id: p.department_id, group_id: p.group_id, parent_id: p.parent_id, title: p.title,
        summary: p.summary, body: p.body, photo_id: p.photo_id, in_menu: p.in_menu, in_footer: p.in_footer, show_blog: p.show_blog, sort: p.sort,
      }
    : { id: null, updated_at: null, kind: "page", slug: "", department_id: null, group_id: null, parent_id: null, title: "", summary: "", body: "", photo_id: null, in_menu: true, in_footer: false, show_blog: false, sort: 0, ...preset };
}

const save = (publish = false) =>
  run(async () => {
    const d = draft.value;
    if (!d) return;
    const body: Record<string, unknown> = { ...d, slug: d.slug || null };
    if (d.id === null) {
      delete body.id;
      delete body.updated_at;
      if (d.group_id !== null && d.parent_id === null) delete body.parent_id; // below its department's page
    } else delete body.kind;
    const saved = await api.post<Page>("/homepage/pages", body);
    if (publish) await setStatus("page", saved, "published");
    await load();
    edit(list.value?.items.find((p) => p.id === saved.id) ?? null);
  });

const unpublish = (p: Page) =>
  run(async () => {
    await setStatus("page", p, "draft");
    await load();
    edit(list.value?.items.find((x) => x.id === p.id) ?? null);
  });
const dropRedirect = (r: Redirect) =>
  run(async () => {
    await api.del(`/homepage/redirects/${r.id}`);
    await load();
  });
const remove = (p: Page) =>
  run(async () => {
    await api.del(`/homepage/pages/${p.id}`);
    draft.value = null;
    await load();
  });

const move = (p: Page, by: number) =>
  run(async () => {
    const siblings = (list.value?.items ?? []).filter((x) => x.parent_id === p.parent_id && x.kind !== "home");
    const i = siblings.findIndex((x) => x.id === p.id);
    const j = i + by;
    if (j < 0 || j >= siblings.length) return;
    const ids = siblings.map((x) => x.id);
    [ids[i], ids[j]] = [ids[j] as number, ids[i] as number];
    await api.post("/homepage/pages/order", { ids });
    await load();
  });

onMounted(load);
</script>

<template>
  <ErrorNote :error="error" />
  <div v-if="list" class="stack">
    <section class="card stack">
      <div class="head">
        <h2>{{ t("homepage.tabs.pages") }}</h2>
        <button type="button" class="primary" @click="edit(null)">{{ t("homepage.pages.new") }}</button>
        <button v-if="!has('home')" type="button" @click="edit(null, { kind: 'home', title: t('homepage.pages.welcome') })">{{ t("homepage.pages.newHome") }}</button>
        <button v-if="!has('calendar')" type="button" @click="edit(null, { kind: 'calendar', title: t('site.calendar') })">{{ t("homepage.pages.newCalendar") }}</button>
        <button v-if="!has('blog')" type="button" @click="edit(null, { kind: 'blog', title: t('site.blog') })">{{ t("homepage.pages.newBlog") }}</button>
      </div>
      <p class="muted">{{ t("homepage.pages.intro") }}</p>
      <ul class="tree">
        <li v-for="p in list.items" :key="p.id" :class="{ sub: p.parent_id !== null, chosen: draft?.id === p.id }">
          <button type="button" class="link" @click="edit(p)">{{ p.title }}</button>
          <span class="muted small">{{ t(`homepage.pages.kinds.${p.kind}`) }}<template v-if="p.department_name"> · {{ p.department_name }}</template><template v-if="p.show_blog"> · {{ t("homepage.pages.withBlog") }}</template></span>
          <StatusBadge :status="p.status" />
          <span v-if="p.kind !== 'home'" class="order">
            <button type="button" :aria-label="t('homepage.pages.up')" @click="move(p, -1)"><WbIcon name="chevLeft" class="turn" /></button>
            <button type="button" :aria-label="t('homepage.pages.down')" @click="move(p, 1)"><WbIcon name="chevRight" class="turn" /></button>
          </span>
        </li>
      </ul>
      <p v-if="list.departments_without_page.length" class="suggest">
        {{ t("homepage.pages.departmentsWithout") }}
        <button v-for="d in list.departments_without_page" :key="d.id" type="button" @click="edit(null, { kind: 'department', department_id: d.id, title: d.name, show_blog: true })">+ {{ d.name }}</button>
      </p>
      <p v-if="list.groups_without_page.length" class="suggest">
        {{ t("homepage.pages.groupsWithout") }}
        <button v-for="g in list.groups_without_page" :key="g.id" type="button" @click="edit(null, { group_id: g.id, title: g.name, show_blog: true })">+ {{ g.name }}</button>
      </p>
    </section>

    <form v-if="draft" v-reveal="draft.id ?? 'new'" class="card stack" @submit.prevent="save()">
      <h2>{{ draft.id ? draft.title : t("homepage.pages.new") }}</h2>
      <div class="fields">
        <label class="field"><span>{{ t("homepage.pages.title") }}</span><input v-model="draft.title" required maxlength="200" /></label>
        <label v-if="draft.kind !== 'home'" class="field"><span>{{ t("homepage.pages.slug") }}</span><input v-model="draft.slug" pattern="[a-z0-9]+(-[a-z0-9]+)*" maxlength="80" :placeholder="t('homepage.pages.slugHint')" /></label>
        <label v-if="draft.kind !== 'home'" class="field">
          <span>{{ t("homepage.pages.parent") }}</span>
          <select v-model="draft.parent_id" :disabled="hasChildren(draft.id)">
            <option :value="null">{{ t("homepage.pages.topLevel") }}</option>
            <option v-for="p in tops" :key="p.id" :value="p.id">{{ p.title }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>{{ t("homepage.pages.summary") }}</span><input v-model="draft.summary" maxlength="400" :placeholder="t('homepage.pages.summaryHint')" /></label>
      <MarkdownEditor v-model="draft.body" :label="t('homepage.pages.body')" :preview="adminEditing.preview" :photo-src="adminEditing.photoSrc" :rows="14" />
      <PhotoChooser v-model="draft.photo_id" :label="t('homepage.pages.photo')" />
      <div class="checks">
        <label class="check"><input v-model="draft.show_blog" type="checkbox" /> {{ t("homepage.pages.showBlog") }}</label>
        <label v-if="draft.kind !== 'home'" class="check"><input v-model="draft.in_menu" type="checkbox" /> {{ t("homepage.pages.inMenu") }}</label>
        <label v-if="draft.kind !== 'home'" class="check"><input v-model="draft.in_footer" type="checkbox" /> {{ t("homepage.pages.inFooter") }}</label>
      </div>
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button v-if="current?.status !== 'published'" type="button" :disabled="busy" @click="save(true)">{{ t("homepage.saveAndPublish") }}</button>
        <button v-else type="button" @click="unpublish(current)">{{ t("homepage.unpublish") }}</button>
        <a v-if="current?.status === 'published'" class="button" :href="href(current.path)" target="_blank" rel="noopener">{{ t("homepage.view") }}</a>
        <button type="button" @click="draft = null">{{ t("common.close") }}</button>
        <span v-if="current" class="spacer" />
        <DeleteButton :key="current.id" v-if="current" :label="t('common.delete')" :question="t('homepage.pages.confirmDelete', [current.title])" :busy="busy" @confirm="remove(current)" />
      </div>
      <template v-if="current">
        <p class="muted small">{{ t("homepage.pages.address") }}: <code>{{ href(current.path) }}</code> · {{ t("homepage.pages.slugMove") }}</p>
        <CopyLink :link="`${publicBase()}/p/${current.code}`" :intro="t('homepage.shortLink')" />
      </template>
    </form>

    <section v-if="redirects.length" class="card stack">
      <h2>{{ t("homepage.pages.redirects") }}</h2>
      <p class="muted">{{ t("homepage.pages.redirectsIntro") }}</p>
      <ul class="tree">
        <li v-for="r in redirects" :key="r.id">
          <code>/{{ r.path }}</code> → <code v-if="r.to !== null">/{{ r.to }}</code><span v-else class="muted">{{ t("homepage.pages.leadsNowhere") }}</span>
          <span class="grow" />
          <DeleteButton :label="t('common.delete')" :question="t('homepage.pages.confirmDropRedirect', [r.path])" :busy="busy" @confirm="dropRedirect(r)" />
        </li>
      </ul>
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
.tree {
  list-style: none;
  margin: 0;
  padding: 0;
}
.tree li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.tree li.sub {
  padding-left: 24px;
}
.tree li.chosen {
  background: var(--accent-soft);
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  font-weight: 500;
  white-space: normal;
  text-align: left;
}
.small {
  font-size: 0.8rem;
  flex: 1;
}
@media (max-width: 719px) {
  .tree .small {
    flex-basis: 100%;
    order: 3;
  }
}
.tree li:last-child {
  border-bottom: 0;
}
.order {
  display: inline-flex;
  gap: 4px;
  margin-left: auto;
}
.order button {
  min-height: 32px;
  padding: 0 8px;
}
@media (pointer: coarse) {
  .order button {
    min-height: 40px;
    padding: 0 12px;
  }
}
.suggest {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  font-size: 0.9rem;
}
.suggest button {
  min-height: 30px;
  white-space: normal;
  overflow-wrap: anywhere;
}
.grow {
  flex: 1;
}
code {
  overflow-wrap: anywhere;
}
.checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}
</style>
