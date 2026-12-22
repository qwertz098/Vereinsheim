<script setup lang="ts">
// Choose one of many options by typing part of its name (search as you type), with the keyboard or a tap.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

export interface Choice {
  id: number;
  label: string;
}

const props = defineProps<{ options: Choice[]; modelValue: number | null; placeholder?: string; label?: string; clearText?: string }>();
const emit = defineEmits<{ "update:modelValue": [value: number | null] }>();
const { t } = useI18n();
const text = ref("");
const open = ref(false);
const active = ref(0);
const fold = (s: string) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const current = computed(() => props.options.find((o) => o.id === props.modelValue)?.label ?? "");
const hits = computed(() => {
  const words = fold(text.value).split(/\s+/).filter(Boolean);
  return props.options.filter((o) => words.every((w) => fold(o.label).includes(w))).slice(0, 50);
});

function choose(o: Choice | null): void {
  emit("update:modelValue", o ? o.id : null);
  text.value = "";
  open.value = false;
}

function key(event: KeyboardEvent): void {
  if (event.key === "ArrowDown") {
    open.value = true;
    active.value = Math.min(active.value + 1, hits.value.length - 1);
  } else if (event.key === "ArrowUp") active.value = Math.max(active.value - 1, 0);
  else if (event.key === "Enter" && open.value) {
    const hit = hits.value[active.value];
    if (hit) choose(hit);
  } else if (event.key === "Escape") open.value = false;
  else return;
  event.preventDefault();
}
</script>

<template>
  <div class="search-select">
    <input
      v-model="text"
      type="search"
      autocomplete="off"
      role="combobox"
      :aria-label="label"
      :aria-expanded="open"
      :placeholder="current || placeholder || t('common.search')"
      :class="{ chosen: !!current }"
      @focus="open = true; active = 0"
      @click="open = true"
      @input="open = true; active = 0"
      @keydown="key"
      @blur="open = false"
    />
    <ul v-if="open" class="hits" role="listbox">
      <li v-if="clearText" role="option" :aria-selected="false" class="muted" @mousedown.prevent="choose(null)">{{ clearText }}</li>
      <li v-if="!hits.length" class="muted">{{ t("common.noHits") }}</li>
      <li
        v-for="(o, i) in hits"
        :key="o.id"
        role="option"
        :aria-selected="o.id === modelValue"
        :class="{ active: i === active }"
        @mousedown.prevent="choose(o)"
      >
        {{ o.label }}
      </li>
    </ul>
  </div>
</template>

<style scoped>
.search-select {
  position: relative;
}
input.chosen::placeholder {
  color: var(--fg);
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
