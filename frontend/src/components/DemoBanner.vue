<script setup lang="ts">
// Shown on every page of the public demo: invented data, nightly reset, nothing sent, no warranty; and a button
// that puts the demo club back (inline confirmation; the server allows it once in five minutes). On a phone it is one
// line with "More"; the first visit shows everything once. Other installations never ask: the look says demo or not.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { useAction } from "../composables";
import { demo, loadDemo, resetDemo } from "../demo";
import { look } from "../theme";
import ErrorNote from "./ErrorNote.vue";

const SEEN = "vh-demo-banner-seen";
const { t, locale } = useI18n();
const asking = ref(false);
const expanded = ref(!localStorage.getItem(SEEN));
const { busy, error, run } = useAction();

watch(
  () => look.demo,
  (on) => {
    if (!on) return;
    localStorage.setItem(SEEN, "1");
    void loadDemo().catch(() => undefined);
  },
  { immediate: true },
);

const lastReset = computed(() =>
  demo.last_reset
    ? new Intl.DateTimeFormat(locale.value, { dateStyle: "short", timeStyle: "short" }).format(new Date(demo.last_reset))
    : "",
);

async function confirmReset(): Promise<void> {
  await run(resetDemo);
}
</script>

<template>
  <aside v-if="demo.demo" class="demo-banner" :class="{ expanded }" role="note">
    <p v-if="demo.wasReset" class="was-reset"><strong>{{ t("demo.wasReset") }}</strong></p>
    <p class="line">
      <strong>{{ t("demo.title") }}</strong>
      <span class="short">{{ t("demo.short") }}</span>
      <button type="button" class="more" :aria-expanded="expanded" @click="expanded = !expanded">
        {{ expanded ? t("demo.less") : t("demo.more") }}
      </button>
    </p>
    <div class="details">
      <div class="text">
        <p>
          <strong class="wide-title">{{ t("demo.title") }}</strong>
          {{ t("demo.text") }}
          <span v-if="lastReset" class="last">{{ t("demo.lastReset", [lastReset]) }}</span>
        </p>
        <p class="warranty">{{ t("demo.warranty") }}</p>
        <ErrorNote :error="error" />
      </div>
      <div class="actions">
        <button v-if="!asking" type="button" @click="asking = true">{{ t("demo.reset") }}</button>
        <template v-else>
          <span>{{ t("demo.resetConfirm") }}</span>
          <button type="button" class="danger" :disabled="busy" @click="confirmReset">{{ t("demo.resetYes") }}</button>
          <button type="button" :disabled="busy" @click="asking = false">{{ t("common.cancel") }}</button>
        </template>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.demo-banner {
  background: #fff4d6;
  color: #3d2c00;
  border-bottom: 1px solid #e0a24a;
  padding: 6px 16px;
  font-size: 0.85rem;
  line-height: 1.35;
}
.demo-banner p {
  margin: 1px 0;
}
.line {
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.short {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.more {
  flex: none;
  padding: 0 6px;
  min-height: 0;
  border: none;
  background: none;
  color: inherit;
  text-decoration: underline;
  font-size: inherit;
}
.details {
  display: none;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 16px;
  margin-top: 4px;
}
.expanded .details {
  display: flex;
}
.text {
  flex: 1 1 420px;
  min-width: 0;
}
.last {
  white-space: nowrap;
}
.warranty {
  font-size: 0.78rem;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  max-width: 100%;
}
.actions span {
  max-width: 340px;
}
.was-reset {
  color: #1b5e20;
}
/* wide screens: everything at once, no "More" */
.wide-title {
  display: none;
}
@media (min-width: 760px) {
  .line {
    display: none;
  }
  .wide-title {
    display: inline;
  }
  .details {
    display: flex;
    margin-top: 0;
  }
}
</style>
