<script setup lang="ts">
// The frame of the club's website: header with the two-level menu (a drawer on phones), the pages, the footer.
// With the module "homepage" off, "/" shows the small public start page as before and the other addresses are not
// found. The club's own CSS (scoped to .hp-site by the server) is linked only while the website is shown.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import BrandMark from "../../components/BrandMark.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import LanguageSwitch from "../../components/LanguageSwitch.vue";
import MadeWith from "../../components/MadeWith.vue";
import TermsLinks from "../../components/TermsLinks.vue";
import WbIcon from "../../components/WbIcon.vue";
import { loadModules, modules } from "../../modules";
import { loadFont } from "../../site/fonts";
import { loadSite, site } from "../../site/state";
import { href } from "../../site/types";
import { fullName, look } from "../../theme";
import NotFound from "../NotFound.vue";
import PublicHome from "../PublicHome.vue";

const { t } = useI18n();
const route = useRoute();
const state = ref<"loading" | "on" | "off" | "failed">("loading");
const error = ref<unknown>(null);
const menuOpen = ref(false);
const fonts = ref({ heading: "", body: "" });
let cssLink: HTMLLinkElement | null = null;

async function start(): Promise<void> {
  try {
    await loadModules();
    if (!modules.homepage) {
      state.value = "off";
      return;
    }
    const s = await loadSite();
    const [heading, body] = await Promise.all([loadFont(s.heading_font), loadFont(s.body_font)]);
    fonts.value = { heading, body };
    if (s.css_url) {
      cssLink = document.createElement("link");
      cssLink.rel = "stylesheet";
      cssLink.href = s.css_url;
      document.head.appendChild(cssLink);
    }
    state.value = "on";
  } catch (err) {
    error.value = err;
    state.value = "failed";
  }
}

onMounted(start);
onBeforeUnmount(() => cssLink?.remove());
watch(() => route.fullPath, () => (menuOpen.value = false));

const style = computed(() => ({ "--hp-heading-font": fonts.value.heading, "--hp-body-font": fonts.value.body }));
// "e. V." stays together when a long name wraps
const brand = computed(() => fullName().replace(/\b(e\.) (V\.)/, "$1\u00a0$2"));
const isActive = (path: string) => route.path === path || route.path.startsWith(`${path}/`);
</script>

<template>
  <template v-if="state === 'off'">
    <PublicHome v-if="route.path === '/'" />
    <NotFound v-else />
  </template>
  <div v-else-if="state === 'failed'" class="public-fallback card"><ErrorNote :error="error" /></div>
  <div v-else-if="state === 'on' && site" class="hp-site" :class="`layout-${site.layout}`" :style="style">
    <header class="hp-header">
      <div class="hp-bar">
        <RouterLink to="/" class="hp-brand">
          <BrandMark :size="40" />
          <span>{{ brand }}</span>
        </RouterLink>
        <button type="button" class="hp-menu-button" :aria-expanded="menuOpen" aria-controls="hp-nav" @click="menuOpen = !menuOpen">
          <WbIcon name="menu" /> {{ t("site.menu") }}
        </button>
      </div>
      <nav id="hp-nav" class="hp-nav" :class="{ open: menuOpen }" :aria-label="t('site.menu')">
        <ul>
          <li v-for="item in site.menu" :key="item.path" :class="{ 'has-sub': item.children.length }">
            <RouterLink :to="href(item.path)" :class="{ active: isActive(href(item.path)) }">{{ item.title }}</RouterLink>
            <ul v-if="item.children.length" class="sub">
              <li v-for="child in item.children" :key="child.path">
                <RouterLink :to="href(child.path)">{{ child.title }}</RouterLink>
              </li>
            </ul>
          </li>
        </ul>
        <LanguageSwitch class="hp-lang" />
      </nav>
    </header>
    <main class="hp-main">
      <RouterView />
    </main>
    <footer class="hp-footer">
      <nav :aria-label="t('site.footer')">
        <RouterLink v-for="item in site.footer" :key="item.path" :to="href(item.path)">{{ item.title }}</RouterLink>
        <a v-if="site.calendar_path" href="/calendar.ics">{{ t("site.subscribeShort") }}</a>
        <a :href="look.admin_url || '/admin'" class="muted">{{ t("home.admin") }}</a>
      </nav>
      <TermsLinks />
      <MadeWith />
    </footer>
  </div>
  <p v-else class="muted public-fallback">…</p>
</template>

<style>
/* The website's look: the club's colours (theme.ts), fonts chosen in the design, three layouts. Not scoped, so the
   club's own CSS (always under .hp-site) can change it. */
.hp-site {
  --hp-width: 1040px;
  font-family: var(--hp-body-font, inherit);
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}
.hp-site h1,
.hp-site h2,
.hp-site h3 {
  font-family: var(--hp-heading-font, inherit);
}
.hp-site .hp-main {
  min-width: 0;
  flex: 1;
  width: 100%;
  max-width: var(--hp-width);
  margin: 0 auto;
  padding: 16px;
}
.hp-site .hp-header {
  background: var(--panel);
  border-bottom: 4px solid var(--accent);
}
.hp-site .hp-bar {
  max-width: var(--hp-width);
  margin: 0 auto;
  padding: 10px 16px;
  display: flex;
  align-items: center;
  gap: 12px;
}
.hp-site .hp-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
  color: var(--fg);
  text-decoration: none;
  font-family: var(--hp-heading-font, inherit);
  font-weight: 600;
  font-size: 1.2rem;
}
.hp-site .hp-brand span {
  overflow-wrap: anywhere;
}
.hp-site .hp-nav {
  max-width: var(--hp-width);
  margin: 0 auto;
  padding: 0 16px 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.hp-site .hp-nav > ul {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  list-style: none;
  margin: 0;
  padding: 0;
  flex: 1;
}
.hp-site .hp-nav li {
  position: relative;
}
.hp-site .hp-nav a {
  display: block;
  padding: 8px 12px;
  border-radius: var(--radius);
  color: var(--fg);
  text-decoration: none;
}
.hp-site .hp-nav a.active,
.hp-site .hp-nav a.router-link-exact-active {
  background: var(--accent-soft);
}
.hp-site .hp-nav .sub {
  display: none;
  position: absolute;
  z-index: 20;
  min-width: 200px;
  list-style: none;
  margin: 0;
  padding: 4px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.12);
}
.hp-site .hp-nav li.has-sub:hover > .sub,
.hp-site .hp-nav li.has-sub:focus-within > .sub {
  display: block;
}
.hp-site .hp-menu-button {
  display: none;
}
.hp-site .hp-footer {
  border-top: 1px solid var(--line);
  background: var(--panel);
  padding: 16px;
  text-align: center;
}
.hp-site .hp-footer nav a {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
}
.hp-site .hp-footer nav {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px 18px;
}
.hp-site .prose img {
  max-width: 100%;
  height: auto;
  border-radius: var(--radius);
}
.hp-site .prose {
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
}
.hp-site pre {
  overflow-x: auto;
  max-width: 100%;
}
.hp-site .table-scroll {
  overflow-x: auto;
  max-width: 100%;
}
.hp-site .table-scroll table {
  border-collapse: collapse;
}
.hp-site .table-scroll th,
.hp-site .table-scroll td {
  border: 1px solid var(--line);
  padding: 4px 8px;
  text-align: left;
}
.hp-site h1,
.hp-site h2,
.hp-site h3 {
  overflow-wrap: anywhere;
  hyphens: manual;
}
.hp-site .section-title {
  margin-top: 28px;
}
.hp-site .hero {
  position: relative;
  margin: -16px -16px 16px;
}
.hp-site .hero img {
  display: block;
  width: 100%;
  max-height: 420px;
  object-fit: cover;
}
.hp-site .hero .hero-text {
  padding: 16px;
}
.hp-site .hero h1 {
  font-size: 1.8rem;
  margin: 0 0 4px;
}

/* magazine: header in the club colour, the start picture across the page with the title on it */
.hp-site.layout-magazine .hp-header {
  background: var(--accent);
  border-bottom-color: var(--club-accent);
}
.hp-site.layout-magazine .hp-header a,
.hp-site.layout-magazine .hp-brand,
.hp-site.layout-magazine .hp-menu-button {
  color: var(--on-accent);
}
.hp-site.layout-magazine .hp-menu-button {
  background: transparent;
  border-color: rgba(255, 255, 255, 0.55);
}
.hp-site.layout-magazine .hp-nav a.active,
.hp-site.layout-magazine .hp-nav a.router-link-exact-active {
  background: rgba(255, 255, 255, 0.18);
}
.hp-site.layout-magazine .hp-nav .sub a {
  color: var(--fg);
}
.hp-site.layout-magazine .hero.with-picture .hero-text {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  color: #fff;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.65));
  padding: 48px 20px 20px;
}
.hp-site.layout-magazine .hero h1 {
  font-size: 2.2rem;
}

/* compact: one narrow column, small start picture, dates first */
.hp-site.layout-compact {
  --hp-width: 760px;
}
.hp-site.layout-compact .hero img {
  max-height: 220px;
}
.hp-site.layout-compact .home-events {
  order: -1;
}

@media (max-width: 719px) {
  .hp-site .hp-menu-button {
    display: inline-flex;
  }
  .hp-site .hp-nav {
    display: none;
    flex-direction: column;
    align-items: stretch;
  }
  .hp-site .hp-nav.open {
    display: flex;
  }
  .hp-site .hp-nav > ul {
    flex-direction: column;
  }
  .hp-site .hp-nav a {
    padding: 10px 12px;
  }
  .hp-site .hp-nav .sub {
    display: block;
    position: static;
    box-shadow: none;
    border: 0;
    padding: 0 0 0 16px;
    background: transparent;
  }
  .hp-site .hero h1 {
    font-size: 1.45rem;
  }
  .hp-site.layout-magazine .hp-nav .sub a {
    color: var(--on-accent);
  }
  .hp-site.layout-magazine .hero h1 {
    font-size: 1.6rem;
  }
}
.public-fallback {
  max-width: 720px;
  margin: 24px auto;
  padding: 16px;
}
</style>
