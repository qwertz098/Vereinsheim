<script setup lang="ts">
// The fields of a blog post, for editors and coaches alike; photos come below once the post is saved.
import { useI18n } from "vue-i18n";

import type { PostDraft } from "../../site/drafts";
import type { Editing } from "../../site/editing";
import SearchSelect, { type Choice } from "../SearchSelect.vue";
import MarkdownEditor from "./MarkdownEditor.vue";

const draft = defineModel<PostDraft>({ required: true });
defineProps<{ editing: Editing; departments: Choice[]; pages: Choice[]; events: Choice[]; noDepartment?: boolean }>();
const { t } = useI18n();

function togglePage(id: number, on: boolean): void {
  draft.value.page_ids = on ? [...new Set([...draft.value.page_ids, id])] : draft.value.page_ids.filter((x) => x !== id);
}
</script>

<template>
  <div class="stack">
    <label class="field"><span>{{ t("homepage.posts.title") }}</span><input v-model="draft.title" required maxlength="200" /></label>
    <label class="field"><span>{{ t("homepage.posts.summary") }}</span><input v-model="draft.summary" maxlength="400" :placeholder="t('homepage.posts.summaryHint')" /></label>
    <div class="fields">
      <label class="field"><span>{{ t("homepage.posts.date") }}</span><input v-model="draft.post_date" type="date" required /></label>
      <div class="field">
        <span class="label">{{ t("homepage.department") }}</span>
        <SearchSelect v-model="draft.department_id" :options="departments" :label="t('homepage.department')" :clear-text="noDepartment ? t('homepage.noDepartment') : undefined" />
      </div>
      <div v-if="events.length" class="field">
        <span class="label">{{ t("homepage.posts.event") }}</span>
        <SearchSelect v-model="draft.event_id" :options="events" :label="t('homepage.posts.event')" :clear-text="t('homepage.posts.noEvent')" />
      </div>
    </div>
    <label v-if="pages.length" class="field">
      <span>{{ t("homepage.posts.home") }}</span>
      <select v-model="draft.page_id">
        <option :value="null">{{ t("homepage.posts.homeAuto") }}</option>
        <option v-for="p in pages" :key="p.id" :value="p.id">{{ p.label }}</option>
      </select>
    </label>
    <fieldset v-if="pages.length" class="pages">
      <legend>{{ t("homepage.posts.pages") }}</legend>
      <label v-for="p in pages" :key="p.id" class="check">
        <input type="checkbox" :checked="draft.page_ids.includes(p.id)" @change="togglePage(p.id, ($event.target as HTMLInputElement).checked)" />
        {{ p.label }}
      </label>
      <p class="muted hint">{{ t("homepage.posts.pagesHint") }}</p>
    </fieldset>
    <MarkdownEditor v-model="draft.body" :label="t('homepage.posts.body')" :preview="editing.preview" :photo-src="editing.photoSrc" :rows="12" />
  </div>
</template>

<style scoped>
.label {
  font-size: 0.85rem;
  color: var(--muted);
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.pages {
  min-width: 0; /* a fieldset is as wide as its content otherwise (phones) */
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px;
}
legend {
  font-size: 0.85rem;
  color: var(--muted);
}
.hint {
  flex-basis: 100%;
  font-size: 0.8rem;
  margin: 0;
}
</style>
