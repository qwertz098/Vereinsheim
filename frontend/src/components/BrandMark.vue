<script setup lang="ts">
// The club's mark: its own logo if it has one, else the Vereinsheim mark (logo F1) in the club's colours.
// Props override the stored look (the preview under Settings › Club look shows unsaved values). A logo that does
// not load falls back to the mark. `wide` tells the header that the logo is a broad strip (it may then hide the name
// on a phone).
import { computed, ref, watch } from "vue";

import { markDataUrl } from "../brand";
import { look } from "../theme";

const props = withDefaults(defineProps<{ size?: number; primary?: string; accent?: string; logo?: string | null }>(), {
  size: 32,
  primary: undefined,
  accent: undefined,
  logo: null,
});
const emit = defineEmits<{ wide: [value: boolean] }>();

const failed = ref("");
const logo = computed(() => {
  const src = (props.logo ?? look.logo_url) || "";
  return src && src !== failed.value ? src : "";
});
const mark = computed(() => markDataUrl(props.primary ?? look.primary, props.accent ?? look.accent));

watch(logo, (src) => {
  if (!src) emit("wide", false);
});

function loaded(event: Event): void {
  const image = event.target as HTMLImageElement;
  emit("wide", image.naturalWidth > image.naturalHeight * 2.5);
}

function broken(): void {
  failed.value = logo.value;
  emit("wide", false);
}
</script>

<template>
  <img
    v-if="logo"
    :src="logo"
    alt=""
    class="mark logo"
    :style="{ height: `${size}px`, minWidth: `${size}px` }"
    @load="loaded"
    @error="broken"
  />
  <img v-else :src="mark" alt="" class="mark" :width="size" :height="size" />
</template>

<style scoped>
.mark {
  flex: none;
  display: block;
}
.logo {
  box-sizing: content-box;
  width: auto;
  max-width: min(160px, 40vw);
  object-fit: contain;
  /* a white chip: a dark logo stays visible in dark mode */
  background: #fff;
  border-radius: 4px;
  padding: 2px;
}
</style>
