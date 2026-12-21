<script setup lang="ts">
// Whether receipts may be issued today: the club's currency (euros only), what the settings still lack, and until
// when the notice allows receipts (§ 63 Abs. 5 AO), with a warning before it runs out.
import { useI18n } from "vue-i18n";

import { formatDay } from "../../dates";
import type { Settings } from "./types";

defineProps<{ settings: Settings }>();
const { t, locale } = useI18n();
</script>

<template>
  <p v-if="!settings.euro" class="note warn">{{ t("donations.state.currency", [settings.currency]) }}</p>
  <p v-else-if="settings.missing.length" class="note warn">
    {{ t("donations.state.missing", [settings.missing.map((k) => t(`donations.fields.${k}`)).join(", ")]) }}
  </p>
  <p v-else-if="settings.days_left !== null && settings.days_left < 0" class="note error">
    {{ t("donations.state.expired", [formatDay(settings.valid_until, locale)]) }}
  </p>
  <p v-else-if="settings.warn" class="note warn">{{ t("donations.state.soon", [formatDay(settings.valid_until, locale), settings.days_left], settings.days_left ?? 0) }}</p>
  <p v-else class="note ok">{{ t("donations.state.ok", [formatDay(settings.valid_until, locale)]) }}</p>
</template>
