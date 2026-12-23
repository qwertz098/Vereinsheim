<script setup lang="ts">
// Asks in the page (no browser dialog) before a step that is confirmed or cannot be taken back: the question, more
// about it in the slot (a tick box, a hint), the step's button and cancel. The question takes the focus (so it is read
// out and Enter does not answer it), Escape cancels, and the focus goes back to the button that asked.
import { onBeforeUnmount, onMounted, onUnmounted, ref } from "vue";
import { useI18n } from "vue-i18n";

defineProps<{ text: string; yes: string; no?: string; busy?: boolean; danger?: boolean }>();
const emit = defineEmits<{ yes: []; no: [] }>();
const { t } = useI18n();
const box = ref<HTMLElement | null>(null);
const opener = document.activeElement;
let back: (() => Element | null | undefined) | null = null;

onMounted(() => box.value?.focus());
onBeforeUnmount(() => {
  const el = box.value;
  // only when the focus is here or lost: a click elsewhere keeps it there
  if (!el || !(el.contains(document.activeElement) || document.activeElement === document.body)) return;
  const [before, parent] = [el.previousElementSibling, el.parentElement];
  // the button that asked still stands somewhere, or it takes the box's place again (DeleteButton)
  back = () => (opener !== document.body && opener?.isConnected ? opener : before ? before.nextElementSibling : parent?.firstElementChild);
});
onUnmounted(() => {
  const spot = back?.();
  const button = spot?.matches("button, a[href]") ? spot : spot?.querySelector("button");
  if (button instanceof HTMLElement) button.focus();
});
</script>

<template>
  <div ref="box" class="note stack confirm-box" role="alertdialog" tabindex="-1" :aria-label="text" @keydown.esc.stop.prevent="emit('no')">
    <span class="text">{{ text }}</span>
    <slot />
    <div class="actions confirm-actions">
      <button type="button" :class="danger ? 'danger' : 'primary'" :disabled="busy" @click="emit('yes')">{{ yes }}</button>
      <button type="button" @click="emit('no')">{{ no ?? t("common.cancel") }}</button>
    </div>
  </div>
</template>

<style scoped>
.confirm-box {
  flex: 1 1 100%;
  order: 99; /* below all buttons of the row, not between them */
  min-width: min(260px, 100%);
  /* like .note.warn, whose name some pages colour; readable on every page's own colours */
  background: color-mix(in srgb, var(--warn) 12%, var(--panel));
  color: var(--fg);
  text-align: left;
  white-space: normal;
}
.text {
  overflow-wrap: anywhere;
}
</style>

<style>
/* in a row of buttons the question gets a line of its own */
:has(> .confirm-box) {
  flex-wrap: wrap;
}
/* in a narrow last column the question makes itself room */
td:has(.confirm-box) {
  min-width: 260px;
}
</style>
