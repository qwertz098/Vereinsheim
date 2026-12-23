<script setup lang="ts">
// Photos not in a post (start picture, pictures of pages) and every photo that cannot be shown, with the reason.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PhotoPanel from "../../components/homepage/PhotoPanel.vue";
import { useAction } from "../../composables";
import { can } from "../../session";
import { adminEditing } from "../../site/editing";
import type { Photo } from "../../site/types";

interface Topics {
  photos_topic: string | null;
  contact_topic: string | null;
  photos_ok: boolean;
  contact_ok: boolean;
  choices: { topic: string; title: string }[];
}

const { t } = useI18n();
const topics = ref<Topics | null>(null);
const loose = ref<Photo[]>([]);
const blocked = ref<Photo[]>([]);
const { error, run } = useAction();

const load = () =>
  run(async () => {
    const [a, b, c] = await Promise.all([
      api.get<{ items: Photo[] }>("/homepage/photos", { loose: true }),
      api.get<{ items: Photo[] }>("/homepage/photos", { blocked: true }),
      api.get<Topics>("/homepage/topics"),
    ]);
    topics.value = c;
    loose.value = a.items;
    blocked.value = b.items.filter((p) => p.post_id !== null || p.event_id !== null);
  });

const setTopic = (field: "photos_topic" | "contact_topic", value: string) =>
  run(async () => {
    topics.value = await api.patch<Topics>("/homepage/topics", { [field]: value || null });
    await load();
  });
const fromTemplate = (which: "photos" | "contact") =>
  run(async () => {
    topics.value = await api.post<Topics>("/homepage/topics/from-template", { which });
    await load();
  });

async function copy(text: string): Promise<void> {
  await navigator.clipboard.writeText(text).catch(() => undefined);
}

onMounted(load);
</script>

<template>
  <ErrorNote :error="error" />
  <div class="stack">
    <section v-if="topics" class="card stack">
      <h2>{{ t("homepage.topics.title") }}</h2>
      <p class="muted">{{ t("homepage.topics.intro") }}</p>
      <div v-for="which in ['photos', 'contact'] as const" :key="which" class="topic">
        <label class="field narrow">
          <span>{{ t(`homepage.topics.${which}`) }}</span>
          <select :value="topics[`${which}_topic`] ?? ''" :disabled="!can('members')" @change="setTopic(`${which}_topic`, ($event.target as HTMLSelectElement).value)">
            <option value="">{{ t("homepage.topics.none") }}</option>
            <option v-for="c in topics.choices" :key="c.topic" :value="c.topic">{{ c.title }}</option>
          </select>
        </label>
        <p v-if="!topics[`${which}_ok`]" class="note">
          {{ t(`homepage.topics.${which}Missing`) }}
          <button v-if="can('members')" type="button" @click="fromTemplate(which)">{{ t("homepage.topics.fromTemplate") }}</button>
          <span v-else>{{ t("homepage.topics.askBoard") }}</span>
        </p>
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("homepage.photos.loose") }}</h2>
      <p class="muted">{{ t("homepage.photos.looseIntro") }}</p>
      <PhotoPanel :editing="adminEditing" :post-id="null" :photos="loose" @insert="copy" @changed="load" />
    </section>
    <section class="card stack">
      <h2>{{ t("homepage.photos.blockedTitle") }}</h2>
      <p class="muted">{{ t("homepage.photos.blockedIntro") }}</p>
      <p v-if="!blocked.length" class="muted">{{ t("homepage.photos.noneBlocked") }}</p>
      <PhotoPanel v-else :editing="adminEditing" :post-id="null" :photos="blocked" @insert="copy" @changed="load" />
    </section>
  </div>
</template>
