<script setup lang="ts">
// One date of the club in the members' area; `short` leaves out the text, contact and attachment.
import { computed } from "vue";
import { useI18n } from "vue-i18n";

import { download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { dayParts } from "../../site/dates";
import type { MyDate } from "./types";

const props = defineProps<{ date: MyDate; short?: boolean }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
// fetched, not a plain link: an ended sign-in must not be saved as the file
const attachment = () => run(() => download(`/public/my/dates/${props.date.id}/attachment`));
const when = computed(() => {
  const d = props.date;
  const first = dayParts(d.start_date, locale.value).full;
  const days = d.end_date ? `${first} – ${dayParts(d.end_date, locale.value).full}` : first;
  return d.start_time ? `${days}, ${d.start_time}${d.end_time ? `–${d.end_time}` : ""}` : days;
});
</script>

<template>
  <article class="date">
    <component :is="short ? 'h3' : 'h2'">{{ date.title }} <span v-if="date.members_only" class="only">{{ t("my.membersOnly") }}</span></component>
    <p class="muted">
      {{ when }}<template v-if="date.place"> · <a :href="date.map_url" rel="noopener nofollow" target="_blank">{{ date.place }}</a></template>
      <template v-if="date.department_name"> · {{ date.department_name }}</template>
    </p>
    <template v-if="!short">
      <!-- eslint-disable-next-line vue/no-v-html -- made safe on the server (app/homepage/markdown.py) -->
      <div v-if="date.html" class="text" v-html="date.html" />
      <p v-if="date.contact || date.contact_text">
        {{ t("my.contactAsk") }}:
        <template v-if="date.contact">
          {{ date.contact.name }}
          <a v-if="date.contact.email" :href="`mailto:${date.contact.email}`">{{ date.contact.email }}</a>
          <a v-if="date.contact.phone" :href="`tel:${date.contact.phone}`">{{ date.contact.phone }}</a>
        </template>
        {{ date.contact_text }}
      </p>
      <div v-if="date.attachment_name" class="actions"><button type="button" :disabled="busy" @click="attachment">{{ t("my.attachment", [date.attachment_name]) }}</button></div>
      <ErrorNote :error="error" />
    </template>
  </article>
</template>

<style scoped>
.date {
  display: grid;
  gap: 4px;
  min-width: 0;
  overflow-wrap: anywhere;
}
h2,
h3,
p {
  margin: 0;
}
h2,
h3 {
  font-size: 1.05rem;
}
.only {
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--accent-soft);
  font-size: 0.8rem;
  font-weight: 400;
  white-space: nowrap;
}
.text :deep(p) {
  margin: 0 0 6px;
}
.text :deep(img) {
  max-width: 100%;
  height: auto;
}
</style>
