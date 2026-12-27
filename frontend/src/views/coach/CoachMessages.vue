<script setup lang="ts">
// Messages to the coach's own groups through the club's outbox: today's members and their contacts, only by the
// ways each agreed to, information messages not to who opted out. The coach sees names, not addresses; WhatsApp
// without the club's own number opens on the coach's phone, one link per recipient, and only for members who agreed
// to the address book's consent (the others are not reached). Coaches send information; club duty and messages of
// helpers only where the club allows them (start.message_groups, start.message_duty).
import { reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import { useAction } from "../../composables";
import type { CoachAuth, CoachStart } from "./types";

interface Recipient {
  name: string;
  about: string[];
  email: boolean;
  whatsapp: boolean;
  missing: string[];
}
interface Preview {
  people: Recipient[];
  email_count: number;
  whatsapp_count: number;
  unreachable: number;
  whatsapp_mode: string;
  warnings: string[];
  blocking: string[];
  left_today: number;
  duty: boolean;
}
interface Sent {
  message_id: number;
  emails: number;
  by_hand: { name: string; url: string }[];
  not_reached: string[];
  whatsapp_text: string;
  link_text: boolean;
}

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t } = useI18n();
const form = reactive({
  group_ids: [...props.start.message_groups],
  kind: "info" as "info" | "duty",
  route: "email" as "email" | "whatsapp" | "both" | "whatsapp_else_email",
  subject: "",
  body: "",
  contacts: true,
});
const preview = ref<Preview | null>(null);
const sent = ref<Sent | null>(null);
const done = ref(new Set<string>());
const { error, busy, run } = useAction();

const groups = props.start.groups.filter((g) => props.start.message_groups.includes(g.id));
const payload = () => ({ ...props.auth, ...form });

const check = () =>
  run(async () => {
    sent.value = null;
    preview.value = await api.post<Preview>("/public/coach/message/preview", payload());
  });

const look = async (text: string) => (await api.post<{ html: string }>("/public/coach/message/text", { ...props.auth, text })).html;

const send = () =>
  run(async () => {
    sent.value = await api.post<Sent>("/public/coach/message/send", payload());
    preview.value = null;
  });

function toggle(id: number): void {
  form.group_ids = form.group_ids.includes(id) ? form.group_ids.filter((g) => g !== id) : [...form.group_ids, id];
  preview.value = null;
}

async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // no clipboard: the text can still be selected
  }
}
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <section v-if="sent" class="card stack">
      <p class="note ok">{{ t("coachApp.sent", [sent.emails]) }}</p>
      <p v-if="sent.not_reached.length" class="note warn">{{ t("coachApp.notReachedByHand", [sent.not_reached.join(", ")]) }}</p>
      <template v-if="sent.by_hand.length">
        <p>{{ t("coachApp.byHand") }}</p>
        <p v-if="!sent.link_text" class="note warn">{{ t("coachApp.pasteText") }} <button type="button" @click="copyText(sent.whatsapp_text)">{{ t("portal.copy") }}</button></p>
        <ul class="hand">
          <li v-for="r in sent.by_hand" :key="r.url">
            <a :href="r.url" target="_blank" rel="noopener" @click="done.add(r.url)">{{ r.name }}</a>
            <span v-if="done.has(r.url)" class="muted">✓</span>
          </li>
        </ul>
      </template>
      <div class="actions"><button type="button" @click="sent = null; form.subject = ''; form.body = ''">{{ t("coachApp.newMessage") }}</button></div>
    </section>
    <form v-else class="card stack" @submit.prevent="check">
      <fieldset class="choices">
        <legend>{{ t("coachApp.recipients") }}</legend>
        <label v-for="g in groups" :key="g.id" class="check"><input type="checkbox" :checked="form.group_ids.includes(g.id)" @change="toggle(g.id)" /> {{ g.name }}</label>
        <label class="check"><input v-model="form.contacts" type="checkbox" @change="preview = null" /> {{ t("coachApp.withContacts") }}</label>
      </fieldset>
      <div class="fields">
        <label v-if="start.message_duty" class="field">
          <span>{{ t("coachApp.kind") }}</span>
          <select v-model="form.kind" @change="preview = null">
            <option value="info">{{ t("coachApp.kinds.info") }}</option>
            <option value="duty">{{ t("coachApp.kinds.duty") }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t("coachApp.route") }}</span>
          <select v-model="form.route" @change="preview = null">
            <option v-for="r in ['email', 'whatsapp', 'both', 'whatsapp_else_email']" :key="r" :value="r">{{ t(`coachApp.routes.${r}`) }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>{{ t("coachApp.subject") }}</span><input v-model="form.subject" maxlength="200" @input="preview = null" /></label>
      <MarkdownEditor v-model="form.body" :label="t('coachApp.text')" :preview="look" :rows="6" :max="5000" @update:model-value="preview = null" />
      <div class="actions"><button class="primary" type="submit" :disabled="busy || !form.group_ids.length || !form.body.trim()">{{ t("coachApp.check") }}</button></div>
      <div v-if="preview" class="stack">
        <p>{{ t("coachApp.reach", [preview.email_count, preview.whatsapp_count, preview.unreachable]) }}</p>
        <ul class="hand">
          <li v-for="p in preview.people" :key="p.name + p.about.join()">
            {{ p.name }}<span v-if="p.about.length" class="muted"> ({{ p.about.join(", ") }})</span>
            <span class="muted"> · {{ [p.email ? t("coachApp.routes.email") : "", p.whatsapp ? t("coachApp.routes.whatsapp") : ""].filter(Boolean).join(", ") || t("coachApp.notReached") }}</span>
            <span v-if="p.missing.length && !(p.email || p.whatsapp)" class="muted"> – {{ p.missing.map((m) => t(`messages.missing.${m}`)).join(", ") }}</span>
          </li>
        </ul>
        <p v-for="w in preview.warnings" :key="w" class="note warn">{{ t(`messages.warnings.${w}`) }}</p>
        <p class="muted">{{ t("coachApp.leftToday", [preview.left_today]) }}</p>
        <div class="actions"><button class="primary" type="button" :disabled="busy || preview.blocking.length > 0 || preview.left_today < 1" @click="send">{{ t("coachApp.send") }}</button></div>
      </div>
    </form>
  </div>
</template>

<style scoped>
.choices {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
}
.hand {
  margin: 0;
  padding-left: 18px;
  overflow-wrap: anywhere;
}
</style>
