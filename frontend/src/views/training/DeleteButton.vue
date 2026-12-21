<script setup lang="ts">
// A delete button that asks first, in the page (no browser dialog), with what goes along.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

defineProps<{ label: string; question: string; busy?: boolean }>();
const emit = defineEmits<{ confirm: [] }>();
const { t } = useI18n();
const asking = ref(false);
function sure(): void {
  asking.value = false;
  emit("confirm");
}
</script>

<template>
  <button v-if="!asking" type="button" class="danger" :disabled="busy" @click="asking = true">{{ label }}</button>
  <div v-else class="note warn ask">
    <p>{{ question }}</p>
    <div class="actions">
      <button type="button" class="danger" :disabled="busy" @click="sure">{{ label }}</button>
      <button type="button" @click="asking = false">{{ t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.ask {
  flex: 1 1 100%;
}
</style>
