<script setup lang="ts">
// The administration's menu (menu.ts says which pages). Wide windows: one row, the groups open as small lists below
// their button. Narrow ones: one button that names the open page and opens every group at once; the header's tools
// (slot: help, language, sign out) are then in it too. Plain links and disclosure buttons, no ARIA menu: Tab walks
// through, Escape closes and goes back to the button.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { type MenuEntry, menuGroups, SETTINGS } from "../menu";
import { waitingDrafts } from "../notices";
import { waitingMessages, waitingRuns } from "../releases";
import { facilityNotices } from "../views/facilities/notices";
import WbIcon from "./WbIcon.vue";

const { t, te } = useI18n();
const route = useRoute();
const root = useTemplateRef<HTMLElement>("root");
const open = ref<string | null>(null); // key of the open group, "all" for the narrow menu

const query = window.matchMedia?.("(max-width: 1099px)");
const narrow = ref(query?.matches ?? false);
function resized(): void {
  narrow.value = query?.matches ?? false;
  open.value = null;
}

const groups = computed(menuGroups);
const named = computed(() => groups.value.filter((g) => g.key));
/** the narrow menu's block without a heading */
const direct = computed(() => [...groups.value.filter((g) => !g.key).flatMap((g) => g.entries), SETTINGS]);

const current = computed(() => route.path.split("/")[2] ?? "");
const currentName = computed(() => (te(`nav.${current.value}`) ? t(`nav.${current.value}`) : ""));
const holds = (entries: MenuEntry[]): boolean => entries.some((e) => e.key === current.value);
const page = (e: MenuEntry): "page" | undefined => (e.key === current.value ? "page" : undefined);

// numbers of what waits for somebody, on the page and on the closed group it is in
const waiting = computed<Record<string, { count: number; text: string }>>(() => {
  const halls = facilityNotices.requests + facilityNotices.overdue + facilityNotices.keys_to_collect;
  return {
    fees: {
      count: waitingDrafts.value + waitingRuns.value,
      text: [
        waitingDrafts.value ? t("fees.runs.draftsWaiting", waitingDrafts.value) : "",
        waitingRuns.value ? t("releases.run.badge", waitingRuns.value) : "",
      ].filter(Boolean).join(" "),
    },
    messages: { count: waitingMessages.value, text: t("releases.message.badge", waitingMessages.value) },
    facilities: { count: halls, text: t("facilities.waiting", [halls]) },
  };
});
const waitingIn = (entries: MenuEntry[]) => {
  const found = entries.map((e) => waiting.value[e.key]).filter((w) => w?.count);
  return { count: found.reduce((sum, w) => sum + (w?.count ?? 0), 0), text: found.map((w) => w?.text).join(" ") };
};

function toggle(key: string): void {
  open.value = open.value === key ? null : key;
}
/** Close; the focus does not get lost when it was in the list. */
function close(): void {
  if (!open.value) return;
  const list = document.activeElement?.closest(".list");
  const button = list && root.value?.contains(list) ? root.value.querySelector<HTMLElement>('[aria-expanded="true"]') : null;
  open.value = null;
  void nextTick(() => button?.focus());
}
function outside(event: Event): void {
  const target = event.type === "focusout" ? (event as FocusEvent).relatedTarget : event.target;
  // tabbing out closes a group's list, which covers the page; the narrow menu only pushes it down and stays
  if (!narrow.value && target instanceof Element && !target.closest(".group.open")) open.value = null;
}
const stop = useRouter().afterEach(close);
onMounted(() => {
  query?.addEventListener("change", resized);
  document.addEventListener("pointerdown", outside);
});
onBeforeUnmount(() => {
  stop();
  query?.removeEventListener("change", resized);
  document.removeEventListener("pointerdown", outside);
});
</script>

<template>
  <div ref="root" class="menu" :class="{ narrow }" @keydown.esc="close">
    <button v-if="narrow" type="button" class="opener" :aria-expanded="open === 'all'" aria-controls="admin-menu" @click="toggle('all')">
      <WbIcon :name="open === 'all' ? 'close' : 'menu'" />
      <span class="sr-only">{{ t("nav.menu") }}{{ currentName ? ":" : "" }}</span>
      <span class="name" :aria-hidden="currentName ? undefined : true">{{ currentName || t("nav.menu") }}</span>
      <span v-if="waitingIn(groups.flatMap((g) => g.entries)).count" class="badge" :title="waitingIn(groups.flatMap((g) => g.entries)).text">{{
        waitingIn(groups.flatMap((g) => g.entries)).count
      }}</span>
    </button>
    <div v-if="narrow" v-show="open === 'all'" id="admin-menu" class="list all">
      <nav :aria-label="t('nav.menu')">
        <div v-for="g in named" :key="g.key ?? ''" class="block">
          <p :id="`menu-${g.key}`" class="muted">{{ t(`nav.groups.${g.key}`) }}</p>
          <ul :aria-labelledby="`menu-${g.key}`">
            <li v-for="e in g.entries" :key="e.key">
              <RouterLink :to="{ name: e.key }" :aria-current="page(e)" @click="close">
                {{ t(`nav.${e.key}`) }}
                <span v-if="waiting[e.key]?.count" class="badge" :title="waiting[e.key]?.text">{{ waiting[e.key]?.count }}</span>
              </RouterLink>
            </li>
          </ul>
        </div>
        <ul class="block">
          <li v-for="e in direct" :key="e.key">
            <RouterLink :to="{ name: e.key }" :aria-current="page(e)" @click="close">
              <WbIcon v-if="e === SETTINGS" name="settings" />
              {{ t(`nav.${e.key}`) }}
              <span v-if="waiting[e.key]?.count" class="badge" :title="waiting[e.key]?.text">{{ waiting[e.key]?.count }}</span>
            </RouterLink>
          </li>
        </ul>
      </nav>
      <div class="tools"><slot /></div>
    </div>
    <template v-else>
      <nav :aria-label="t('nav.menu')">
        <ul class="bar">
          <template v-for="g in groups" :key="g.key ?? g.entries[0]?.key">
            <li v-if="g.key" class="group" :class="{ open: open === g.key }" @focusout="outside">
              <button type="button" :class="{ current: holds(g.entries) }" :aria-expanded="open === g.key" :aria-controls="`menu-${g.key}`" @click="toggle(g.key)">
                {{ t(`nav.groups.${g.key}`) }}
                <span v-if="waitingIn(g.entries).count" class="badge" :title="waitingIn(g.entries).text">{{ waitingIn(g.entries).count }}</span>
                <span class="chevron" />
              </button>
              <ul v-show="open === g.key" :id="`menu-${g.key}`" class="list">
                <li v-for="e in g.entries" :key="e.key">
                  <RouterLink :to="{ name: e.key }" :aria-current="page(e)" @click="close">
                    {{ t(`nav.${e.key}`) }}
                    <span v-if="waiting[e.key]?.count" class="badge" :title="waiting[e.key]?.text">{{ waiting[e.key]?.count }}</span>
                  </RouterLink>
                </li>
              </ul>
            </li>
            <template v-else>
              <li v-for="e in g.entries" :key="e.key">
                <RouterLink :to="{ name: e.key }" :aria-current="page(e)">
                  {{ t(`nav.${e.key}`) }}
                  <span v-if="waiting[e.key]?.count" class="badge" :title="waiting[e.key]?.text">{{ waiting[e.key]?.count }}</span>
                </RouterLink>
              </li>
            </template>
          </template>
          <li>
            <RouterLink :to="{ name: 'settings' }" :aria-current="page(SETTINGS)" :title="t('nav.settings')" :aria-label="t('nav.settings')">
              <WbIcon name="settings" />
            </RouterLink>
          </li>
        </ul>
      </nav>
      <div class="tools"><slot /></div>
    </template>
  </div>
</template>

<style scoped>
.menu {
  display: flex;
  align-items: center;
  flex: 1 1 auto;
  gap: 12px;
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
.bar {
  display: flex;
  gap: 2px;
}
.tools {
  display: flex;
  align-items: center;
  gap: 12px;
}
.menu:not(.narrow) .tools {
  margin-left: auto;
}
a,
.group > button {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  min-height: var(--field-h);
  padding: 0 10px;
  border: 0;
  border-radius: var(--radius);
  background: none;
  color: var(--fg);
  text-decoration: none;
  white-space: nowrap;
}
a:hover,
.group > button:hover,
.group.open > button {
  background: var(--panel2);
}
a[aria-current],
.group > button.current {
  background: var(--accent-soft);
}
.chevron {
  width: 6px;
  height: 6px;
  margin: -3px 2px 0;
  border: solid var(--muted);
  border-width: 0 1.5px 1.5px 0;
  transform: rotate(45deg);
}
.open .chevron {
  margin-top: 4px;
  transform: rotate(225deg);
}
.group {
  position: relative;
}
.group > .list {
  position: absolute;
  z-index: 30;
  top: calc(100% + 4px);
  left: 0;
  min-width: 100%;
  padding: 4px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow);
}
.badge {
  min-width: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--warn);
  /* the panel colour reads well on the warning colour in both themes (light: white on dark amber, dark: the dark
     panel on light amber) */
  color: var(--panel);
  font-weight: 600;
  font-size: 0.75rem;
  line-height: 18px;
  text-align: center;
}

/* narrow: the button beside the club's name, the open menu as a row of its own below both (the header wraps) */
.narrow {
  display: contents;
}
.opener {
  flex: 0 1 auto;
  min-width: 0;
  max-width: calc(100% - 108px);
  margin-left: auto;
}
.opener .name {
  overflow: hidden;
  text-overflow: ellipsis;
}
.all {
  flex: 1 0 100%;
}
.all nav {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px 8px;
  padding: 4px 0 12px;
}
.all p {
  margin: 0 0 2px;
  padding: 0 10px;
  font-size: 0.8rem;
}
.all .tools {
  flex-wrap: wrap;
  padding: 8px 0 4px;
  border-top: 1px solid var(--line);
}
</style>
