<script setup lang="ts">
import { reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { applyLook, type ClubLook, look } from "../../theme";

const { t } = useI18n();
const form = reactive<ClubLook>({ ...look });
const error = ref<unknown>(null);
const saved = ref(false);
const busy = ref(false);
const MAX_LOGO_BYTES = 200 * 1024;

function pickLogo(event: Event): void {
  const file = (event.target as HTMLInputElement).files?.[0];
  error.value = null;
  if (!file) return;
  if (file.size > MAX_LOGO_BYTES) {
    error.value = { code: "logo_too_large", message: "", args: ["200 KB"] };
    return;
  }
  const reader = new FileReader();
  reader.addEventListener("load", () => {
    form.logo = String(reader.result);
  });
  reader.readAsDataURL(file);
}

async function save(): Promise<void> {
  busy.value = true;
  error.value = null;
  saved.value = false;
  try {
    applyLook(await api.patch<ClubLook>("/club/look", form));
    saved.value = true;
  } catch (err) {
    error.value = err;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <form class="card stack" @submit.prevent="save">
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
      <img v-if="form.logo" :src="form.logo" alt="" />
      <label class="button">
        {{ t("settings.look.chooseLogo") }}
        <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden @change="pickLogo" />
      </label>
      <button v-if="form.logo" type="button" @click="form.logo = ''">{{ t("settings.look.removeLogo") }}</button>
    </div>
    <ErrorNote :error="error" />
    <p v-if="saved" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
    </div>
  </form>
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
input[type="color"] {
  width: 64px;
  height: var(--field-h);
  padding: 2px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
}
</style>
