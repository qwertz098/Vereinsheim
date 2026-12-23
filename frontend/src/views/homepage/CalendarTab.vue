<script setup lang="ts">
// The calendar in the administration: dates of this and next year, edit, publish, members-only dates.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import EventForm from "../../components/homepage/EventForm.vue";
import PhotoPanel from "../../components/homepage/PhotoPanel.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { departmentChoices, loadStructure, setStatus } from "../../site/admin";
import { adminEditing } from "../../site/editing";
import { useEventEditing } from "../../site/eventEditing";
import { href, type EventDetail, type EventItem } from "../../site/types";
import { publicBase } from "../../theme";
import CopyLink from "../../components/CopyLink.vue";
import StatusBadge from "./StatusBadge.vue";

const { t, locale } = useI18n();
const route = useRoute();
const events = ref<EventItem[]>([]);
const showPast = ref(false);
const { error, busy, run } = useAction();
const today = todayIso();
const form = ref<InstanceType<typeof EventForm> | null>(null);
const { draft, item, show, open, close, save: saveEvent, addFiles, detach, refresh } = useEventEditing({
  load: (id) => api.get<EventDetail>(`/homepage/events/${id}`),
  save: (payload, was, publish) =>
    api.post<EventDetail>("/homepage/events", { ...payload, ...(was ? { id: was.id, updated_at: was.updated_at } : {}), publish }),
  attach: (id, file) => api.post<EventDetail>(`/homepage/events/${id}/attachments`, file),
  detach: (id, attachmentId) => api.del<EventDetail>(`/homepage/events/${id}/attachments/${attachmentId}`),
}, today);

const load = () =>
  run(async () => {
    events.value = (await api.get<{ items: EventItem[] }>("/homepage/events")).items;
  });

const save = (publish = false) =>
  run(async () => {
    try {
      await saveEvent(publish);
    } finally {
      events.value = (await api.get<{ items: EventItem[] }>("/homepage/events")).items; // saved, even if a file was refused
    }
  });
const unpublish = (e: EventItem) =>
  run(async () => {
    await setStatus("event", e, "draft");
    await open(e.id);
    await load();
  });
const remove = (e: EventItem) =>
  run(async () => {
    await api.del(`/homepage/events/${e.id}`);
    close();
    await load();
  });

onMounted(async () => {
  await run(loadStructure);
  await load();
  const wanted = Number(route.query.id);
  if (wanted) await run(() => open(wanted));
});
</script>

<template>
  <ErrorNote :error="error" />
  <div class="stack">
    <form v-if="draft" v-reveal="item?.id ?? 'new'" class="card stack" @submit.prevent="save()">
      <h2>{{ item ? item.title : t("homepage.events.new") }}</h2>
      <p v-if="item" class="muted">
        <StatusBadge :status="item.status" /> {{ t("homepage.by", [item.author_name]) }}
        <template v-if="item.review_note"> · {{ t("homepage.note") }}: {{ item.review_note }}</template>
      </p>
      <EventForm
        ref="form"
        v-model="draft"
        :editing="adminEditing"
        :departments="departmentChoices()"
        :attachments="item?.attachments ?? []"
        :file-url="(a) => `/api/v1/homepage/events/${item?.id}/attachments/${a.id}`"
        :busy="busy"
        no-department
        members-only
        @attach="(files) => run(() => addFiles(files))"
        @detach="(id) => run(() => detach(id))"
      />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button v-if="item?.status !== 'published'" type="button" :disabled="busy" @click="save(true)">{{ t("homepage.saveAndPublish") }}</button>
        <button v-else type="button" @click="unpublish(item)">{{ t("homepage.unpublish") }}</button>
        <a v-if="item?.status === 'published' && item.path" class="button" :href="href(item.path)" target="_blank" rel="noopener">{{ t("homepage.view") }}</a>
        <button type="button" @click="close()">{{ t("common.close") }}</button>
        <span v-if="item" class="spacer" />
        <DeleteButton :key="item.id" v-if="item" :label="t('common.delete')" :question="t('homepage.events.confirmDelete', [item.title])" :busy="busy" @confirm="remove(item)" />
      </div>
      <section v-if="item" class="stack">
        <h3>{{ t("homepage.tabs.photos") }}</h3>
        <p class="muted">{{ t("homepage.events.photosIntro") }}</p>
        <PhotoPanel :editing="adminEditing" :event-id="item.id" :photos="item.photos" @insert="form?.insert($event)" @changed="run(refresh)" />
      </section>
      <p v-else class="muted">{{ t("homepage.events.photosAfterSave") }}</p>
      <CopyLink v-if="item" :link="`${publicBase()}/p/${item.code}`" :intro="t('homepage.shortLink')" />
    </form>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("homepage.tabs.calendar") }}</h2>
        <label class="check"><input v-model="showPast" type="checkbox" /> {{ t("homepage.events.showPast") }}</label>
        <button type="button" class="primary" @click="show(null)">{{ t("homepage.events.new") }}</button>
      </div>
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("homepage.events.start") }}</th>
            <th>{{ t("homepage.events.title") }}</th>
            <th>{{ t("homepage.department") }}</th>
            <th>{{ t("homepage.statusLabel") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in events.filter((x) => showPast || (x.end_date ?? x.start_date) >= today)" :key="e.id">
            <td :data-label="t('homepage.events.start')" class="nowrap">{{ [formatDay(e.start_date, locale), e.start_time].filter(Boolean).join(" ") }}</td>
            <td class="wrap"><button type="button" class="link" @click="run(() => open(e.id))">{{ e.title }}</button><span v-if="e.members_only" class="muted"> · {{ t("homepage.events.membersOnlyShort") }}</span></td>
            <td :data-label="t('homepage.department')">{{ e.department_name || "–" }}</td>
            <td><StatusBadge :status="e.status" /></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!events.length" class="muted">{{ t("homepage.events.none") }}</p>
    </section>
  </div>
</template>
