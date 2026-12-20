<script setup lang="ts">
// A signature drawn with finger, pen or mouse. It is kept as strokes of points (0..1 of the pad's width and height),
// which the server draws into the PDF as lines: sharp at any size, no image. v-model holds null until the drawing is
// accepted (signature.ts, the same rule as the server). Who cannot draw types their name instead and confirms it; the
// PDF says so.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { coord, MAX_POINTS, MAX_POINTS_PER_STROKE, MAX_STROKES, signatureProblem, type Point, type Signature } from "../signature";

export type { Signature } from "../signature";

const model = defineModel<Signature | null>({ required: true });
const props = defineProps<{ label: string; name?: string }>();
const { t } = useI18n();
const canvas = ref<HTMLCanvasElement | null>(null);
// 3:1 on wide screens, 2:1 on phones (a 3:1 field is too flat to sign on a narrow screen)
const narrow = () => window.innerWidth < 560;
const ratio = ref(narrow() ? 2 : 3);
const problem = ref<"empty" | "small" | null>(null);
const full = ref(false);
const typing = ref(!!model.value && "typed" in model.value);
const typed = ref(model.value && "typed" in model.value ? model.value.typed : "");
const typedConfirmed = ref(typing.value);
let strokes: Point[][] = model.value && "strokes" in model.value ? model.value.strokes.map((s) => [...s]) : [];
let active: number | null = null; // the pointer that draws; others (a palm, a second finger) are ignored
const hasStrokes = ref(strokes.length > 0);
if (model.value && "ratio" in model.value) ratio.value = model.value.ratio;

function context(): CanvasRenderingContext2D | null {
  const c = canvas.value;
  if (!c) return null;
  const ctx = c.getContext("2d");
  if (!ctx) return null;
  const scale = window.devicePixelRatio || 1;
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.lineWidth = 2.2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = getComputedStyle(c).color;
  return ctx;
}

function size(): { w: number; h: number } {
  const w = canvas.value?.clientWidth ?? 0;
  return { w, h: w / ratio.value };
}

function redraw(): void {
  const c = canvas.value;
  if (!c) return;
  if (!strokes.length && ratio.value !== (narrow() ? 2 : 3)) ratio.value = narrow() ? 2 : 3; // empty: follow the screen
  const scale = window.devicePixelRatio || 1;
  const { w, h } = size();
  c.width = Math.floor(w * scale);
  c.height = Math.floor(h * scale);
  const ctx = context();
  if (!ctx) return;
  ctx.clearRect(0, 0, w, h);
  for (const s of strokes) {
    ctx.beginPath();
    s.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
    if (s.length === 1) ctx.lineTo(s[0]![0] * w + 0.5, s[0]![1] * h);
    ctx.stroke();
  }
}

function segment(a: Point, b: Point): void {
  const ctx = context();
  if (!ctx) return;
  const { w, h } = size();
  ctx.beginPath();
  ctx.moveTo(a[0] * w, a[1] * h);
  ctx.lineTo(b[0] * w + (a[0] === b[0] && a[1] === b[1] ? 0.5 : 0), b[1] * h);
  ctx.stroke();
}

function point(e: PointerEvent): Point {
  const rect = canvas.value!.getBoundingClientRect();
  return [coord((e.clientX - rect.left) / rect.width), coord((e.clientY - rect.top) / rect.height)];
}

const total = () => strokes.reduce((n, s) => n + s.length, 0);

function down(e: PointerEvent): void {
  if (active !== null || !e.isPrimary || e.button !== 0) return;
  if (strokes.length >= MAX_STROKES || total() >= MAX_POINTS) {
    full.value = true;
    return;
  }
  active = e.pointerId;
  canvas.value?.setPointerCapture(e.pointerId);
  const p = point(e);
  strokes.push([p]);
  hasStrokes.value = true;
  segment(p, p);
}

function move(e: PointerEvent): void {
  if (e.pointerId !== active) return;
  const s = strokes[strokes.length - 1]!;
  if (s.length >= MAX_POINTS_PER_STROKE || total() >= MAX_POINTS) {
    full.value = true;
    return;
  }
  const p = point(e);
  const last = s[s.length - 1]!;
  if (p[0] === last[0] && p[1] === last[1]) return;
  s.push(p);
  segment(last, p);
}

function up(e: PointerEvent): void {
  if (e.pointerId !== active) return;
  active = null;
  problem.value = signatureProblem(strokes, ratio.value);
  model.value = problem.value ? null : { strokes: strokes.map((s) => [...s]), ratio: ratio.value };
}

function clear(): void {
  strokes = [];
  hasStrokes.value = false;
  problem.value = null;
  full.value = false;
  model.value = null;
  redraw();
}

function setTyping(on: boolean): void {
  typing.value = on;
  clear();
  typed.value = on ? (typed.value || props.name || "") : "";
  typedConfirmed.value = false;
}

watch([typed, typedConfirmed], () => {
  if (!typing.value) return;
  const name = typed.value.trim();
  model.value = name && typedConfirmed.value ? { typed: name, typed_confirmed: true } : null;
});

const hint = computed(() => {
  if (full.value) return t("signature.full");
  if (problem.value === "small") return t("signature.small");
  if (model.value) return t("signature.done");
  return t("signature.hint");
});

watch(canvas, (c) => c && redraw()); // drawn again after switching back from typing

const scheme = window.matchMedia?.("(prefers-color-scheme: dark)");
onMounted(() => {
  redraw();
  window.addEventListener("resize", redraw);
  scheme?.addEventListener("change", redraw);
});
onBeforeUnmount(() => {
  window.removeEventListener("resize", redraw);
  scheme?.removeEventListener("change", redraw);
});
</script>

<template>
  <div class="pad-wrap">
    <span class="label">{{ label }}</span>
    <template v-if="!typing">
      <canvas
        ref="canvas"
        class="pad"
        :style="{ aspectRatio: `${ratio} / 1` }"
        role="img"
        :aria-label="model ? t('signature.done') : t('signature.empty')"
        @pointerdown.prevent="down"
        @pointermove.prevent="move"
        @pointerup="up"
        @pointercancel="up"
      />
      <div class="actions">
        <span class="muted small" :class="{ warn: full || problem === 'small' }" aria-live="polite">{{ hint }}</span>
        <button type="button" :disabled="!hasStrokes" @click="clear">{{ t("signature.clear") }}</button>
      </div>
      <button type="button" class="link" @click="setTyping(true)">{{ t("signature.typeInstead") }}</button>
    </template>
    <div v-else class="stack">
      <label class="field"><span>{{ t("signature.typedName") }}</span><input v-model="typed" maxlength="200" autocomplete="name" /></label>
      <label class="check"><input v-model="typedConfirmed" type="checkbox" /> {{ t("signature.typedConfirm") }}</label>
      <p class="muted small">{{ t("signature.typedNote") }}</p>
      <button type="button" class="link" @click="setTyping(false)">{{ t("signature.drawInstead") }}</button>
    </div>
  </div>
</template>

<style scoped>
.pad-wrap {
  display: grid;
  gap: 6px;
}
.label {
  font-weight: 500;
}
.pad {
  width: 100%;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--fg);
  touch-action: none; /* drawing must not scroll the page */
  cursor: crosshair;
}
.actions {
  justify-content: space-between;
  align-items: center;
  margin-top: 0;
}
.small {
  font-size: 0.85rem;
}
.warn {
  color: var(--warn);
}
button.link {
  justify-self: start;
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
}
</style>
