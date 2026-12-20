<script setup lang="ts">
// The small "with Vereinsheim" line at the foot of administration and public pages; it stays when a club relabels.
import { useI18n } from "vue-i18n";

const { t } = useI18n();
</script>

<template>
  <footer class="made-with muted">{{ t("brand.madeWith") }}</footer>
</template>

<style scoped>
.made-with {
  text-align: center;
  font-size: 0.8rem;
  padding: 24px 16px 16px;
}
</style>
