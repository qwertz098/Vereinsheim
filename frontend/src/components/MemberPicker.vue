<script setup lang="ts">
// Pick a member by typing part of the name, number or place (search as you type, today's members only). `search`
// replaces the member search (the website asks its own: names only, also through a coach's link); `detail` then
// says what is shown beside the name.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../api";
import { useLatest } from "../composables";
import type { MemberHit } from "../types";
import ErrorNote from "./ErrorNote.vue";

const props = defineProps<{
  label: string;
  placeholder?: string;
  exclude?: number[];
  showFamily?: boolean;
  search?: (q: string) => Promise<{ items: MemberHit[] }>;
  detail?: (m: MemberHit) => string;
}>();
const emit = defineEmits<{ pick: [member: MemberHit] }>();
const { t } = useI18n();
const query = ref("");
const hits = ref<MemberHit[]>([]);
const open = ref(false);
const active = ref(0);
const search = useLatest(
  () => (props.search ? props.search(query.value.trim()) : api.get<{ items: MemberHit[] }>("/members/search", { q: query.value.trim(), limit: 8 })),
  (page) => {
    hits.value = page.items.filter((m) => !props.exclude?.includes(m.id));
    active.value = 0;
    open.value = true;
  },
);

watch(query, (text) => {
  if (text.trim()) search.soon();
  else {
    hits.value = [];
    open.value = false;
  }
});

function choose(m: MemberHit): void {
  emit("pick", m);
  query.value = "";
  open.value = false;
}

function key(event: KeyboardEvent): void {
  if (!open.value || !hits.value.length) return;
  if (event.key === "ArrowDown") active.value = (active.value + 1) % hits.value.length;
  else if (event.key === "ArrowUp") active.value = (active.value + hits.value.length - 1) % hits.value.length;
  else if (event.key === "Enter") {
    const hit = hits.value[active.value];
    if (hit) choose(hit);
  } else if (event.key === "Escape") open.value = false;
  else return;
  event.preventDefault();
}
</script>

<template>
  <div class="picker">
    <label class="field">
      <span>{{ label }}</span>
      <input
        v-model="query"
        type="search"
        autocomplete="off"
        role="combobox"
        :aria-expanded="open"
        :placeholder="placeholder || t('members.searchPlaceholder')"
        @keydown="key"
        @blur="open = false"
      />
    </label>
    <ErrorNote :error="search.error.value" />
    <ul v-if="open" class="hits" role="listbox">
      <li v-if="!hits.length" class="muted">{{ t("common.noHits") }}</li>
      <li
        v-for="(m, i) in hits"
        :key="m.id"
        role="option"
        :aria-selected="i === active"
        :class="{ active: i === active }"
        @mousedown.prevent="choose(m)"
      >
        {{ m.last_name }}, {{ m.first_name }}
        <span v-if="detail" class="muted">{{ detail(m) }}</span>
        <span v-else class="muted">
          {{ [m.member_no && `#${m.member_no}`, m.city, showFamily && m.family ? `${t("families.family")}: ${m.family.name}` : ""].filter(Boolean).join(" · ") }}
        </span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.picker {
  position: relative;
}
.hits {
  position: absolute;
  z-index: 10;
  left: 0;
  right: 0;
  margin: 2px 0 0;
  padding: 4px 0;
  list-style: none;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
  max-height: 280px;
  overflow-y: auto;
}
.hits li {
  padding: 8px 12px;
  cursor: pointer;
}
.hits li.active,
.hits li:hover {
  background: var(--accent-soft);
}
</style>
