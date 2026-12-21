<script setup lang="ts">
// Asks in the page (no browser dialog) before a step that cannot be taken back: the question, the step's button, cancel.
import { useI18n } from "vue-i18n";

defineProps<{ text: string; yes: string; busy?: boolean; danger?: boolean }>();
const emit = defineEmits<{ yes: []; no: [] }>();
const { t } = useI18n();
</script>

<template>
  <div class="note warn stack" role="alert">
    <span class="text">{{ text }}</span>
    <div class="actions">
      <button type="button" :class="danger ? 'danger' : 'primary'" :disabled="busy" @click="emit('yes')">{{ yes }}</button>
      <button type="button" @click="emit('no')">{{ t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.text {
  overflow-wrap: anywhere;
}
</style>
