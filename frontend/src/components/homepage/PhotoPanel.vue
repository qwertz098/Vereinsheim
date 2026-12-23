<script setup lang="ts">
// Photos of a post, of a date (or loose ones): upload, the people on each photo, and whether it is shown. The app says at once
// who on a photo has not agreed to photos on the website, and whether published content uses it.
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { useAction } from "../../composables";
import { type Editing, photoMarkdown, type PhotoOwner } from "../../site/editing";
import { photoForUpload } from "../../site/resize";
import type { GroupChoice, Photo, PhotoChange } from "../../site/types";
import DeleteButton from "../DeleteButton.vue";
import ErrorNote from "../ErrorNote.vue";
import TagField, { type TagEntry } from "./TagField.vue";

const props = defineProps<{ editing: Editing; postId?: number | null; eventId?: number | null; photos: Photo[]; coverId?: number | null; chooseLabel?: string }>();
const emit = defineEmits<{ changed: [photos: Photo[]]; insert: [text: string]; cover: [id: number]; choose: [photo: Photo] }>();
const { t } = useI18n();
const owner = computed<PhotoOwner>(() => (props.postId ? { post_id: props.postId } : props.eventId ? { event_id: props.eventId } : null));
const { error, busy, run } = useAction();
const list = ref<Photo[]>([...props.photos]);
const thumbs = reactive<Record<number, string>>({});
const progress = ref("");
const captions = reactive<Record<number, string>>({});
const groups = ref<GroupChoice[]>([]);
const big = ref<{ src: string; caption: string } | null>(null);
// tags given before uploading: every new photo gets them
const preset = reactive<{ tags: TagEntry[]; groups: number[]; nobody: boolean }>({ tags: [], groups: [], nobody: false });

onMounted(async () => {
  groups.value = await props.editing.groups().catch(() => []);
});

watch(
  () => props.photos,
  (photos) => {
    list.value = [...photos];
    for (const p of photos) {
      captions[p.id] = p.caption;
      if (!thumbs[p.id]) void props.editing.picture(p, "thumb").then((url) => (thumbs[p.id] = url));
    }
  },
  { immediate: true },
);

function replace(photo: Photo): void {
  list.value = list.value.map((p) => (p.id === photo.id ? photo : p));
  captions[photo.id] = photo.caption;
  emit("changed", list.value);
}

const upload = (files: FileList | null) =>
  run(async () => {
    const chosen = [...(files ?? [])];
    for (const [i, file] of chosen.entries()) {
      progress.value = t("homepage.photos.uploading", [i + 1, chosen.length]);
      const large = await photoForUpload(file);
      const photo = await props.editing.uploadPhoto(owner.value, large, {
        caption: "",
        no_people: preset.nobody,
        member_ids: preset.tags.map((x) => x.member_id).filter((x): x is number => x !== null),
        group_ids: preset.groups,
      });
      list.value = [photo, ...list.value];
      thumbs[photo.id] = await props.editing.picture(photo, "thumb");
      // a date shows its photos only in its text, so they go there at once
      if (props.eventId) emit("insert", photoMarkdown(photo.caption, photo.id));
    }
    progress.value = "";
    emit("changed", list.value);
  }).finally(() => (progress.value = ""));

const change = (photo: Photo, update: PhotoChange) => run(async () => replace(await props.editing.updatePhoto(photo.id, update)));
const tagged = (photo: Photo) => photo.tags.map((x) => x.member_id).filter((x): x is number => x !== null);
const entries = (photo: Photo): TagEntry[] => photo.tags.map((x) => ({ key: String(x.id), member_id: x.member_id, name: x.name }));
const remove = (photo: Photo) =>
  run(async () => {
    await props.editing.deletePhoto(photo.id);
    list.value = list.value.filter((p) => p.id !== photo.id);
    emit("changed", list.value);
  });
// the people of one photo on every photo of the post (a team photo series)
const tagAll = (source: Photo) =>
  run(async () => {
    for (const photo of list.value) {
      if (photo.id === source.id) continue;
      replace(await props.editing.updatePhoto(photo.id, { member_ids: [...new Set([...tagged(photo), ...tagged(source)])] }));
    }
  });

async function enlarge(photo: Photo): Promise<void> {
  big.value = { src: await props.editing.picture(photo, "large"), caption: photo.caption };
}

const presetTagged = computed(() => preset.tags.map((x) => x.member_id).filter((x): x is number => x !== null));
</script>

<template>
  <div class="photos stack">
    <div class="upload-box stack">
      <TagField
        :tags="preset.tags"
        :editing="editing"
        :groups="groups"
        :label="t('homepage.photos.presetWho')"
        @add="(id, name) => !presetTagged.includes(id) && preset.tags.push({ key: `m${id}`, member_id: id, name })"
        @group="(id) => preset.groups.push(id)"
        @remove="(id) => (preset.tags = preset.tags.filter((x) => x.member_id !== id))"
      />
      <p v-if="preset.groups.length" class="muted small">{{ t("homepage.photos.presetGroups", [groups.filter((g) => preset.groups.includes(g.id)).map((g) => g.title).join(", ")]) }}</p>
      <label class="check"><input v-model="preset.nobody" type="checkbox" /> {{ t("homepage.photos.noPeople") }}</label>
      <label class="button upload">
        <input type="file" accept="image/jpeg,image/png,image/webp,image/gif,image/heic,image/heif" multiple class="sr-only" :disabled="busy" @change="upload(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
        {{ t("homepage.photos.add") }}
      </label>
      <p class="muted small">{{ t("homepage.photos.hint") }}</p>
    </div>
    <p v-if="progress" class="note">{{ progress }}</p>
    <ErrorNote :error="error" />
    <div v-for="photo in list" :key="photo.id" class="photo">
      <button type="button" class="thumb-button" :title="t('homepage.photos.enlarge')" @click="enlarge(photo)">
        <img v-if="thumbs[photo.id]" :src="thumbs[photo.id]" :alt="photo.caption" class="thumb" />
        <span v-else class="thumb placeholder" />
      </button>
      <div class="info stack">
        <p v-if="photo.public" class="small ok">{{ t("homepage.photos.public") }}</p>
        <p v-else-if="photo.members" class="small ok">{{ t("homepage.photos.members") }}</p>
        <p v-else-if="photo.untagged" class="small warn">{{ t("homepage.photos.untagged") }}</p>
        <p v-else-if="!photo.allowed" class="small warn">
          {{ t("homepage.photos.blocked") }}
          <span v-for="(b, i) in photo.blockers" :key="i" class="blocker">{{ b.name || t("homepage.photos.unknownPerson") }} ({{ t(`homepage.consent.${b.state}`) }})</span>
        </p>
        <p v-else class="small muted">{{ t("homepage.photos.notUsed") }}</p>
        <label class="field">
          <span>{{ t("homepage.photos.caption") }}</span>
          <input v-model="captions[photo.id]" maxlength="300" @change="change(photo, { caption: captions[photo.id] ?? '' })" />
        </label>
        <label class="check">
          <input type="checkbox" :checked="photo.no_people" @change="change(photo, { no_people: ($event.target as HTMLInputElement).checked })" />
          {{ t("homepage.photos.noPeople") }}
        </label>
        <TagField
          :tags="entries(photo)"
          :editing="editing"
          :groups="groups"
          :label="t('homepage.photos.whoIsOn')"
          @add="(id) => change(photo, { member_ids: [...tagged(photo), id] })"
          @group="(id) => change(photo, { member_ids: tagged(photo), group_ids: [id] })"
          @remove="(id) => (id === null ? change(photo, { drop_unknown: true }) : change(photo, { member_ids: tagged(photo).filter((x) => x !== id) }))"
        />
        <div class="actions">
          <button type="button" @click="emit('insert', photoMarkdown(photo.caption, photo.id))">{{ t("homepage.photos.insert") }}</button>
          <button v-if="postId" type="button" :disabled="coverId === photo.id" @click="emit('cover', photo.id)">{{ coverId === photo.id ? t("homepage.photos.isCover") : t("homepage.photos.makeCover") }}</button>
          <button v-if="owner && list.length > 1 && photo.tags.length" type="button" @click="tagAll(photo)">{{ t("homepage.photos.tagAll") }}</button>
          <button v-if="chooseLabel" type="button" @click="emit('choose', photo)">{{ chooseLabel }}</button>
          <DeleteButton :label="t('common.delete')" :question="t('homepage.photos.confirmDelete')" :busy="busy" @confirm="remove(photo)" />
        </div>
      </div>
    </div>
    <div v-if="big" class="viewer" role="dialog" :aria-label="big.caption || t('homepage.photos.enlarge')" @click.self="big = null" @keydown.esc="big = null">
      <img :src="big.src" :alt="big.caption" />
      <button type="button" @click="big = null">{{ t("common.close") }}</button>
    </div>
  </div>
</template>

<style scoped>
.upload-box {
  border: 1px dashed var(--line);
  border-radius: var(--radius);
  padding: 10px;
}
.upload {
  width: fit-content;
}
p {
  margin: 0;
}
.photo {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  padding: 12px 0;
  border-top: 1px solid var(--line);
}
.thumb-button {
  padding: 0;
  border: 0;
  min-height: 0;
  background: none;
  align-self: flex-start;
}
.thumb {
  display: block;
  width: 160px;
  height: 120px;
  object-fit: cover;
  border-radius: var(--radius);
  background: var(--panel2);
}
.info {
  flex: 1;
  min-width: 220px;
}
.blocker {
  display: inline-block;
  margin-left: 6px;
}
.actions button {
  white-space: normal;
}
.viewer {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgba(0, 0, 0, 0.88);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 12px;
}
.viewer img {
  max-width: 100%;
  max-height: 85vh;
}
</style>
