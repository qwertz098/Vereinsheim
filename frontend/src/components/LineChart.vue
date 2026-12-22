<script setup lang="ts">
// One line over time in plain SVG (no chart library): 2px, 8px markers, a recessive grid, one y axis that need not
// begin at zero. The nearest point is named while the pointer is over the chart; the same values stand in the list
// beside it (the caller's), which is the way for keyboards and screen readers. The marked point (the best) carries its
// value. One series, so no legend: the caller's heading names it.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

export interface Point { day: string; value: number; text: string; title: string }
const props = defineProps<{ points: Point[]; scale: { bottom: number; top: number; ticks: number[] }; tick: (v: number) => string; day: (iso: string) => string; mark?: number; label: string }>();

const box = ref<HTMLElement | null>(null);
const W = ref(640);
const H = 220;
const TOP = 22;
const BOTTOM = 28;
const left = computed(() => 14 + 7 * Math.max(...props.scale.ticks.map((v) => props.tick(v).length)));
const right = 18;
let observer: ResizeObserver | undefined;
onMounted(() => {
  if (!box.value) return;
  W.value = box.value.clientWidth || 640;
  observer = new ResizeObserver(([entry]) => {
    if (entry) W.value = Math.max(200, Math.round(entry.contentRect.width));
  });
  observer.observe(box.value);
});
onBeforeUnmount(() => observer?.disconnect());

const time = (iso: string) => Date.parse(`${iso}T00:00:00Z`);
const y = (v: number) => TOP + (H - TOP - BOTTOM) * (1 - (v - props.scale.bottom) / (props.scale.top - props.scale.bottom));
const spots = computed(() => {
  const days = props.points.map((p) => time(p.day));
  const first = Math.min(...days);
  const span = Math.max(...days) - first;
  const w = W.value - left.value - right;
  // days of competitions lie as far apart as they were; on one day only they stand side by side
  return props.points.map((p, i) => ({
    ...p, x: left.value + 6 + (w - 6) * (span ? ((days[i] ?? first) - first) / span : i / Math.max(1, props.points.length - 1)), y: y(p.value),
  }));
});
const path = computed(() => spots.value.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(""));
const hover = ref<number | null>(null);
function move(e: PointerEvent): void {
  const x = e.clientX - (box.value?.getBoundingClientRect().left ?? 0);
  hover.value = spots.value.reduce((best, p, i) => (Math.abs(p.x - x) < Math.abs((spots.value[best]?.x ?? 0) - x) ? i : best), 0);
}
const at = computed(() => (hover.value === null ? null : spots.value[hover.value]) ?? null);
const best = computed(() => (props.mark === undefined ? null : spots.value[props.mark]) ?? null);
const anchor = (x: number) => (x > W.value - 60 ? "end" : x < left.value + 40 ? "start" : "middle");
</script>

<template>
  <figure class="chart">
    <div ref="box" class="plot" @pointermove="move" @pointerdown="move" @pointerleave="hover = null">
      <svg :width="W" :height="H" :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="label">
        <g class="grid">
          <template v-for="v in scale.ticks" :key="v">
            <line :x1="left" :x2="W - right" :y1="y(v)" :y2="y(v)" />
            <text :x="left - 6" :y="y(v) + 4" text-anchor="end">{{ tick(v) }}</text>
          </template>
        </g>
        <line v-if="at" class="cross" :x1="at.x" :x2="at.x" :y1="TOP" :y2="H - BOTTOM" />
        <path :d="path" />
        <circle v-for="(p, i) in spots" :key="i" :cx="p.x" :cy="p.y" :r="i === hover || i === mark ? 6 : 4" />
        <text v-if="best && !at" class="best" :x="best.x" :y="best.y - 11" :text-anchor="anchor(best.x)">{{ best.text }}</text>
        <template v-if="spots.length">
          <text class="day" :x="left" :y="H - 8">{{ day(points[0]?.day ?? "") }}</text>
          <text class="day" :x="W - right + 6" :y="H - 8" text-anchor="end">{{ day(points[points.length - 1]?.day ?? "") }}</text>
        </template>
      </svg>
      <div v-if="at" class="tip" :style="{ left: `${Math.min(Math.max(at.x, 80), W - 80)}px` }" aria-hidden="true">
        <strong>{{ at.text }}</strong><span>{{ day(at.day) }}</span><span class="title">{{ at.title }}</span>
      </div>
    </div>
  </figure>
</template>

<style scoped>
.chart {
  margin: 0;
  /* slot 1 of the validated default palette (dataviz skill), light and dark, as in ColumnChart */
  --series-1: #257de0;
}
@media (prefers-color-scheme: dark) {
  .chart {
    --series-1: #338ced;
  }
}
.plot {
  position: relative;
  touch-action: pan-y;
}
svg {
  display: block;
}
.grid line {
  stroke: var(--line);
}
.grid text,
.day {
  fill: var(--muted);
  font-size: 11px;
}
.cross {
  stroke: var(--muted);
  stroke-width: 1;
}
path {
  fill: none;
  stroke: var(--series-1);
  stroke-width: 2;
  stroke-linejoin: round;
}
circle {
  fill: var(--series-1);
  stroke: var(--panel);
  stroke-width: 2;
}
.best {
  fill: var(--fg);
  font-size: 12px;
  font-weight: 600;
}
.tip {
  position: absolute;
  bottom: 100%;
  margin-bottom: -22px;
  transform: translateX(-50%);
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 4px 8px;
  font-size: 0.8rem;
  display: flex;
  flex-direction: column;
  max-width: 160px;
  pointer-events: none;
  box-shadow: 0 2px 6px rgb(0 0 0 / 0.12);
}
.title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
