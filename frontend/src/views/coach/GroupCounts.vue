<script setup lang="ts">
// Attendance of one group in a period: sessions held and cancelled, average present, per member (coach page and the
// board's statistics).
import { useI18n } from "vue-i18n";

import type { GroupCount } from "./types";

defineProps<{ group: GroupCount }>();
const { t, locale } = useI18n();
</script>

<template>
  <section class="card stack">
    <h2>{{ group.name }}</h2>
    <p class="muted">{{ t("coachApp.groupSummary", [group.held, group.cancelled, group.average_present.toLocaleString(locale)]) }}</p>
    <div v-if="group.members.length" class="scroll">
      <table class="plain">
        <thead>
          <tr>
            <th>{{ t("coachApp.name") }}</th>
            <th class="num" :title="t('coachApp.status.present')">{{ t("coachApp.short.present") }}</th>
            <th class="num" :title="t('coachApp.status.excused')">{{ t("coachApp.short.excused") }}</th>
            <th class="num" :title="t('coachApp.status.absent')">{{ t("coachApp.short.absent") }}</th>
            <th class="num">%</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in group.members" :key="`${m.member_id}-${m.role}-${m.name}`">
            <td>{{ m.name }} <small v-if="m.role !== 'participant'" class="muted">{{ t(`members.roles.${m.role}`) }}</small></td>
            <td class="num">{{ m.present }}</td>
            <td class="num">{{ m.excused }}</td>
            <td class="num">{{ m.absent }}</td>
            <td class="num">{{ m.rate }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.scroll {
  overflow-x: auto;
}
</style>
