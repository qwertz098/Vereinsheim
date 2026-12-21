<script setup lang="ts">
// Settings › Letterhead: one letterhead for every PDF (logo position, the club's address, the DIN 5008 address field
// for window envelopes, up to three footer columns, page numbers, the club's colour), how receipt numbers are shown,
// and a sample letter as PDF.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, fetchFile, saveFile } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { changed, useAction } from "../../composables";

interface Form {
  logo_position: "right" | "left" | "none";
  sender: string;
  sender_line: string;
  window: "" | "a" | "b";
  footer: string[];
  page_numbers: boolean;
  colour: boolean;
  cash_format: string;
  petty_format: string;
  digits: number;
}
interface Out extends Form {
  sender_default: string;
  sender_line_default: string;
  cash_example: string;
  petty_example: string;
}

const { t } = useI18n();
const loaded = ref<Form | null>(null);
const form = ref<Form | null>(null);
const info = ref<Out | null>(null);
const loading = useAction();
const { busy, error, done, run } = useAction();
const pdf = useAction();

function fill(out: Out): void {
  info.value = out;
  const values: Form = {
    logo_position: out.logo_position, sender: out.sender, sender_line: out.sender_line, window: out.window,
    footer: [0, 1, 2].map((i) => out.footer[i] ?? ""), page_numbers: out.page_numbers, colour: out.colour,
    cash_format: out.cash_format, petty_format: out.petty_format, digits: out.digits,
  };
  loaded.value = structuredClone(values);
  form.value = structuredClone(values);
}

onMounted(() => loading.run(async () => fill(await api.get<Out>("/club/letterhead"))));

async function save(): Promise<void> {
  if (!form.value || !loaded.value) return;
  const body = changed(loaded.value, form.value);
  const out = await run(() => api.patch<Out>("/club/letterhead", body));
  if (out) fill(out);
}

async function preview(): Promise<void> {
  const file = await pdf.run(() => fetchFile("/club/letterhead/preview"));
  if (file) saveFile(file);
}
</script>

<template>
  <form v-if="form && info" class="stack" @submit.prevent="save">
    <section class="card stack" aria-labelledby="lh-head">
      <h2 id="lh-head">{{ t("settings.letterhead.headTitle") }}</h2>
      <p class="muted">{{ t("settings.letterhead.intro") }}</p>
      <div class="fields">
        <label class="field">
          <span>{{ t("settings.letterhead.logo") }}</span>
          <select v-model="form.logo_position">
            <option v-for="p in ['right', 'left', 'none']" :key="p" :value="p">{{ t(`settings.letterhead.logoAt.${p}`) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("settings.letterhead.window") }}</span>
          <select v-model="form.window">
            <option v-for="w in ['', 'b', 'a']" :key="w" :value="w">{{ t(`settings.letterhead.windowAt.${w || "off"}`) }}</option>
          </select>
        </label>
      </div>
      <label class="field wide">
        <span>{{ t("settings.letterhead.sender") }}</span>
        <textarea v-model="form.sender" rows="4" maxlength="700" :placeholder="info.sender_default" />
      </label>
      <p class="muted small">{{ t("settings.letterhead.senderHint") }}</p>
      <label v-if="form.window" class="field wide">
        <span>{{ t("settings.letterhead.senderLine") }}</span>
        <input v-model="form.sender_line" maxlength="90" :placeholder="info.sender_line_default" />
      </label>
      <label class="check"><input v-model="form.page_numbers" type="checkbox" /> {{ t("settings.letterhead.pageNumbers") }}</label>
      <label class="check"><input v-model="form.colour" type="checkbox" /> {{ t("settings.letterhead.colour") }}</label>
    </section>

    <section class="card stack" aria-labelledby="lh-footer">
      <h2 id="lh-footer">{{ t("settings.letterhead.footerTitle") }}</h2>
      <p class="muted">{{ t("settings.letterhead.footerIntro") }}</p>
      <div class="columns">
        <label v-for="i in [0, 1, 2]" :key="i" class="field">
          <span>{{ t("settings.letterhead.column", [i + 1]) }}</span>
          <textarea v-model="form.footer[i]" rows="4" maxlength="300" :placeholder="t(`settings.letterhead.columnExample.${i}`)" />
        </label>
      </div>
    </section>

    <section class="card stack" aria-labelledby="lh-receipts">
      <h2 id="lh-receipts">{{ t("settings.letterhead.receiptsTitle") }}</h2>
      <p class="muted">{{ t("settings.letterhead.receiptsIntro") }}</p>
      <div class="fields">
        <label class="field">
          <span>{{ t("settings.letterhead.cashFormat") }}</span>
          <input v-model="form.cash_format" required maxlength="40" />
        </label>
        <label class="field">
          <span>{{ t("settings.letterhead.pettyFormat") }}</span>
          <input v-model="form.petty_format" required maxlength="40" />
        </label>
        <label class="field">
          <span>{{ t("settings.letterhead.digits") }}</span>
          <input v-model.number="form.digits" type="number" min="0" max="8" />
        </label>
      </div>
      <p class="muted small">{{ t("settings.letterhead.examples", [info.cash_example, info.petty_example]) }}</p>
    </section>

    <ErrorNote :error="error || pdf.error.value" />
    <p v-if="done" class="note ok">{{ t("common.saved") }}</p>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" :disabled="pdf.busy.value" @click="preview">{{ t("settings.letterhead.preview") }}</button>
    </div>
    <p class="muted small">{{ t("settings.letterhead.previewHint") }}</p>
  </form>
  <ErrorNote v-else :error="loading.error.value" />
</template>

<style scoped>
.wide {
  flex: 1 1 320px;
}
textarea {
  width: 100%;
  resize: vertical;
}
.columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 10px;
}
</style>
