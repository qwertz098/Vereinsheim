<script setup lang="ts">
// A link shown once (sign-up or cancellation link) with a button that copies it. With `invite`, a second button gives
// the text to send with it (the club's own text or the default in its address form, Settings › Texts), link put in.
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../api";
import { useAction } from "../composables";
import ErrorNote from "./ErrorNote.vue";

export interface Invite {
  code: "own_invite_join" | "own_invite_consent" | "own_invite_cancel" | "own_invite_password" | "own_invite_coach";
  first_name?: string;
  address?: string;
  valid_until?: string; // yyyy-mm-dd
  lang?: string; // the person's language; "" = the app's
}

const props = defineProps<{ link: string; intro: string; invite?: Invite }>();
const { t } = useI18n();
const copied = ref<"" | "link" | "text">("");
const text = ref("");
const { error, busy, run } = useAction();
watch(() => props.link, () => {
  copied.value = "";
  text.value = "";
});

async function write(value: string, what: "link" | "text"): Promise<void> {
  try {
    await navigator.clipboard.writeText(value);
    copied.value = what;
  } catch {
    copied.value = ""; // no clipboard (insecure context): the text can still be selected by hand
  }
}

async function copyText(): Promise<void> {
  if (!props.invite) return;
  const invite = props.invite;
  const out = await run(() => api.post<{ text: string }>("/club/texts/invite", { ...invite, link: props.link }));
  if (out) {
    text.value = out.text;
    await write(out.text, "text");
  }
}
</script>

<template>
  <div class="note ok">
    <p>{{ intro }}</p>
    <code class="link">{{ link }}</code>
    <div class="actions">
      <button type="button" @click="write(link, 'link')">{{ copied === "link" ? t("portal.copied") : t("portal.copy") }}</button>
      <button v-if="invite" type="button" :disabled="busy" @click="copyText">{{ copied === "text" ? t("portal.copied") : t("portal.copyInvite") }}</button>
    </div>
    <ErrorNote :error="error" />
    <pre v-if="text" class="invite own-text">{{ text }}</pre>
  </div>
</template>

<style scoped>
code.link {
  display: block;
  word-break: break-all;
  user-select: all;
}
pre.invite {
  font-family: inherit;
  user-select: all;
  overflow-wrap: anywhere;
  margin: 8px 0 0;
}
</style>
