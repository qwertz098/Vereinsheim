<script setup lang="ts">
// The website's own touch: layout, fonts, start picture, description, and own CSS for advanced users.
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import PhotoChooser from "../../components/homepage/PhotoChooser.vue";
import { useAction } from "../../composables";
import { FONT_FAMILY, FONTS, loadFont } from "../../site/fonts";

interface Design {
  layout: "classic" | "magazine" | "compact";
  heading_font: string;
  body_font: string;
  hero_photo_id: number | null;
  hero_title: string;
  hero_text: string;
  description: string;
  custom_css: string;
}

const { t } = useI18n();
const design = ref<Design | null>(null);
const { error, busy, run } = useAction();
const saved = ref(false);
const LAYOUTS = ["classic", "magazine", "compact"] as const;

onMounted(() => run(async () => (design.value = await api.get<Design>("/homepage/design"))));
// the samples show each font in itself
watch(design, (d) => d && FONTS.forEach((f) => void loadFont(f)), { once: true });

const save = () =>
  run(async () => {
    saved.value = false;
    if (design.value) design.value = await api.patch<Design>("/homepage/design", design.value);
    saved.value = true;
  });
</script>

<template>
  <ErrorNote :error="error" />
  <form v-if="design" class="stack" @submit.prevent="save">
    <section class="card stack">
      <h2>{{ t("homepage.design.layout") }}</h2>
      <div class="layouts">
        <label v-for="l in LAYOUTS" :key="l" class="layout" :class="{ on: design.layout === l }">
          <input v-model="design.layout" type="radio" name="layout" :value="l" />
          <span class="sketch" :class="l" aria-hidden="true"><i /><b /><b /><b /></span>
          <strong>{{ t(`homepage.design.layouts.${l}`) }}</strong>
          <span class="muted">{{ t(`homepage.design.layoutText.${l}`) }}</span>
        </label>
      </div>
      <p class="muted">{{ t("homepage.design.colours") }} <RouterLink :to="{ name: 'settings', params: { tab: 'look' } }">{{ t("settings.tabs.look") }}</RouterLink></p>
    </section>
    <section class="card stack">
      <h2>{{ t("homepage.design.fonts") }}</h2>
      <div class="fields">
        <label v-for="which in ['heading_font', 'body_font'] as const" :key="which" class="field">
          <span>{{ t(`homepage.design.${which}`) }}</span>
          <select v-model="design[which]">
            <option v-for="f in FONTS" :key="f" :value="f">{{ t(`homepage.design.fontNames.${f}`) }}</option>
          </select>
          <span class="sample" :style="{ fontFamily: FONT_FAMILY[design[which] as keyof typeof FONT_FAMILY] }">{{ t("homepage.design.sample") }}</span>
        </label>
      </div>
    </section>
    <section class="card stack">
      <h2>{{ t("homepage.design.hero") }}</h2>
      <PhotoChooser v-model="design.hero_photo_id" :label="t('homepage.design.heroPhoto')" />
      <label class="field"><span>{{ t("homepage.design.heroTitle") }}</span><input v-model="design.hero_title" maxlength="120" :placeholder="t('homepage.design.heroTitleHint')" /></label>
      <label class="field"><span>{{ t("homepage.design.heroText") }}</span><input v-model="design.hero_text" maxlength="400" /></label>
      <label class="field"><span>{{ t("homepage.design.description") }}</span><input v-model="design.description" maxlength="300" :placeholder="t('homepage.design.descriptionHint')" /></label>
    </section>
    <details class="card">
      <summary>{{ t("homepage.design.css") }}</summary>
      <div class="stack css">
        <p class="muted">{{ t("homepage.design.cssIntro") }}</p>
        <textarea v-model="design.custom_css" rows="12" maxlength="20000" spellcheck="false" :aria-label="t('homepage.design.css')" placeholder=".hero h1 { letter-spacing: 0.02em; }" />
      </div>
    </details>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <a class="button" href="/" target="_blank" rel="noopener">{{ t("homepage.open") }}</a>
      <span v-if="saved && !error" class="muted">{{ t("common.saved") }}</span>
    </div>
  </form>
</template>

<style scoped>
.layouts {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
.layout {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  cursor: pointer;
}
.layout.on {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.layout input {
  position: absolute;
  opacity: 0;
}
.layout:focus-within {
  outline: 2px solid var(--accent-text);
}
.sketch {
  display: grid;
  gap: 4px;
  grid-template-columns: 1fr 1fr 1fr;
  height: 72px;
}
.sketch i {
  grid-column: 1 / -1;
  background: var(--panel2);
  border-bottom: 3px solid var(--accent);
}
.sketch b {
  background: var(--accent-soft);
}
.sketch.magazine i {
  background: var(--accent);
  height: 40px;
}
.sketch.compact {
  grid-template-columns: 1fr;
  padding: 0 30%;
}
.sketch.compact b {
  height: 6px;
}
.sample {
  font-size: 1.2rem;
  color: var(--fg);
}
summary {
  cursor: pointer;
  font-weight: 600;
}
.css {
  margin-top: 10px;
}
textarea {
  font-family: ui-monospace, "JetBrains Mono", monospace;
  font-size: 0.85rem;
}
</style>
