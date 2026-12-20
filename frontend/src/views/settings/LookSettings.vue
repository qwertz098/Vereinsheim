<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import { isDefaultLook, markPng, prepareLogo } from "../../brand";
import BrandMark from "../../components/BrandMark.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import { applyLook, type ClubLook, shownName } from "../../theme";

interface Form {
  name: string;
  short_name: string;
  primary: string;
  accent: string;
}

const { t } = useI18n();
// The form is filled from the server when the page opens, never from a copy that may still be loading.
const loaded = ref<Form | null>(null);
const form = ref<Form | null>(null);
const logoUrl = ref("");
const iconUrl = ref("");
const newLogo = ref<string | null>(null); // a data URL to upload, "" to remove, null: unchanged
const newIcon = ref(""); // the square icon drawn from newLogo
const loading = useAction(); // opening the page: its errors, never "Saved"
const { busy, error, done, run } = useAction();
// The logo as it will be after saving: the newly chosen one, none (removed) or the stored one.
const previewLogo = computed(() => (newLogo.value === null ? logoUrl.value : newLogo.value));
// The square icon as it will be: drawn from the new logo, the stored one, or (null) the mark in the form's colours.
const previewIcon = computed(() => {
  if (newLogo.value !== null) return newLogo.value ? newIcon.value || newLogo.value : null;
  return logoUrl.value ? iconUrl.value || logoUrl.value : null;
});
const shows = computed(() => {
  if (newLogo.value === "") return "removed";
  if (newLogo.value) return "new";
  return logoUrl.value ? "stored" : "mark";
});

function fill(look: ClubLook): void {
  const values = { name: look.name, short_name: look.short_name, primary: look.primary, accent: look.accent };
  loaded.value = { ...values };
  form.value = { ...values };
  logoUrl.value = look.logo_url;
  iconUrl.value = look.icon_url;
  newLogo.value = null;
  newIcon.value = "";
}

onMounted(() => loading.run(async () => fill(await api.get<ClubLook>("/public/club/look"))));

async function pickLogo(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = ""; // the same file can be chosen again
  error.value = null;
  done.value = false;
  if (!file) return;
  try {
    const prepared = await prepareLogo(file);
    newLogo.value = prepared.logo;
    newIcon.value = prepared.icon;
  } catch (err) {
    error.value = err;
  }
}

function removeLogo(): void {
  newLogo.value = "";
  newIcon.value = "";
}

async function save(): Promise<void> {
  if (!form.value || !loaded.value) return;
  const f = form.value;
  const body: Record<string, unknown> = changed(loaded.value, f);
  if (newLogo.value !== null) {
    body.logo = newLogo.value;
    body.icon = newLogo.value ? newIcon.value : "";
  }
  const coloursChanged = "primary" in body || "accent" in body;
  if (!previewLogo.value && (coloursChanged || newLogo.value === "")) {
    // without a logo the home-screen icon is the mark in the club's colours, stored so iOS gets it from the server
    const plain = isDefaultLook({ primary: f.primary, accent: f.accent, logo_url: "" });
    body.icon = plain ? "" : ((await markPng(f.primary, f.accent, 512).catch(() => null)) ?? "");
  }
  await run(async () => {
    const look = await api.patch<ClubLook>("/club/look", body);
    applyLook(look);
    fill(look);
  });
}
</script>

<template>
  <form v-if="form" class="card stack" @submit.prevent="save">
    <p class="muted">{{ t("settings.look.intro") }}</p>
    <div class="fields">
      <label class="field">
        <span>{{ t("settings.look.name") }}</span>
        <input v-model="form.name" required maxlength="120" />
      </label>
      <label class="field">
        <span>{{ t("settings.look.shortName") }}</span>
        <input v-model="form.short_name" maxlength="40" />
      </label>
      <label class="field">
        <span>{{ t("settings.look.primary") }}</span>
        <input v-model="form.primary" type="color" />
      </label>
      <label class="field">
        <span>{{ t("settings.look.accent") }}</span>
        <input v-model="form.accent" type="color" />
      </label>
    </div>
    <div class="logo-row">
      <img v-if="previewLogo" :src="previewLogo" alt="" />
      <label class="button">
        {{ t("settings.look.chooseLogo") }}
        <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden @change="pickLogo" />
      </label>
      <button v-if="previewLogo" type="button" @click="removeLogo">
        {{ t("settings.look.removeLogo") }}
      </button>
    </div>
    <section class="preview stack" aria-labelledby="look-preview">
      <h3 id="look-preview">{{ t("settings.look.preview") }}</h3>
      <p class="muted">{{ t(`settings.look.shows.${shows}`) }}</p>
      <div class="preview-bar" :style="{ borderBottomColor: form.primary }">
        <BrandMark :size="28" :primary="form.primary" :accent="form.accent" :logo="previewLogo" />
        <strong>{{ shownName(form) }}</strong>
      </div>
      <div class="preview-icons" role="group" :aria-label="t('settings.look.icons')">
        <template v-for="size in [64, 32, 16]" :key="size">
          <img v-if="previewIcon" :src="previewIcon" alt="" class="square" :width="size" :height="size" />
          <BrandMark v-else :size="size" :primary="form.primary" :accent="form.accent" logo="" />
        </template>
      </div>
      <p class="muted">{{ t("settings.look.previewHint") }}</p>
    </section>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
    </div>
  </form>
  <ErrorNote v-else :error="loading.error.value" />
</template>

<style scoped>
.logo-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.logo-row img {
  height: 48px;
  max-width: min(240px, 60vw);
  object-fit: contain;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 4px;
  background: #fff;
}
.preview h3 {
  margin: 0;
  font-size: 1rem;
}
.preview-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-bottom-width: 3px;
  border-radius: var(--radius);
}
.preview-icons {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 16px;
}
.square {
  flex: none;
  object-fit: contain;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 4px;
}
input[type="color"] {
  width: 64px;
  height: var(--field-h);
  padding: 2px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
}
</style>
