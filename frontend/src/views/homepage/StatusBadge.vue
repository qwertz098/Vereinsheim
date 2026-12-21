<script setup lang="ts">
import { useI18n } from "vue-i18n";

import type { Status } from "../../site/types";

defineProps<{ status: Status }>();
const { t } = useI18n();
</script>

<template>
  <span class="status" :class="status">{{ t(`homepage.status.${status}`) }}</span>
</template>

<style scoped>
.status {
  display: inline-block;
  font-size: 0.75rem;
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid var(--line);
  white-space: nowrap;
}
.status.published {
  color: var(--ok);
  border-color: currentColor;
}
.status.review {
  color: var(--warn);
  border-color: currentColor;
}
</style>
