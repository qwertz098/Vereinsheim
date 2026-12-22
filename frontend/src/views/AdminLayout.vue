<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api } from "../api";
import BrandMark from "../components/BrandMark.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import MadeWith from "../components/MadeWith.vue";
import WbIcon from "../components/WbIcon.vue";
import { demo } from "../demo";
import { loadModules, modules } from "../modules";
import { loadFeeNotices, waitingDrafts } from "../notices";
import { facilityNotices, loadFacilityNotices } from "./facilities/notices";
import { can, me, signOut } from "../session";
import { shownName } from "../theme";

const { t, d, locale } = useI18n();
// The documentation site built into the image (scripts/build_docs.py): English at /help/, German at /help/de/.
const helpUrl = computed(() => (locale.value === "de" ? "/help/de/" : "/help/"));
const router = useRouter();
const wide = ref(false);
const feeNotices = () =>
  Promise.all([can("fees") ? loadFeeNotices() : undefined, can("facilities") ? loadFacilityNotices() : undefined]);
const hallsWaiting = computed(() => facilityNotices.requests + facilityNotices.overdue + facilityNotices.keys_to_collect);
onMounted(() => void loadModules().then(feeNotices).catch(() => undefined));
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
onBeforeUnmount(stopRefresh);

async function logout(): Promise<void> {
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
      <nav>
        <template v-if="can('members.read')">
          <RouterLink :to="{ name: 'members' }">{{ t("nav.members") }}</RouterLink>
          <RouterLink :to="{ name: 'families' }">{{ t("nav.families") }}</RouterLink>
          <RouterLink :to="{ name: 'structure' }">{{ t("nav.structure") }}</RouterLink>
        </template>
        <RouterLink v-if="modules.fees && can('fees')" :to="{ name: 'fees' }">
          {{ t("nav.fees") }}
          <span v-if="waitingDrafts" class="badge" :title="t('fees.runs.draftsWaiting', waitingDrafts)">{{ waitingDrafts }}</span>
        </RouterLink>
        <RouterLink v-if="modules.pettycash && can('pettycash')" :to="{ name: 'pettycash' }">{{ t("nav.pettycash") }}</RouterLink>
        <RouterLink v-if="modules.coachpay && can('coachpay')" :to="{ name: 'coachpay' }">{{ t("nav.coachpay") }}</RouterLink>
        <RouterLink v-if="modules.donations && can('donations')" :to="{ name: 'donations' }">{{ t("nav.donations") }}</RouterLink>
        <RouterLink v-if="modules.portal && can('members')" :to="{ name: 'portal' }">{{ t("nav.portal") }}</RouterLink>
        <RouterLink v-if="modules.attendance && can('attendance')" :to="{ name: 'attendance' }">{{ t("nav.attendance") }}</RouterLink>
        <RouterLink v-if="modules.competitions && can('competitions')" :to="{ name: 'competitions' }">{{ t("nav.competitions") }}</RouterLink>
        <RouterLink v-if="modules.training && can('training')" :to="{ name: 'training' }">{{ t("nav.training") }}</RouterLink>
        <RouterLink v-if="modules.workhours && can('workhours')" :to="{ name: 'workhours' }">{{ t("nav.workhours") }}</RouterLink>
        <RouterLink v-if="modules.honours && can('honours')" :to="{ name: 'honours' }">{{ t("nav.honours") }}</RouterLink>
        <RouterLink v-if="modules.assembly && can('assembly.minutes')" :to="{ name: 'assembly' }">{{ t("nav.assembly") }}</RouterLink>
        <RouterLink v-if="modules.facilities && can('facilities')" :to="{ name: 'facilities' }">
          {{ t("nav.facilities") }}
          <span v-if="hallsWaiting" class="badge" :title="t('facilities.waiting', [hallsWaiting])">{{ hallsWaiting }}</span>
        </RouterLink>
        <RouterLink v-if="modules.qualifications && can('qualifications')" :to="{ name: 'qualifications' }">{{ t("nav.qualifications") }}</RouterLink>
        <RouterLink v-if="modules.messages && can('messages')" :to="{ name: 'messages' }">{{ t("nav.messages") }}</RouterLink>
        <RouterLink v-if="modules.exports && can('statistics')" :to="{ name: 'reports' }">{{ t("nav.reports") }}</RouterLink>
        <RouterLink v-if="can('members')" :to="{ name: 'consents' }">{{ t("nav.consents") }}</RouterLink>
        <RouterLink v-if="modules.mail && can('club')" :to="{ name: 'mail' }">{{ t("nav.mail") }}</RouterLink>
        <RouterLink v-if="modules.homepage && can('homepage')" :to="{ name: 'homepage' }">{{ t("nav.homepage") }}</RouterLink>
        <RouterLink :to="{ name: 'settings' }" :title="t('nav.settings')" :aria-label="t('nav.settings')">
          <WbIcon name="settings" /> <span class="help-text">{{ t("nav.settings") }}</span>
        </RouterLink>
      </nav>
      <span class="spacer" />
      <a class="help" :href="helpUrl" target="_blank" rel="noopener" :title="t('nav.helpTitle')" :aria-label="t('nav.help')">
        <WbIcon name="help" /> <span class="help-text">{{ t("nav.help") }}</span>
      </a>
      <LanguageSwitch />
      <span class="who muted" :title="me?.name || me?.login">{{ me?.name || me?.login }}</span>
      <button v-if="!demo.demo" type="button" :title="t('nav.logout')" @click="logout">{{ t("nav.logout") }}</button>
    </header>
    <main class="content">
      <p v-if="backupOverdue" class="note warn overdue" role="status">
        {{ backupOverdue.last ? t("backup.overdue.since", [d(new Date(backupOverdue.last), "date")]) : t("backup.overdue.never") }}
        <RouterLink v-if="can('backup')" :to="{ name: 'settings', params: { tab: 'backup' } }">{{ t("backup.overdue.open") }}</RouterLink>
        <template v-else>{{ t("backup.overdue.ask") }}</template>
      </p>
      <RouterView />
    </main>
    <MadeWith />
  </div>
</template>

<style scoped>
.overdue {
  background: color-mix(in srgb, var(--warn, #a86400) 14%, transparent);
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
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: var(--fg);
  text-decoration: none;
}
nav {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}
nav a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: var(--radius);
  color: var(--fg);
  text-decoration: none;
}
nav a.router-link-active {
  background: var(--accent-soft);
}
.spacer {
  flex: 1;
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
.content {
  max-width: 1100px;
  margin: 0 auto;
  padding: 16px;
}
/* Wide screens: one row. The menu wraps inside its own box when it is long, so the help link, language and the
   user's name stay together at the right instead of the name falling onto a line of its own; help and settings show
   only their icon (name as title and label) until the row is wide enough for all texts. Below 1000 px the header
   wraps as before: the menu takes a row of its own. */
@media (min-width: 1000px) {
  .top {
    flex-wrap: nowrap;
  }
  nav {
    flex: 1 1 auto;
    min-width: 0;
  }
  .spacer {
    flex: 0 0 0;
  }
  nav a {
    padding: 6px 8px;
  }
  .brand,
  .help,
  .who {
    flex: 0 0 auto;
    white-space: nowrap;
  }
  .who {
    max-width: 14em;
    overflow: hidden;
    text-overflow: ellipsis;
  }
}
@media (min-width: 1000px) and (max-width: 1599px) {
  .help-text {
    display: none;
  }
}
@media (max-width: 719px) {
  .who {
    display: none;
  }
}
</style>
