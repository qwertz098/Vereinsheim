<script setup lang="ts">
// Choose a picture (start picture, a page's picture) from the photos not in a post; upload more under Photos.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import type { Photo } from "../../site/types";
import ErrorNote from "../ErrorNote.vue";

const model = defineModel<number | null>({ required: true });
defineProps<{ label: string }>();
const { t } = useI18n();
const photos = ref<Photo[]>([]);
const error = ref<unknown>(null);
onMounted(async () => {
  try {
    photos.value = (await api.get<{ items: Photo[] }>("/homepage/photos", { loose: true })).items;
  } catch (err) {
    error.value = err;
  }
});
</script>

<template>
  <fieldset class="chooser">
    <legend>{{ label }}</legend>
    <ErrorNote :error="error" />
    <div class="row">
      <button type="button" class="none" :class="{ on: model === null }" @click="model = null">{{ t("homepage.photos.none") }}</button>
      <button v-for="p in photos" :key="p.id" type="button" :class="{ on: model === p.id }" :aria-pressed="model === p.id" :title="p.caption" @click="model = p.id">
        <img :src="p.thumb_url" :alt="p.caption" />
        <span v-if="!p.public" class="warn">{{ t("homepage.photos.notShown") }}</span>
      </button>
    </div>
    <p v-if="!photos.length" class="muted hint">{{ t("homepage.photos.noLoose") }}</p>
  </fieldset>
</template>

<style scoped>
.chooser {
  min-width: 0; /* a fieldset is as wide as its content otherwise (phones) */
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px;
}
legend {
  font-size: 0.85rem;
  color: var(--muted);
}
.row {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding-bottom: 4px;
}
.row button {
  position: relative;
  flex: none;
  padding: 0;
  width: 112px;
  height: 84px;
  overflow: hidden;
}
.row button.on {
  outline: 3px solid var(--accent);
  outline-offset: -3px;
}
.row img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.warn {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  font-size: 0.7rem;
  background: var(--warn);
  color: #fff;
}
.hint {
  font-size: 0.8rem;
  margin: 4px 0 0;
}
</style>
