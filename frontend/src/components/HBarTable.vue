<script setup lang="ts">
// Counts as a table with a bar in each row: the table is what screen readers and copy-paste get, the bar (hidden from
// them) shows the size at a glance. One series, so the club's accent colour and no legend.
import { computed } from "vue";
import { useI18n } from "vue-i18n";

export interface CountItem {
  key: string;
  label: string;
  count: number;
}

const props = defineProps<{ items: CountItem[]; caption: string; total?: number }>();
const { t, n } = useI18n();
const max = computed(() => Math.max(1, ...props.items.map((i) => i.count)));
const share = (count: number) => (props.total ? n(count / props.total, "percent") : "");
</script>

<template>
  <table class="hbars">
    <caption>{{ caption }}</caption>
    <thead>
      <tr>
        <th scope="col">{{ caption }}</th>
        <th scope="col" class="bar-col"><span class="sr">{{ t("reports.bar") }}</span></th>
        <th scope="col" class="num">{{ t("reports.count") }}</th>
        <th v-if="total" scope="col" class="num">{{ t("reports.share") }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="i in items" :key="i.key">
        <th scope="row" :title="i.label">{{ i.label }}</th>
        <td class="bar-col" aria-hidden="true">
          <span class="bar" :style="{ width: `${(i.count / max) * 100}%` }" :title="`${i.label}: ${i.count}`" />
        </td>
        <td class="num">{{ i.count }}</td>
        <td v-if="total" class="num muted">{{ share(i.count) }}</td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
.hbars {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}
caption {
  text-align: left;
  font-weight: 600;
  padding: 0 0 6px;
}
thead th {
  font-weight: 500;
  color: var(--muted);
  font-size: 0.8rem;
  text-align: left;
  padding: 2px 6px;
  border-bottom: 1px solid var(--line);
}
tbody th {
  font-weight: 400;
  text-align: left;
  padding: 3px 6px;
  white-space: nowrap;
  max-width: 14rem;
  overflow: hidden;
  text-overflow: ellipsis;
}
td {
  padding: 3px 6px;
}
.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
@media (max-width: 479px) {
  tbody th {
    white-space: normal;
    overflow-wrap: anywhere;
  }
}
.bar-col {
  width: 50%;
}
.bar {
  display: block;
  height: 12px;
  min-width: 2px;
  background: var(--accent);
  border-radius: 0 4px 4px 0;
}
.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
@media (max-width: 520px) {
  .bar-col {
    width: 35%;
  }
  tbody th {
    max-width: 9rem;
  }
}
</style>
