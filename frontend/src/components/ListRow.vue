<script setup lang="ts">
// A line of a list that opens something as a whole: its text in lines below each other, an arrow at the right end.
// With `to` it is a link, otherwise a button. Lines that carry their own buttons are a plain `.row` (styles.css).
import type { RouteLocationRaw } from "vue-router";

import WbIcon from "./WbIcon.vue";

defineProps<{ to?: RouteLocationRaw; disabled?: boolean; active?: boolean }>();
</script>

<template>
  <RouterLink v-if="to" :to="to" class="row open"><span class="row-text"><slot /></span><WbIcon name="chevRight" class="go" /></RouterLink>
  <button v-else type="button" class="row open" :class="{ active }" :disabled="disabled">
    <span class="row-text"><slot /></span><WbIcon v-if="!disabled" name="chevRight" class="go" />
  </button>
</template>
