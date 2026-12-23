<script setup lang="ts">
// The way back from one entry to its list: always above the entry's title, on a line of its own. With `to` it is a
// link, otherwise a button that tells its parent.
import type { RouteLocationRaw } from "vue-router";

import WbIcon from "./WbIcon.vue";

defineProps<{ to?: RouteLocationRaw }>();
defineEmits<{ back: [] }>();
</script>

<template>
  <nav class="back">
    <RouterLink v-if="to" :to="to"><WbIcon name="chevLeft" /><slot /></RouterLink>
    <button v-else type="button" class="link" @click="$emit('back')"><WbIcon name="chevLeft" /><slot /></button>
  </nav>
</template>

<style scoped>
.back {
  margin-bottom: 8px;
}
:is(a, button) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  text-decoration: none;
}
:is(a, button):hover {
  text-decoration: underline;
}
@media (pointer: coarse) {
  :is(a, button) {
    min-height: 40px;
  }
}
</style>
