<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import BrandMark from "../../components/BrandMark.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";
import { applyLook, type ClubLook } from "../../theme";

interface Form {
  name: string;
  short_name: string;
  primary: string;
  accent: string;
}

const { t } = useI18n();
const MAX_LOGO_BYTES = 200 * 1024;
// The form is filled from the server when the page opens, never from a copy that may still be loading.
const loaded = ref<Form | null>(null);
const form = ref<Form | null>(null);
const logoUrl = ref("");
const newLogo = ref<string | null>(null); // a data URL to upload, "" to remove, null: unchanged
const { busy, error, done, run } = useAction();
// The logo as it will be after saving: the newly chosen one, none (removed) or the stored one.
const previewLogo = computed(() => (newLogo.value === null ? logoUrl.value : newLogo.value));

function fill(look: ClubLook): void {
  const values = { name: look.name, short_name: look.short_name, primary: look.primary, accent: look.accent };
  loaded.value = { ...values };
  form.value = { ...values };
  logoUrl.value = look.logo_url;
  newLogo.value = null;
}

onMounted(() => run(async () => fill(await api.get<ClubLook>("/public/club/look"))));

function pickLogo(event: Event): void {
  const file = (event.target as HTMLInputElement).files?.[0];
  error.value = null;
  if (!file) return;
  if (file.size > MAX_LOGO_BYTES) {
    error.value = { code: "logo_too_large", args: ["200 KB"] };
    return;
  }
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    newLogo.value = String(reader.result);
  });
  reader.readAsDataURL(file);
}

async function save(): Promise<void> {
  if (!form.value || !loaded.value) return;
  const body: Record<string, unknown> = changed(loaded.value, form.value);
  if (newLogo.value !== null) body.logo = newLogo.value;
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
      <button v-if="previewLogo" type="button" @click="newLogo = ''">
        {{ t("settings.look.removeLogo") }}
      </button>
    </div>
    <section class="preview stack" :aria-label="t('settings.look.preview')">
      <h3>{{ t("settings.look.preview") }}</h3>
      <div class="preview-bar" :style="{ borderBottomColor: form.primary }">
        <BrandMark :size="28" :primary="form.primary" :accent="form.accent" :logo="previewLogo" />
        <strong>{{ form.short_name || form.name || "Vereinsheim" }}</strong>
      </div>
      <div class="preview-icons">
        <BrandMark :size="64" :primary="form.primary" :accent="form.accent" :logo="previewLogo" />
        <BrandMark :size="32" :primary="form.primary" :accent="form.accent" :logo="previewLogo" />
        <BrandMark :size="16" :primary="form.primary" :accent="form.accent" :logo="previewLogo" />
      </div>
      <p class="muted">{{ t("settings.look.previewHint") }}</p>
    </section>
    <ErrorNote :error="error" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
    </div>
  </form>
  <ErrorNote v-else :error="error" />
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
  align-items: flex-end;
  gap: 16px;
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
