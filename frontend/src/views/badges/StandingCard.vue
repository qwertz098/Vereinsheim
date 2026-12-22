<script setup lang="ts">
// How somebody stands with the Sports Badge in a year: the four areas with the points that count, what is missing for
// the next badge, the swimming. Read by members, coaches and the board alike.
import { useI18n } from "vue-i18n";

import { nextText, swimText } from "./labels";
import type { Standing } from "./types";

defineProps<{ standing: Standing }>();
const { t } = useI18n();
</script>

<template>
  <div class="stack">
    <p v-if="standing.award"><span class="state paid">{{ t("badges.given", [t(`badges.levels.${standing.award}`), standing.year]) }}</span></p>
    <p v-else class="next">{{ nextText(t, standing) }}</p>
    <dl class="areas">
      <div v-for="a in standing.areas" :key="a.area">
        <dt>{{ t(`badges.areas.${a.area}`) }}</dt>
        <dd>
          <strong>{{ a.points ? t(`badges.levels.${["bronze", "silver", "gold"][a.points - 1]}`) : t(a.points === 0 ? "badges.notYet" : "badges.open") }}</strong>
          <span v-if="a.points" class="muted"> · {{ t("badges.points", a.points) }}</span>
        </dd>
        <dd v-if="a.results[0]" class="muted small">{{ [a.results[0].discipline, a.results[0].result].filter(Boolean).join(": ") }}</dd>
      </div>
      <div>
        <dt>{{ t("badges.swimming") }}</dt>
        <dd><strong>{{ t(`badges.swim.${standing.swim}`) }}</strong></dd>
        <dd class="muted small">{{ swimText(t, standing) }}</dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.next {
  font-weight: 600;
}
.areas {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px 16px;
  margin: 0;
}
.areas > div {
  min-width: 0;
  overflow-wrap: anywhere;
}
dt {
  color: var(--muted);
}
dd {
  margin: 0;
}
.small {
  font-size: 0.85rem;
}
</style>
