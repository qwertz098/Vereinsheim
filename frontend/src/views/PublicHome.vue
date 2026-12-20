<script setup lang="ts">
import { useI18n } from "vue-i18n";

import BrandMark from "../components/BrandMark.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import MadeWith from "../components/MadeWith.vue";
import { look } from "../theme";

const { t } = useI18n();
</script>

<template>
  <main class="public">
    <header>
      <BrandMark :size="48" />
      <h1>{{ look.name || "Vereinsheim" }}</h1>
      <LanguageSwitch />
    </header>
    <p class="muted">{{ t("home.soon") }}</p>
    <a :href="look.admin_url || '/admin'" class="admin-link">{{ t("home.admin") }}</a>
    <MadeWith />
  </main>
</template>

<style scoped>
.public {
  max-width: 720px;
  margin: 0 auto;
  padding: 24px 16px;
}
header {
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 4px solid var(--accent);
  padding-bottom: 12px;
  margin-bottom: 16px;
}
header h1 {
  flex: 1;
  margin: 0;
}
.admin-link {
  font-size: 0.9rem;
}
</style>
