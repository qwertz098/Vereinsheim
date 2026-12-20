<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import BrandMark from "../components/BrandMark.vue";
import LanguageSwitch from "../components/LanguageSwitch.vue";
import MadeWith from "../components/MadeWith.vue";
import WbIcon from "../components/WbIcon.vue";
import { loadModules, modules } from "../modules";
import { loadFeeNotices, waitingDrafts } from "../notices";
import { me, signOut } from "../session";
import { shownName } from "../theme";

const { t } = useI18n();
const router = useRouter();
const wide = ref(false);
onMounted(() => void loadModules().then(loadFeeNotices).catch(() => undefined));
// refresh the badge on every page change (a run made, finalized or deleted elsewhere)
const stopRefresh = router.afterEach(() => void loadFeeNotices().catch(() => undefined));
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
        <RouterLink :to="{ name: 'members' }">{{ t("nav.members") }}</RouterLink>
        <RouterLink :to="{ name: 'families' }">{{ t("nav.families") }}</RouterLink>
        <RouterLink :to="{ name: 'structure' }">{{ t("nav.structure") }}</RouterLink>
        <RouterLink v-if="modules.fees" :to="{ name: 'fees' }">
          {{ t("nav.fees") }}
          <span v-if="waitingDrafts" class="badge" :title="t('fees.runs.draftsWaiting', waitingDrafts)">{{ waitingDrafts }}</span>
        </RouterLink>
        <RouterLink v-if="modules.portal" :to="{ name: 'portal' }">{{ t("nav.portal") }}</RouterLink>
        <RouterLink v-if="modules.messages" :to="{ name: 'messages' }">{{ t("nav.messages") }}</RouterLink>
        <RouterLink :to="{ name: 'consents' }">{{ t("nav.consents") }}</RouterLink>
        <RouterLink v-if="modules.mail" :to="{ name: 'mail' }">{{ t("nav.mail") }}</RouterLink>
        <RouterLink :to="{ name: 'settings' }"><WbIcon name="settings" /> {{ t("nav.settings") }}</RouterLink>
      </nav>
      <span class="spacer" />
      <LanguageSwitch />
      <span class="who muted">{{ me?.name || me?.login }}</span>
      <button type="button" :title="t('nav.logout')" @click="logout">{{ t("nav.logout") }}</button>
    </header>
    <main class="content">
      <RouterView />
    </main>
    <MadeWith />
  </div>
</template>

<style scoped>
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
@media (max-width: 719px) {
  .who {
    display: none;
  }
}
</style>
