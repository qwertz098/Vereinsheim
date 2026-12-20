<script setup lang="ts">
import { computed } from "vue";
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
</script>

<template>
  <p v-if="text" class="note error" role="alert">{{ text }}</p>
</template>
