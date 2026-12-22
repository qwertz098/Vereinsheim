<script setup lang="ts">
// The people of a year or group with their points per area; a tap on a name opens them.
import { useI18n } from "vue-i18n";

import { nextText } from "./labels";
import { AREAS, type Standing } from "./types";

defineProps<{ items: Standing[] }>();
const emit = defineEmits<{ open: [Standing] }>();
const { t } = useI18n();
</script>

<template>
  <div class="scroll">
    <table class="plain">
      <thead>
        <tr>
          <th>{{ t("badges.name") }}</th>
          <th v-for="a in AREAS" :key="a" class="num">{{ t(`badges.areas.${a}`) }}</th>
          <th>{{ t("badges.swimming") }}</th>
          <th>{{ t("badges.stand") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="s in items" :key="s.member_id">
          <td><button type="button" class="link" @click="emit('open', s)">{{ s.name }}</button></td>
          <td v-for="a in s.areas" :key="a.area" class="num">{{ a.points ?? "–" }}</td>
          <td>{{ t(`badges.swim.${s.swim}`) }}</td>
          <td>
            <span v-if="s.award" class="state paid">{{ t("badges.given", [t(`badges.levels.${s.award}`), s.year]) }}</span>
            <span v-else-if="s.ready" class="state credit">{{ t("badges.ready", [t(`badges.levels.${s.level}`)]) }}</span>
            <template v-else>{{ nextText(t, s) }}</template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.scroll {
  overflow-x: auto;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  text-decoration: underline;
  white-space: normal;
  text-align: left;
  /* whole words stay whole: the table scrolls sideways, so a name need not shrink to single letters */
  overflow-wrap: break-word;
}
</style>
