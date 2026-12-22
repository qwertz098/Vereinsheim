<script setup lang="ts">
// Asks in the page (no browser dialog) before a step that is confirmed or cannot be taken back: the question, more
// about it in the slot (a tick box, a hint), the step's button and cancel.
import { useI18n } from "vue-i18n";

defineProps<{ text: string; yes: string; busy?: boolean; danger?: boolean }>();
const emit = defineEmits<{ yes: []; no: [] }>();
const { t } = useI18n();
</script>

<template>
  <div class="note warn stack confirm" role="alertdialog" :aria-label="text">
    <span class="text">{{ text }}</span>
    <slot />
    <div class="actions wrap">
      <button type="button" :class="danger ? 'danger' : 'primary'" :disabled="busy" @click="emit('yes')">{{ yes }}</button>
      <button type="button" @click="emit('no')">{{ t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.confirm {
  flex: 1 1 100%;
}
.text {
  overflow-wrap: anywhere;
}
</style>
