<script setup lang="ts">
// A QR code drawn in the page (uqr, MIT): no service outside sees the address.
import { computed } from "vue";
import { encode } from "uqr";

const props = defineProps<{ text: string; size?: number; label: string }>();
const code = computed(() => encode(props.text, { ecc: "M", border: 2 }));
const path = computed(() =>
  code.value.data
    .flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : "")))
    .join(""),
);
</script>

<template>
  <svg
    class="qr"
    role="img"
    :aria-label="label"
    :width="size ?? 180"
    :height="size ?? 180"
    :viewBox="`0 0 ${code.size} ${code.size}`"
    shape-rendering="crispEdges"
  >
    <rect :width="code.size" :height="code.size" fill="#fff" />
    <path :d="path" fill="#000" />
  </svg>
</template>

<style scoped>
.qr {
  display: block;
  max-width: 100%;
  height: auto;
}
</style>
