<script setup lang="ts">
// A traffic light with its text: green valid, amber due, red expired or missing, grey otherwise.
import { computed } from "vue";

import { light } from "./types";

const props = defineProps<{ state: string; label: string }>();
const colour = computed(() => light(props.state));
</script>

<template>
  <span class="chip" :class="colour"><span class="dot" aria-hidden="true" />{{ label }}</span>
</template>

<style scoped>
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 2px 10px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--panel2);
  font-size: 0.85rem;
  overflow-wrap: anywhere;
}
.dot {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--muted);
}
.green .dot {
  background: var(--ok);
}
.amber .dot {
  background: var(--warn);
}
.red .dot {
  background: var(--danger);
}
.red {
  border-color: var(--danger);
}
.amber {
  border-color: var(--warn);
}
</style>
