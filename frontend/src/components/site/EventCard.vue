<script setup lang="ts">
// One date of the calendar: when, where (with a link to the map), what, who to ask, attachment, and how to take it
// along: "Add to calendar" (a file for one's own calendar) and "Share" (the permanent short link, as QR code too).
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import { dayParts } from "../../site/dates";
import { href, type PublicEvent } from "../../site/types";
import { publicBase } from "../../theme";
import CopyLink from "../CopyLink.vue";
import QrCode from "./QrCode.vue";

const props = defineProps<{ event: PublicEvent; open?: boolean }>();
const { t, locale } = useI18n();
const sharing = ref(false);
const start = computed(() => dayParts(props.event.start_date, locale.value));
const end = computed(() => (props.event.end_date ? dayParts(props.event.end_date, locale.value) : null));
const when = computed(() => {
  const e = props.event;
  const days = end.value ? `${start.value.full} – ${end.value.full}` : start.value.full;
  if (e.all_day) return days;
  return `${days}, ${e.start_time}${e.end_time ? `–${e.end_time}` : ""}`;
});
const shortUrl = computed(() => `${publicBase()}${props.event.short}`);
</script>

<template>
  <article :id="`event-${event.id}`" class="event" :class="{ open }">
    <div class="badge" aria-hidden="true">
      <span class="wd">{{ start.weekday }}</span>
      <span class="d">{{ start.day }}</span>
      <span class="m">{{ start.month }}</span>
    </div>
    <div class="body">
      <h3>
        <RouterLink v-if="event.path && !open" :to="href(event.path)">{{ event.title }}</RouterLink>
        <template v-else>{{ event.title }}</template>
      </h3>
      <p class="meta">
        <span>{{ when }}</span>
        <template v-if="event.place">
          · <a :href="event.map_url" rel="noopener nofollow" target="_blank" :title="t('site.map')">{{ event.place }}</a>
        </template>
        <template v-if="event.department">
          ·
          <RouterLink v-if="event.department.path" :to="href(event.department.path)">{{ event.department.name }}</RouterLink>
          <span v-else>{{ event.department.name }}</span>
        </template>
      </p>
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
      <div v-if="event.html" class="prose" v-html="event.html" />
      <p v-if="event.contact || event.contact_text" class="contact">
        <strong>{{ t("site.contact") }}:</strong>
        <template v-if="event.contact">
          {{ event.contact.name }}
          <a v-if="event.contact.email" :href="`mailto:${event.contact.email}`">{{ event.contact.email }}</a>
          <a v-if="event.contact.phone" :href="`tel:${event.contact.phone}`">{{ event.contact.phone }}</a>
        </template>
        <span v-if="event.contact_text">{{ event.contact_text }}</span>
      </p>
      <div class="links">
        <a v-if="event.attachment_url" :href="event.attachment_url" class="button" download>{{ t("site.attachment", [event.attachment_name]) }}</a>
        <a :href="event.ics_url" class="button" download>{{ t("site.addToCalendar") }}</a>
        <button type="button" :aria-expanded="sharing" @click="sharing = !sharing">{{ t("site.share") }}</button>
      </div>
      <div v-if="sharing" class="share">
        <QrCode :text="shortUrl" :label="t('site.qrLabel', [event.title])" :size="160" />
        <CopyLink :link="shortUrl" :intro="t('site.shareHint')" />
      </div>
    </div>
  </article>
</template>

<style scoped>
.event {
  display: flex;
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
  min-width: 0;
}
.event.open {
  background: var(--accent-soft);
  border-radius: var(--radius);
  padding: 12px;
}
.badge {
  flex: none;
  width: 56px;
  display: flex;
  flex-direction: column;
  align-items: center;
  border-radius: var(--radius);
  background: var(--accent);
  color: var(--on-accent);
  padding: 4px 0;
  line-height: 1.15;
  height: fit-content;
}
.badge .d {
  font-size: 1.35rem;
  font-weight: 600;
}
.badge .wd,
.badge .m {
  font-size: 0.75rem;
  text-transform: uppercase;
}
.body {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
  hyphens: auto;
  hyphenate-limit-chars: 10 4 4;
}
h3 {
  margin: 0 0 2px;
  font-size: 1.05rem;
}
.meta {
  margin: 0 0 6px;
  color: var(--muted);
  font-size: 0.9rem;
}
.contact {
  font-size: 0.9rem;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
}
.links {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}
.links .button,
.links button {
  min-height: 32px;
  font-size: 0.85rem;
  padding: 0 10px;
  white-space: normal;
}
.share {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  margin-top: 10px;
}
.share > :last-child {
  flex: 1;
  min-width: 200px;
}
</style>
