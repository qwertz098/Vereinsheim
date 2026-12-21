<script setup lang="ts">
// Columns in plain SVG (no chart library): one or two series over categories (years, age bands). Thin columns with
// 4px rounded tops on the baseline, a 2px gap between neighbours, a recessive grid, one y axis. Hovering
// a category (pointer) shows its values; the same numbers are always in the table beside the chart (the caller's),
// which is the way for keyboards and screen readers, so the chart itself only carries a label.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import { scale } from "../chartScale";

export interface Series {
  name: string;
  /** CSS colour, e.g. "var(--series-1)" */
  color: string;
  values: number[];
}

const props = defineProps<{ labels: string[]; series: Series[]; label: string }>();

// drawn in CSS pixels at the width it gets, so text keeps its size on a phone
const box = ref<HTMLElement | null>(null);
const W = ref(640);
const H = 220;
const PAD = { top: 12, right: 8, bottom: 28, left: 36 };
const plotW = computed(() => W.value - PAD.left - PAD.right);
const plotH = H - PAD.top - PAD.bottom;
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

const grid = computed(() => scale(Math.max(0, ...props.series.flatMap((s) => s.values))));
const top = computed(() => grid.value.top);
const ticks = computed(() => grid.value.ticks);
const slot = computed(() => plotW.value / Math.max(1, props.labels.length));
const barW = computed(() => Math.max(2, Math.min(28, (slot.value * 0.72 - 2 * (props.series.length - 1)) / props.series.length)));
const y = (v: number) => PAD.top + plotH - (v / top.value) * plotH;
// show every n-th label so they do not run into each other
const every = computed(() => Math.max(1, Math.ceil((props.labels.length * 38) / plotW.value)));

/** A column with 4px rounded top corners standing on the baseline. */
function column(x: number, value: number): string {
  const h = Math.max(0, (value / top.value) * plotH);
  if (h === 0) return "";
  const r = Math.min(4, h, barW.value / 2);
  const base = PAD.top + plotH;
  const w = barW.value;
  return `M${x},${base}V${base - h + r}Q${x},${base - h} ${x + r},${base - h}H${x + w - r}Q${x + w},${base - h} ${x + w},${base - h + r}V${base}Z`;
}
function x0(i: number, s: number): number {
  const group = props.series.length * barW.value + 2 * (props.series.length - 1);
  return PAD.left + i * slot.value + (slot.value - group) / 2 + s * (barW.value + 2);
}

const hover = ref<number | null>(null);
const tipLeft = computed(() => (hover.value === null ? 0 : PAD.left + (hover.value + 0.5) * slot.value));
</script>

<template>
  <figure class="chart">
    <ul v-if="series.length > 1" class="legend">
      <li v-for="s in series" :key="s.name"><span class="swatch" :style="{ background: s.color }" />{{ s.name }}</li>
    </ul>
    <div ref="box" class="plot">
      <svg :width="W" :height="H" :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="label" @pointerleave="hover = null">
        <g class="grid">
          <template v-for="v in ticks" :key="v">
            <line :x1="PAD.left" :x2="W - PAD.right" :y1="y(v)" :y2="y(v)" />
            <text :x="PAD.left - 6" :y="y(v) + 4" text-anchor="end">{{ v }}</text>
          </template>
        </g>
        <g v-for="(lab, i) in labels" :key="lab">
          <rect
            class="hit"
            :x="PAD.left + i * slot"
            :y="PAD.top"
            :width="slot"
            :height="plotH"
            @pointerenter="hover = i"
          />
          <rect v-if="hover === i" class="hilite" :x="PAD.left + i * slot" :y="PAD.top" :width="slot" :height="plotH" />
          <path v-for="(s, si) in series" :key="s.name" :d="column(x0(i, si), s.values[i] ?? 0)" :fill="s.color" />
          <text v-if="i % every === 0" class="xlab" :x="PAD.left + (i + 0.5) * slot" :y="H - 8" text-anchor="middle">{{ lab }}</text>
        </g>
      </svg>
      <div v-if="hover !== null" class="tip" :style="{ left: `${Math.min(Math.max(tipLeft, 60), W - 60)}px` }" role="status">
        <strong>{{ labels[hover] }}</strong>
        <span v-for="s in series" :key="s.name"><b>{{ s.values[hover] ?? 0 }}</b> {{ s.name }}</span>
      </div>
    </div>
  </figure>
</template>

<style scoped>
.chart {
  margin: 0;
  /* categorical slots 1 and 2 of the validated default palette (dataviz skill), light and dark */
  --series-1: #257de0;
  --series-2: #f47230;
}
@media (prefers-color-scheme: dark) {
  .chart {
    --series-1: #338ced;
    --series-2: #e76624;
  }
}
.plot {
  position: relative;
}
svg {
  display: block;
  overflow: visible;
}
.grid line {
  stroke: var(--line);
  stroke-width: 1;
  vector-effect: non-scaling-stroke;
}
.grid text,
.xlab {
  fill: var(--muted);
  font-size: 11px;
}
.hit {
  fill: transparent;
}
.hilite {
  fill: var(--accent-soft);
  pointer-events: none;
}
path {
  pointer-events: none;
}
.tip {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 4px 8px;
  font-size: 0.8rem;
  display: flex;
  flex-direction: column;
  pointer-events: none;
  white-space: nowrap;
  box-shadow: 0 2px 6px rgb(0 0 0 / 0.12);
}
.legend {
  display: flex;
  gap: 14px;
  list-style: none;
  margin: 0 0 6px;
  padding: 0;
  font-size: 0.85rem;
}
.swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  margin-right: 6px;
}
</style>
