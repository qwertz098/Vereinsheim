<script setup lang="ts">
import { useI18n } from "vue-i18n";

import type { Status } from "../../site/types";

defineProps<{ status: Status }>();
const { t } = useI18n();
</script>

<template>
  <span class="state" :class="status">{{ t(`homepage.status.${status}`) }}</span>
</template>
