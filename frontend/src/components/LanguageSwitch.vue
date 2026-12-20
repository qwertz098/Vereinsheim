<script setup lang="ts">
import { useI18n } from "vue-i18n";

import { type Locale, LOCALES, setLocale } from "../i18n";

const { t, locale } = useI18n();
</script>

<template>
  <label class="lang">
    <span class="sr-only">{{ t("common.language") }}</span>
    <select :value="locale" @change="setLocale(($event.target as HTMLSelectElement).value as Locale)">
      <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
    </select>
  </label>
</template>

<style scoped>
.lang select {
  height: 28px;
  padding: 0 6px;
}
</style>
