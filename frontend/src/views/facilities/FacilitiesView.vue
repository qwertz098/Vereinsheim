<script setup lang="ts">
// Halls and inventory in the administration: occupancy (week or month), bookings and coaches' requests, inventory
// with lending, keys, the facilities themselves with closures and the groups' trainings, settings, and the coaches'
// links when the attendance lists (which have them too) are off.
import { computed, nextTick, onMounted, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { modules } from "../../modules";
import { can } from "../../session";
import { look } from "../../theme";
import CoachLinksTab from "../attendance/CoachLinksTab.vue";
import BookingsTab from "./BookingsTab.vue";
import FacilitiesTab from "./FacilitiesTab.vue";
import InventoryTab from "./InventoryTab.vue";
import KeysTab from "./KeysTab.vue";
import { facilityNotices, loadFacilityNotices } from "./notices";
import OccupancyTab from "./OccupancyTab.vue";
import SettingsTab from "./SettingsTab.vue";

const { t } = useI18n();
const route = useRoute();
const all = { occupancy: OccupancyTab, bookings: BookingsTab, inventory: InventoryTab, keys: KeysTab, facilities: FacilitiesTab, settings: SettingsTab, links: CoachLinksTab } as const;
type Tab = keyof typeof all;
const names = computed(() => (Object.keys(all) as Tab[]).filter((n) => n !== "links" || (!look.local && !modules.attendance && can("attendance"))));
const tab = computed<Tab>(() => {
  const value = route.params.tab;
  return typeof value === "string" && names.value.includes(value as Tab) ? (value as Tab) : "occupancy";
});
const badge = (name: Tab): number =>
  name === "bookings" ? facilityNotices.requests : name === "inventory" ? facilityNotices.overdue : name === "keys" ? facilityNotices.keys_to_collect : 0;
// on a phone the tabs scroll sideways: the open one is always in sight
const bar = useTemplateRef<HTMLElement>("bar");
const showTab = () => nextTick(() => bar.value?.querySelector(".active")?.scrollIntoView({ block: "nearest", inline: "nearest" }));
watch(tab, showTab);
watch(facilityNotices, showTab); // the counts widen the tabs
onMounted(() => {
  void showTab();
  void loadFacilityNotices().catch(() => undefined);
});
</script>

<template>
  <h1>{{ t("nav.facilities") }}</h1>
  <nav ref="bar" class="tabs" :aria-label="t('nav.facilities')">
    <RouterLink
      v-for="name in names"
      :key="name"
      :to="{ name: 'facilities', params: { tab: name } }"
      :aria-current="tab === name ? 'page' : undefined"
      :class="{ active: tab === name }"
    >
      {{ t(`facilities.tabs.${name}`) }}<span v-if="badge(name)" class="badge">{{ badge(name) }}</span>
    </RouterLink>
  </nav>
  <component :is="all[tab]" />
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 16px;
  overflow-x: auto;
}
.tabs a {
  padding: 8px 12px;
  color: var(--muted);
  text-decoration: none;
  border-bottom: 2px solid transparent;
  white-space: nowrap;
}
.tabs a.active {
  color: var(--fg);
  border-bottom-color: var(--accent);
}
.badge {
  margin-left: 6px;
  padding: 0 6px;
  border-radius: 9px;
  background: var(--warn);
  color: var(--panel);
  font-size: 0.75rem;
}
</style>
