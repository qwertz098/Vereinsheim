<script setup lang="ts">
import { useI18n } from "vue-i18n";

const { t } = useI18n();
</script>

<template>
  <main class="card" style="max-width: 480px; margin: 48px auto">
    <h1>{{ t("notFound.title") }}</h1>
    <RouterLink to="/">{{ t("notFound.home") }}</RouterLink>
  </main>
</template>
