<script setup lang="ts">
// Halls and inventory in the administration: occupancy (week or month), bookings and coaches' requests, inventory
// with lending, keys, the facilities themselves with closures and the groups' trainings, settings, and the coaches'
// links when the attendance lists (which have them too) are off.
import { computed, onMounted } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { modules } from "../../modules";
import { can } from "../../session";
import { look } from "../../theme";
import SectionTabs from "../../components/SectionTabs.vue";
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
const badges = computed(() => ({ bookings: facilityNotices.requests, inventory: facilityNotices.overdue, keys: facilityNotices.keys_to_collect }));
onMounted(() => void loadFacilityNotices().catch(() => undefined));
</script>

<template>
  <h1>{{ t("nav.facilities") }}</h1>
  <SectionTabs page="facilities" :tabs="names" :active="tab" :badges="badges" />
  <component :is="all[tab]" />
</template>
