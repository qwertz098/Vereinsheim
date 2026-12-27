<script setup lang="ts">
// A text of the minutes that is not changed any more, as it looks; nothing where nothing was written.
defineProps<{ label: string; html: string }>();
</script>

<template>
  <div v-if="html" class="field">
    <span>{{ label }}</span>
    <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/richtext.py) -->
    <div class="prose" v-html="html" />
  </div>
</template>
