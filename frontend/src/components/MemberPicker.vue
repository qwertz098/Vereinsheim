<script setup lang="ts">
// Pick a member by typing part of the name, number or place (search as you type).
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../api";
import type { MemberRow } from "../types";

const props = defineProps<{ label: string; current?: string; clearable?: boolean; placeholder?: string; exclude?: number[] }>();
const emit = defineEmits<{ pick: [member: MemberRow]; clear: [] }>();
const { t } = useI18n();
const query = ref("");
const hits = ref<MemberRow[]>([]);
const open = ref(false);
const active = ref(0);
let timer: ReturnType<typeof setTimeout> | undefined;
let asked = 0;

watch(query, (text) => {
  clearTimeout(timer);
  if (!text.trim()) {
    hits.value = [];
    open.value = false;
    return;
  }
  // a short pause, so a fast typist sends one request, not one per letter
  timer = setTimeout(async () => {
    const mine = ++asked;
    const page = await api.get<{ items: MemberRow[] }>("/members", { q: text.trim(), limit: 8, status: "all" });
    if (mine !== asked) return; // an older answer arriving late
    hits.value = page.items.filter((m) => !props.exclude?.includes(m.id));
    active.value = 0;
    open.value = true;
  }, 180);
});

function choose(m: MemberRow): void {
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
      <div class="row">
        <input
          v-model="query"
          type="search"
          autocomplete="off"
          role="combobox"
          :aria-expanded="open"
          :placeholder="current || placeholder || t('members.searchPlaceholder')"
          @keydown="key"
          @blur="open = false"
        />
        <button v-if="clearable ?? !!current" type="button" :title="t('common.remove')" @click="emit('clear')">✕</button>
      </div>
    </label>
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
        <span class="muted">{{ [m.member_no && `#${m.member_no}`, m.city].filter(Boolean).join(" · ") }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.picker {
  position: relative;
}
.row {
  display: flex;
  gap: 6px;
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
