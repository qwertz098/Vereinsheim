<script setup lang="ts">
// A signature drawn with finger, pen or mouse. It is kept as strokes of points (0..1 of the pad's width and height),
// which the server draws into the PDF as lines: sharp at any size, no image. v-model holds null until something is
// drawn.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

export interface Signature {
  strokes: [number, number][][];
  ratio: number;
}

const model = defineModel<Signature | null>({ required: true });
defineProps<{ label: string }>();
const { t } = useI18n();
const canvas = ref<HTMLCanvasElement | null>(null);
const RATIO = 3;
let strokes: [number, number][][] = [];
let drawing = false;

function context(): CanvasRenderingContext2D | null {
  const c = canvas.value;
  if (!c) return null;
  const scale = window.devicePixelRatio || 1;
  const width = c.clientWidth;
  if (c.width !== Math.round(width * scale)) {
    c.width = Math.round(width * scale);
    c.height = Math.round((width / RATIO) * scale);
  }
  const ctx = c.getContext("2d");
  if (!ctx) return null;
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.lineWidth = 2.2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = getComputedStyle(c).color;
  return ctx;
}

function redraw(): void {
  const c = canvas.value;
  const ctx = context();
  if (!c || !ctx) return;
  const w = c.clientWidth;
  const h = w / RATIO;
  ctx.clearRect(0, 0, w, h);
  for (const s of strokes) {
    ctx.beginPath();
    s.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
    if (s.length === 1) ctx.lineTo(s[0]![0] * w + 0.5, s[0]![1] * h);
    ctx.stroke();
  }
}

function point(e: PointerEvent): [number, number] {
  const rect = canvas.value!.getBoundingClientRect();
  const clamp = (v: number) => Math.min(1, Math.max(0, Math.round(v * 1000) / 1000));
  return [clamp((e.clientX - rect.left) / rect.width), clamp((e.clientY - rect.top) / rect.height)];
}

function down(e: PointerEvent): void {
  if (strokes.length >= 300) return;
  drawing = true;
  canvas.value?.setPointerCapture(e.pointerId);
  strokes.push([point(e)]);
  redraw();
}

function move(e: PointerEvent): void {
  if (!drawing) return;
  const s = strokes[strokes.length - 1]!;
  if (s.length < 2000) s.push(point(e));
  redraw();
}

function up(): void {
  if (!drawing) return;
  drawing = false;
  const points = strokes.reduce((n, s) => n + s.length, 0);
  model.value = points >= 5 ? { strokes: strokes.map((s) => [...s]), ratio: RATIO } : null;
}

function clear(): void {
  strokes = [];
  model.value = null;
  redraw();
}

onMounted(() => {
  if (model.value) strokes = model.value.strokes.map((s) => [...s]);
  redraw();
  window.addEventListener("resize", redraw);
});
</script>

<template>
  <div class="pad-wrap">
    <span class="label">{{ label }}</span>
    <canvas
      ref="canvas"
      class="pad"
      role="img"
      :aria-label="model ? t('signature.done') : t('signature.empty')"
      @pointerdown.prevent="down"
      @pointermove.prevent="move"
      @pointerup="up"
      @pointercancel="up"
      @pointerleave="up"
    />
    <div class="actions">
      <span class="muted small">{{ model ? t("signature.done") : t("signature.hint") }}</span>
      <button type="button" :disabled="!model" @click="clear">{{ t("signature.clear") }}</button>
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
  aspect-ratio: 3 / 1;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--text);
  touch-action: none; /* drawing must not scroll the page */
  cursor: crosshair;
}
.actions {
  justify-content: space-between;
  align-items: center;
}
.small {
  font-size: 0.85rem;
}
</style>
