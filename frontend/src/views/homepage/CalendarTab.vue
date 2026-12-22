<script setup lang="ts">
// The calendar in the administration: dates of this and next year, edit, publish, members-only dates.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import EventForm from "../../components/homepage/EventForm.vue";
import { useAction, vReveal } from "../../composables";
import { formatDay, todayIso } from "../../dates";
import { departmentChoices, loadStructure, setStatus } from "../../site/admin";
import { eventDraft, eventPayload, type EventDraft } from "../../site/drafts";
import { adminEditing } from "../../site/editing";
import { href, type EventItem } from "../../site/types";
import { publicBase } from "../../theme";
import CopyLink from "../../components/CopyLink.vue";
import StatusBadge from "./StatusBadge.vue";

const { t, locale } = useI18n();
const route = useRoute();
const events = ref<EventItem[]>([]);
const editing = ref<{ id: number | null; draft: EventDraft; item: EventItem | null } | null>(null);
const showPast = ref(false);
const { error, busy, run } = useAction();
const today = todayIso();

const load = () =>
  run(async () => {
    events.value = (await api.get<{ items: EventItem[] }>("/homepage/events")).items;
  });

function edit(e: EventItem | null): void {
  editing.value = { id: e?.id ?? null, draft: eventDraft(e, today), item: e };
}

const save = (publish = false) =>
  run(async () => {
    const e = editing.value;
    if (!e) return;
    const saved = await api.post<EventItem>("/homepage/events", {
      ...eventPayload(e.draft),
      ...(e.item ? { id: e.item.id, updated_at: e.item.updated_at } : {}),
      publish,
    });
    await load();
    edit(saved);
  });
const unpublish = (e: EventItem) =>
  run(async () => {
    await setStatus("event", e, "draft");
    await load();
    edit(events.value.find((x) => x.id === e.id) ?? null);
  });
const remove = (e: EventItem) =>
  run(async () => {
    await api.del(`/homepage/events/${e.id}`);
    editing.value = null;
    await load();
  });

onMounted(async () => {
  await run(loadStructure);
  await load();
  const wanted = Number(route.query.id);
  if (wanted) edit(events.value.find((e) => e.id === wanted) ?? null);
});
</script>

<template>
  <ErrorNote :error="error" />
  <div class="stack">
    <form v-if="editing" v-reveal="editing" class="card stack" @submit.prevent="save()">
      <h2>{{ editing.item ? editing.item.title : t("homepage.events.new") }}</h2>
      <p v-if="editing.item" class="muted">
        <StatusBadge :status="editing.item.status" /> {{ t("homepage.by", [editing.item.author_name]) }}
        <template v-if="editing.item.review_note"> · {{ t("homepage.note") }}: {{ editing.item.review_note }}</template>
      </p>
      <EventForm v-model="editing.draft" :editing="adminEditing" :departments="departmentChoices()" no-department members-only />
      <div class="actions">
        <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
        <button v-if="editing.item?.status !== 'published'" type="button" :disabled="busy" @click="save(true)">{{ t("homepage.saveAndPublish") }}</button>
        <button v-else type="button" @click="unpublish(editing.item)">{{ t("homepage.unpublish") }}</button>
        <a v-if="editing.item?.attachment_name" class="button" :href="`/api/v1/homepage/events/${editing.item.id}/attachment`">{{ editing.item.attachment_name }}</a>
        <a v-if="editing.item?.status === 'published' && editing.item.path" class="button" :href="href(editing.item.path)" target="_blank" rel="noopener">{{ t("homepage.view") }}</a>
        <button type="button" @click="editing = null">{{ t("common.close") }}</button>
        <span v-if="editing.item" class="spacer" />
        <DeleteButton :key="editing.item.id" v-if="editing.item" :label="t('common.delete')" :question="t('homepage.events.confirmDelete', [editing.item.title])" :busy="busy" @confirm="remove(editing.item)" />
      </div>
      <CopyLink v-if="editing.item" :link="`${publicBase()}/p/${editing.item.code}`" :intro="t('homepage.shortLink')" />
    </form>
    <section class="card stack">
      <div class="head">
        <h2>{{ t("homepage.tabs.calendar") }}</h2>
        <label class="check"><input v-model="showPast" type="checkbox" /> {{ t("homepage.events.showPast") }}</label>
        <button type="button" class="primary" @click="edit(null)">{{ t("homepage.events.new") }}</button>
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
            <td class="wrap"><button type="button" class="link" @click="edit(e)">{{ e.title }}</button><span v-if="e.members_only" class="muted"> · {{ t("homepage.events.membersOnlyShort") }}</span></td>
            <td :data-label="t('homepage.department')">{{ e.department_name || "–" }}</td>
            <td><StatusBadge :status="e.status" /></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!events.length" class="muted">{{ t("homepage.events.none") }}</p>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  align-items: center;
}
.head h2 {
  flex: 1;
  margin: 0;
}
.wrap {
  overflow-wrap: anywhere;
  hyphens: auto;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  min-height: 0;
  color: var(--accent-text);
  white-space: normal;
  text-align: left;
}
</style>
