<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { sameName } from "../names";

// Deleting for good: the person types the member's name again (the server checks it the same way).
const props = defineProps<{ name: string; busy?: boolean; warning?: string }>();
const emit = defineEmits<{ confirm: [typed: string]; cancel: [] }>();
const { t } = useI18n();
const typed = ref("");
const matches = computed(() => sameName(typed.value, props.name));
</script>

<template>
  <div class="inline-box typed-confirm">
    <p>{{ t("archive.deleteForGoodHint", [name]) }}</p>
    <p v-if="warning" class="note warn">{{ warning }}</p>
    <label class="field">
      <span>{{ t("archive.typeName") }}</span>
      <input v-model="typed" autocomplete="off" spellcheck="false" :placeholder="name" @keydown.enter.prevent="matches && emit('confirm', typed)" />
    </label>
    <div class="actions">
      <button type="button" class="danger" :disabled="busy || !matches" @click="emit('confirm', typed)">{{ t("archive.deleteForGood") }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.typed-confirm {
  padding: 10px;
  border-radius: var(--radius);
  background: var(--panel2);
  display: grid;
  gap: 8px;
}
.typed-confirm p {
  margin: 0;
}
</style>
