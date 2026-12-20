<script setup lang="ts">
import { useI18n } from "vue-i18n";

import PublicFrame from "../components/PublicFrame.vue";
import { look } from "../theme";

const { t } = useI18n();
</script>

<template>
  <PublicFrame heading>
    <p class="muted">{{ t("home.soon") }}</p>
    <a :href="look.admin_url || '/admin'" class="admin-link">{{ t("home.admin") }}</a>
  </PublicFrame>
</template>

<style scoped>
.admin-link {
  font-size: 0.9rem;
}
</style>
