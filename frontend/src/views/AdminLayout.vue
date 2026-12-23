<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api, whenChanged } from "../api";
import AdminMenu from "../components/AdminMenu.vue";
import BrandMark from "../components/BrandMark.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import MadeWith from "../components/MadeWith.vue";
import SharedNote from "../components/SharedNote.vue";
import WbIcon from "../components/WbIcon.vue";
import { demo } from "../demo";
import { keepGuide, openGuide } from "../guides";
import { loadFeeNotices } from "../notices";
import { heldText, loadReleases, type Waiting } from "../releases";
import { can, me, signOut } from "../session";
import { look, shownName } from "../theme";
import { loadFacilityNotices } from "./facilities/notices";

const { t, d, locale } = useI18n();
// The documentation site built into the image (scripts/build_docs.py): English at /help/, German at /help/de/.
const helpUrl = computed(() => (locale.value === "de" ? "/help/de/" : "/help/"));
const router = useRouter();
const route = useRoute();
const wide = ref(false);
const feeNotices = () =>
  Promise.all([can("fees") ? loadFeeNotices() : undefined, can("facilities") ? loadFacilityNotices() : undefined, loadReleases()]);
onMounted(() => void feeNotices().catch(() => undefined));
// refresh the badge on every page change (a run made, finalized or deleted elsewhere)
const stopRefresh = router.afterEach(() => void feeNotices().catch(() => undefined));

// Every administrator sees when backups are overdue (backend backup.health); fixing it needs the backup role.
const backupOverdue = ref<{ last: string | null } | null>(null);
async function checkBackups(): Promise<void> {
  try {
    const info = await api.get<{ backup_overdue: boolean; last_good_backup: string | null }>("/system");
    backupOverdue.value = info.backup_overdue ? { last: info.last_good_backup } : null;
  } catch {
    backupOverdue.value = null;
  }
}
onMounted(checkBackups);
const stopBackupCheck = router.afterEach(() => void checkBackups());
onBeforeUnmount(stopBackupCheck);
onBeforeUnmount(whenChanged((path) => path === "/backup/run" && void checkBackups()));
onBeforeUnmount(stopRefresh);
// Released, taken back or newly waiting through a step on the open page. A message sent from another page than the
// messages' own (payment requests, invitations, reminders) may wait now: say so there.
const heldNow = ref<Waiting | null>(null);
onBeforeUnmount(
  whenChanged(() => {
    loadReleases(true).then(
      (found) => (heldNow.value = found && !["message", "messages"].includes(String(route.name)) ? found : heldNow.value),
      () => undefined,
    );
  }),
);
onBeforeUnmount(router.afterEach(() => (heldNow.value = null)));

async function logout(): Promise<void> {
  keepGuide(null);
  await signOut();
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="admin">
    <header class="top">
      <RouterLink to="/admin" class="brand">
        <BrandMark :size="28" @wide="wide = $event" />
        <span :class="{ 'name-beside-wide': wide }">{{ shownName() }}</span>
      </RouterLink>
      <AdminMenu>
        <a class="help" :href="helpUrl" target="_blank" rel="noopener" :title="t('nav.helpTitle')" :aria-label="t('nav.help')">
          <WbIcon name="help" /> <span class="help-text">{{ t("nav.help") }}</span>
        </a>
        <LanguageSwitch />
        <RouterLink v-if="!look.local" class="who muted" :to="{ name: 'settings', params: { tab: 'account' } }" :title="me?.name || me?.login" :aria-label="`${me?.name || me?.login}, ${t('settings.tabs.account')}`">{{ me?.name || me?.login }}</RouterLink>
        <button v-if="!demo.demo && !look.local" type="button" class="logout" :title="t('nav.logout')" @click="logout">{{ t("nav.logout") }}</button>
      </AdminMenu>
    </header>
    <main class="content">
      <SharedNote v-if="look.local" />
      <p v-if="backupOverdue" class="note warn overdue" role="status">
        {{ backupOverdue.last ? t("backup.overdue.since", [d(new Date(backupOverdue.last), "date")]) : t("backup.overdue.never") }}
        <RouterLink v-if="can('backup')" :to="{ name: 'settings', params: { tab: 'backup' } }">{{ t("backup.overdue.open") }}</RouterLink>
        <template v-else>{{ t("backup.overdue.ask") }}</template>
      </p>
      <p v-if="openGuide && route.name !== 'guide'" class="note way-back">
        <RouterLink :to="{ name: 'guide', params: { id: openGuide.id }, query: { step: openGuide.step } }">{{ t("guides.wayBack", [t(`guides.kinds.${openGuide.kind}.name`)]) }}</RouterLink>
        <button type="button" class="icon" :aria-label="t('guides.wayBackClose')" :title="t('guides.wayBackClose')" @click="keepGuide(null)"><WbIcon name="close" /></button>
      </p>
      <p v-if="heldNow" class="note warn way-back" role="status" data-test="held-now">
        <span>{{ t("releases.message.heldNow", [heldNow.title, heldText(heldNow.release)]) }} <RouterLink :to="{ name: 'message', params: { id: heldNow.id } }">{{ t("releases.message.open") }}</RouterLink></span>
      </p>
      <RouterView />
    </main>
    <MadeWith />
  </div>
</template>

<style scoped>
.overdue {
  margin: 0 0 12px;
}
.way-back {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 0 0 12px;
}
.top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 8px 16px;
  background: var(--panel);
  border-bottom: 3px solid var(--accent);
}
.brand {
  flex: 0 1 auto;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: var(--fg);
  text-decoration: none;
}
.brand > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.help {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: var(--radius);
  color: var(--fg);
  text-decoration: none;
}
.help:hover {
  background: var(--accent-soft);
}
.content {
  max-width: 1100px;
  margin: 0 auto;
  padding: 16px;
}
.who {
  max-width: 14em;
  text-decoration: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* On a phone the name gives way, so that the menu's button stays beside it. */
@media (max-width: 719px) {
  .brand {
    flex: 1 1 96px;
  }
}
/* From 1100 px on one row with the menu in it (AdminMenu.vue): a long club name gives way, the help is its icon, and
   the account's name shows where there is room for it. */
@media (min-width: 1100px) {
  .top {
    flex-wrap: nowrap;
  }
}
@media (max-width: 719px), (min-width: 1100px) and (max-width: 1399px) {
  .who {
    display: none;
  }
}
@media (min-width: 1100px) and (max-width: 1599px) {
  .help-text {
    display: none;
  }
}
</style>
