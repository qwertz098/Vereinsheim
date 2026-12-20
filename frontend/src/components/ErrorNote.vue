<script setup lang="ts">
import { computed } from "vue";

import { errorText } from "../i18n";

const props = defineProps<{ error: unknown }>();
const text = computed(() => (props.error ? errorText(props.error) : ""));
</script>

<template>
  <p v-if="text" class="note error" role="alert">{{ text }}</p>
</template>
