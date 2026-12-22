<script setup lang="ts">
// A delete button that asks first (ConfirmBox takes its place), with what goes along.
import { ref } from "vue";

import ConfirmBox from "./ConfirmBox.vue";

defineProps<{ label: string; question: string; busy?: boolean }>();
const emit = defineEmits<{ confirm: [] }>();
const asking = ref(false);
function sure(): void {
  asking.value = false;
  emit("confirm");
}
</script>

<template>
  <button v-if="!asking" type="button" class="danger" :disabled="busy" @click="asking = true">{{ label }}</button>
  <ConfirmBox v-else :text="question" :yes="label" danger :busy="busy" @yes="sure" @no="asking = false" />
</template>
