<script setup lang="ts">
// The club's mark: its own logo if it has one, else the Vereinsheim mark (logo F1) in the club's colours.
// Props override the stored look (the preview under Settings › Club look shows unsaved values).
import { computed } from "vue";

import { MARK, markColours } from "../brand";
import { look } from "../theme";

const props = withDefaults(defineProps<{ size?: number; primary?: string; accent?: string; logo?: string | null }>(), {
  size: 32,
  primary: undefined,
  accent: undefined,
  logo: null,
});

const logo = computed(() => (props.logo ?? look.logo_url) || "");
const colours = computed(() => markColours(props.primary ?? look.primary, props.accent ?? look.accent));
</script>

<template>
  <img v-if="logo" :src="logo" alt="" class="mark logo" :style="{ height: `${size}px` }" />
  <svg
    v-else
    class="mark"
    viewBox="0 0 64 64"
    :width="size"
    :height="size"
    aria-hidden="true"
    focusable="false"
  >
    <rect width="64" height="64" rx="14" :fill="colours.background" />
    <path
      :d="MARK.roof"
      fill="none"
      :stroke="colours.fg"
      stroke-width="5.5"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <circle cx="21" cy="37" r="4.3" :fill="colours.fg" />
    <circle cx="43" cy="37" r="4.3" :fill="colours.fg" />
    <path :d="MARK.sides" :fill="colours.fg" />
    <circle cx="32" cy="34.5" r="4.8" :fill="colours.middle" />
    <path :d="MARK.middle" :fill="colours.middle" />
  </svg>
</template>

<style scoped>
.mark {
  flex: none;
  display: block;
}
.logo {
  width: auto;
  max-width: 160px;
  object-fit: contain;
}
</style>
