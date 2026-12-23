<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";

import { ApiError } from "../api";
import { errorText } from "../i18n";

// `labels` names the inputs of a form (path → label as shown): a rejected input is then named in plain words instead
// of the server's technical description (public pages, where people are not used to forms).
const props = defineProps<{ error: unknown; labels?: Record<string, string> }>();
const { t } = useI18n();
const text = computed(() => {
  const err = props.error;
  if (!err) return "";
  if (props.labels && err instanceof ApiError && err.code === "invalid_input" && err.paths.length) {
    const named = err.paths.map((p) => props.labels?.[p]);
    if (named.every(Boolean)) return t("common.checkInputs", [[...new Set(named)].join(", ")]);
  }
  return errorText(err);
});
// the button pressed may be far below (a long form on a phone): an error nobody sees looks like nothing happened
const note = useTemplateRef<HTMLElement>("note");
// the next try stops at a field the browser asks for: the answer to the last one no longer stands
const past = ref(false);
const stop = (e: Event): void => {
  const mine = note.value?.closest("form"); // outside of a form (a list that did not load) it stays
  if (mine && mine === (e.target as HTMLInputElement).form) past.value = true;
};
onMounted(() => document.addEventListener("invalid", stop, true));
onBeforeUnmount(() => document.removeEventListener("invalid", stop, true));
watch(() => props.error, async (error) => {
  past.value = false;
  if (!error) return;
  await nextTick();
  const box = note.value?.getBoundingClientRect();
  if (box && (box.top < 0 || box.bottom > window.innerHeight)) note.value?.scrollIntoView?.({ block: "center" });
});
</script>

<template>
  <p v-if="text && !past" ref="note" class="note error" role="alert">{{ text }}</p>
</template>
