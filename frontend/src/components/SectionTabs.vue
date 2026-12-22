<script setup lang="ts">
// The tabs of an administration page: one bar for all of them. From 720 px on they wrap, so every tab is in sight; on
// a phone they scroll sideways, a faded edge says that there are more, and the open one is always in sight.
import { nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { LocationQueryRaw } from "vue-router";

const props = defineProps<{
  /** name of the route (its first parameter is the tab), also its text under "nav" */
  page: string;
  tabs: readonly string[];
  active: string;
  /** numbers of what waits, per tab */
  badges?: Record<string, number>;
  /** query the open tab keeps in its address (filters) */
  query?: LocationQueryRaw;
}>();
const { t } = useI18n();
const bar = useTemplateRef<HTMLElement>("bar");
const more = ref({ left: false, right: false });

function measure(): void {
  const el = bar.value;
  if (!el) return;
  more.value = { left: el.scrollLeft > 2, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 2 };
}
async function show(): Promise<void> {
  await nextTick();
  const el = bar.value;
  const tab = el?.querySelector<HTMLElement>(".active");
  // only the bar scrolls (scrollIntoView would move the page too); the neighbour stays partly visible
  if (el && tab) el.scrollLeft = tab.offsetLeft - (el.clientWidth - tab.offsetWidth) / 2;
  measure();
}
watch(() => [props.active, props.tabs, props.badges], show, { deep: true });
onMounted(() => {
  void show();
  window.addEventListener("resize", show); // also a phone that is turned
  void document.fonts?.ready.then(show); // the font changes the widths
});
onBeforeUnmount(() => window.removeEventListener("resize", show));
</script>

<template>
  <nav ref="bar" class="tabs" :class="{ left: more.left, right: more.right }" :aria-label="t(`nav.${page}`)" @scroll.passive="measure">
    <RouterLink
      v-for="name in tabs"
      :key="name"
      :to="{ name: page, params: { tab: name }, query: active === name ? query : undefined }"
      :aria-current="active === name ? 'page' : undefined"
      :class="{ active: active === name }"
    >
      {{ t(`${page}.tabs.${name}`) }}<span v-if="badges?.[name]" class="badge">{{ badges[name] }}</span>
    </RouterLink>
  </nav>
</template>

<style scoped>
.tabs {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 0 4px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 16px;
}
.tabs a {
  padding: 8px 12px;
  color: var(--muted);
  text-decoration: none;
  border-bottom: 2px solid transparent;
  white-space: nowrap;
}
.tabs a:hover {
  color: var(--fg);
}
.tabs a:focus-visible {
  outline-offset: -2px; /* the bar would cut it off */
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
@media (max-width: 719px) {
  .tabs {
    --l: #000;
    --r: #000;
    flex-wrap: nowrap;
    overflow-x: auto;
    /* to the window's edge */
    margin-inline: -16px;
    padding-inline: 16px;
    scrollbar-width: none;
    mask-image: linear-gradient(to right, var(--l), #000 40px, #000 calc(100% - 40px), var(--r));
  }
  .tabs::-webkit-scrollbar {
    display: none;
  }
  .tabs.left {
    --l: transparent;
  }
  .tabs.right {
    --r: transparent;
  }
}
</style>
