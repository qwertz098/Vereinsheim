<script setup lang="ts">
import { useI18n } from "vue-i18n";

import { type Locale, LOCALES } from "../i18n";
import { chooseLanguage } from "../session";

const { t, locale } = useI18n();

async function choose(event: Event): Promise<void> {
  const select = event.target as HTMLSelectElement;
  await chooseLanguage(select.value as Locale);
  select.value = locale.value; // the language did not change when its texts could not be loaded
}
</script>

<template>
  <label class="lang">
    <span class="sr-only">{{ t("common.language") }}</span>
    <select :value="locale" @change="choose">
      <option v-for="(label, code) in LOCALES" :key="code" :value="code">{{ label }}</option>
    </select>
  </label>
</template>

<style scoped>
.lang {
  flex: none;
}
</style>
