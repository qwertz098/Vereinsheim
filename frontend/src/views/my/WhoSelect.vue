<script setup lang="ts">
// Which of the people a page shows (nothing to choose with one alone: then only their name, where it is a child's).
import { useI18n } from "vue-i18n";

import type { PersonRef } from "./types";

defineProps<{ people: PersonRef[] }>();
const who = defineModel<number>({ required: true });
const { t } = useI18n();
</script>

<template>
  <label v-if="people.length > 1" class="field">
    <span>{{ t("my.who") }}</span>
    <select v-model.number="who">
      <option v-for="p in people" :key="p.id" :value="p.id">{{ p.first_name }} {{ p.last_name }}</option>
    </select>
  </label>
  <p v-else-if="people[0] && !people[0].me" class="muted name">{{ people[0].first_name }} {{ people[0].last_name }}</p>
</template>

<style scoped>
.name {
  overflow-wrap: anywhere;
}
</style>
