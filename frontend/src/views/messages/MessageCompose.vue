<script setup lang="ts">
// Compose a message: choose who (members, groups, departments, the whole club), the way (e-mail, WhatsApp or both),
// the kind (information or obligatory) and the text; show the recipients the server works out (who by which
// channel, who cannot be reached and why), then send. The draft stays in sessionStorage until it is sent, without its
// files (too large). The text is Markdown; pictures and PDFs go with the e-mails.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";

import { api } from "../../api";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import SearchSelect from "../../components/SearchSelect.vue";
import WbIcon from "../../components/WbIcon.vue";
import { useAction } from "../../composables";
import { messagePreview, pictureMarkdown, picturesIn, withoutPicture } from "../../markdown";
import { duration } from "../../releases";
import { photoForUpload, readDataUrl } from "../../site/resize";
import { departmentOptions, groupOptions } from "../../structure";
import type { MemberHit, Structure } from "../../types";
import type { AudienceKind, Kind, MessageDetail, Preview, Route } from "./types";

const DRAFT = "vh-message-draft";
const ROUTES: Route[] = ["email", "whatsapp", "both", "whatsapp_else_email"];
const { t } = useI18n();
const router = useRouter();
const { error, busy, run } = useAction();
const structure = ref<Structure | null>(null);
const groups = groupOptions(structure);
const departments = departmentOptions(structure);

const kind = ref<AudienceKind>("group");
const chosenMembers = ref<MemberHit[]>([]);
const chosenGroups = ref<number[]>([]);
const chosenDepartments = ref<number[]>([]);
const contacts = ref(true);
const route = ref<Route>("email");
const msgKind = ref<Kind>("info");
const subject = ref("");
const body = ref("");
const replyTo = ref("");
const preview = ref<Preview | null>(null);
const previewFor = ref("");
const pickGroup = ref<number | null>(null);
const pickDepartment = ref<number | null>(null);

// Files of the message: a picture is put into the text (picture:<number>), a PDF is attached. The limits are the
// server's (messages.MAX_FILES, FILES_LIMIT).
interface NewFile {
  number: number;
  name: string;
  file: string; // a data URL
  picture: boolean;
}
const MAX_FILES = 10;
const FILES_LIMIT = 6.5 * 1024 * 1024;
const PICTURE_SIDE = 1600;
const files = ref<NewFile[]>([]);
const refused = ref("");
const editor = ref<InstanceType<typeof MarkdownEditor> | null>(null);
const pictureSrc = (n: number) => files.value.find((f) => f.number === n)?.file ?? null;
const bytes = (dataUrl: string) => ((dataUrl.length - dataUrl.indexOf(",") - 1) * 3) / 4;

const addFiles = (input: HTMLInputElement) =>
  run(async () => {
    const chosen = [...(input.files ?? [])];
    input.value = "";
    refused.value = "";
    for (const f of chosen) {
      if (files.value.length >= MAX_FILES) {
        refused.value = t("messages.files.tooMany", [MAX_FILES]);
        return;
      }
      const picture = f.type.startsWith("image/");
      const file = picture ? await photoForUpload(f, PICTURE_SIDE) : await readDataUrl(f);
      if (files.value.reduce((sum, x) => sum + bytes(x.file), bytes(file)) > FILES_LIMIT) {
        refused.value = t("messages.files.tooLarge", [f.name]);
        return;
      }
      // never a number the text still shows: the picture there may be one of a draft whose files are gone
      const number = Math.max(0, ...files.value.map((x) => x.number), ...shown.value) + 1;
      files.value.push({ number, name: f.name, file, picture });
      if (picture) editor.value?.insert(pictureMarkdown(f.name.replace(/\.[^.]+$/, ""), number));
    }
  });
function removeFile(f: NewFile): void {
  files.value = files.value.filter((x) => x.number !== f.number);
  body.value = withoutPicture(body.value, f.number);
}
const shown = computed(() => picturesIn(body.value));
const lost = computed(() => [...shown.value].filter((n) => !files.value.some((f) => f.number === n)));

interface Draft {
  kind: AudienceKind;
  members: MemberHit[];
  groups: number[];
  departments: number[];
  contacts: boolean;
  route: Route;
  msgKind: Kind;
  subject: string;
  body: string;
  replyTo: string;
}

function restore(): void {
  try {
    const d = JSON.parse(sessionStorage.getItem(DRAFT) ?? "null") as Draft | null;
    if (!d) return;
    kind.value = d.kind;
    chosenMembers.value = d.members ?? [];
    chosenGroups.value = d.groups ?? [];
    chosenDepartments.value = d.departments ?? [];
    contacts.value = d.contacts ?? true;
    route.value = ROUTES.includes(d.route) ? d.route : "email";
    msgKind.value = d.msgKind === "duty" ? "duty" : "info";
    subject.value = d.subject ?? "";
    body.value = d.body ?? "";
    replyTo.value = d.replyTo ?? "";
  } catch {
    sessionStorage.removeItem(DRAFT);
  }
}

const draft = computed<Draft>(() => ({
  kind: kind.value,
  members: chosenMembers.value,
  groups: chosenGroups.value,
  departments: chosenDepartments.value,
  contacts: contacts.value,
  route: route.value,
  msgKind: msgKind.value,
  subject: subject.value,
  body: body.value,
  replyTo: replyTo.value,
}));
const hasDraft = computed(() => !!(subject.value || body.value));
watch(draft, (d) => sessionStorage.setItem(DRAFT, JSON.stringify(d)), { deep: true });

function discard(): void {
  sessionStorage.removeItem(DRAFT);
  subject.value = "";
  body.value = "";
  replyTo.value = "";
  files.value = [];
  refused.value = "";
  preview.value = null;
}

restore();
onMounted(() => run(async () => (structure.value = await api.get<Structure>("/departments"))));

const ids = computed(() =>
  kind.value === "members"
    ? chosenMembers.value.map((m) => m.id)
    : kind.value === "group"
      ? chosenGroups.value
      : kind.value === "department"
        ? chosenDepartments.value
        : [],
);
const request = computed(() => ({
  audience: { kind: kind.value, ids: ids.value, contacts: contacts.value },
  route: route.value,
  kind: msgKind.value,
  subject: subject.value,
  body: body.value,
  reply_to: replyTo.value,
}));
// Only who, which way and which kind make the list of recipients stale; editing the text does not.
const signature = computed(() => JSON.stringify([request.value.audience, route.value, msgKind.value]));
const stale = computed(() => !!preview.value && previewFor.value !== signature.value);
const canPreview = computed(() => body.value.trim() !== "" && (kind.value === "club" || ids.value.length > 0));
const usesEmail = computed(() => route.value !== "whatsapp");
const usesWhatsapp = computed(() => route.value !== "email");
// The subject is checked live (the text may change after the preview); the other warnings come from the server.
const warnings = computed(() => {
  const p = preview.value;
  if (!p) return [];
  const rest = p.warnings.filter((w) => w !== "subject_missing");
  return p.email_count > 0 && !subject.value.trim() ? ["subject_missing", ...rest] : rest;
});
const blocking = computed(() => warnings.value.filter((w) => w === "subject_missing" || preview.value?.blocking.includes(w)));
const canSend = computed(() => !!preview.value && !stale.value && !blocking.value.length && !busy.value);

watch(pickGroup, (id) => {
  if (id !== null && !chosenGroups.value.includes(id)) chosenGroups.value.push(id);
  pickGroup.value = null;
});
watch(pickDepartment, (id) => {
  if (id !== null && !chosenDepartments.value.includes(id)) chosenDepartments.value.push(id);
  pickDepartment.value = null;
});

const labelOf = (options: { id: number; label: string }[], id: number) => options.find((o) => o.id === id)?.label ?? `#${id}`;
const addMember = (m: MemberHit) => {
  if (!chosenMembers.value.some((x) => x.id === m.id)) chosenMembers.value.push(m);
};

const show = () =>
  run(async () => {
    const sent = signature.value;
    preview.value = await api.post<Preview>("/messages/preview", request.value);
    previewFor.value = sent;
  });

const counts = (p: Preview) => ({
  email: t("messages.emailCount", { n: p.email_count }, p.email_count),
  whatsapp: t("messages.whatsappCount", { n: p.whatsapp_count }, p.whatsapp_count),
  unreachable: t("messages.unreachableCount", { n: p.unreachable }, p.unreachable),
});

// what sending leads to: at once, or a release or a grace period first (Settings › Release)
const waits = computed(() => (preview.value && preview.value.release_way !== "none" ? preview.value.release_way : null));
const waitText = computed(() => (waits.value ? t(`releases.message.before.${waits.value}`, [duration(preview.value?.release_minutes ?? 0)]) : ""));
const question = computed(() => {
  if (!preview.value) return "";
  return waits.value ? `${t("messages.previewCounts", counts(preview.value))} ${waitText.value}` : t("messages.confirmSend", counts(preview.value));
});

// Ask canSend before run(): run() marks the page busy first, and canSend is false while it is busy.
const send = () => {
  if (!canSend.value) return;
  return run(async () => {
    const made = await api.post<MessageDetail>("/messages", {
      ...request.value,
      files: usesEmail.value ? files.value.map(({ number, name, file }) => ({ number, name, file })) : [],
    });
    sessionStorage.removeItem(DRAFT);
    await router.push({ name: "message", params: { id: made.id } });
  });
};

const missingText = (codes: string[]) => codes.map((c) => t(`messages.missing.${c}`)).join(", ");
</script>

<template>
  <form class="stack" @submit.prevent="show">
    <section class="card stack">
      <fieldset class="plain kinds">
        <legend>{{ t("messages.audience.label") }}</legend>
        <label v-for="k in ['group', 'department', 'members', 'club'] as const" :key="k" class="check">
          <input v-model="kind" type="radio" name="kind" :value="k" />
          {{ t(`messages.audience.${k}`) }}
        </label>
      </fieldset>

      <template v-if="kind === 'members'">
        <MemberPicker :label="t('messages.audience.pickMember')" :exclude="chosenMembers.map((m) => m.id)" @pick="addMember" />
        <ul class="chosen">
          <li v-for="m in chosenMembers" :key="m.id">
            <span>{{ m.first_name }} {{ m.last_name }}</span>
            <button type="button" :aria-label="t('common.remove')" @click="chosenMembers = chosenMembers.filter((x) => x.id !== m.id)"><WbIcon name="close" /></button>
          </li>
          <li v-if="!chosenMembers.length" class="muted">{{ t("messages.audience.nobody") }}</li>
        </ul>
      </template>
      <template v-else-if="kind === 'group'">
        <SearchSelect v-model="pickGroup" :options="groups" :label="t('messages.audience.pickGroup')" :placeholder="t('messages.audience.pickGroup')" />
        <ul class="chosen">
          <li v-for="id in chosenGroups" :key="id">
            <span>{{ labelOf(groups, id) }}</span>
            <button type="button" :aria-label="t('common.remove')" @click="chosenGroups = chosenGroups.filter((x) => x !== id)"><WbIcon name="close" /></button>
          </li>
          <li v-if="!chosenGroups.length" class="muted">{{ t("messages.audience.nobody") }}</li>
        </ul>
      </template>
      <template v-else-if="kind === 'department'">
        <SearchSelect
          v-model="pickDepartment"
          :options="departments"
          :label="t('messages.audience.pickDepartment')"
          :placeholder="t('messages.audience.pickDepartment')"
        />
        <ul class="chosen">
          <li v-for="id in chosenDepartments" :key="id">
            <span>{{ labelOf(departments, id) }}</span>
            <button type="button" :aria-label="t('common.remove')" @click="chosenDepartments = chosenDepartments.filter((x) => x !== id)"><WbIcon name="close" /></button>
          </li>
          <li v-if="!chosenDepartments.length" class="muted">{{ t("messages.audience.nobody") }}</li>
        </ul>
      </template>
      <p v-else class="muted">{{ t("messages.audience.clubHint") }}</p>
      <label class="check"><input v-model="contacts" type="checkbox" /> {{ t("messages.audience.contacts") }}</label>
    </section>

    <section class="card stack">
      <fieldset class="plain kinds">
        <legend>{{ t("messages.route.label") }}</legend>
        <label v-for="r in ROUTES" :key="r" class="check">
          <input v-model="route" type="radio" name="route" :value="r" />
          {{ t(`messages.route.${r}`) }}
        </label>
      </fieldset>
      <fieldset class="plain kinds">
        <legend>{{ t("messages.kind.label") }}</legend>
        <label class="check"><input v-model="msgKind" type="radio" name="msgkind" value="info" /> {{ t("messages.kind.info") }}</label>
        <label class="check"><input v-model="msgKind" type="radio" name="msgkind" value="duty" /> {{ t("messages.kind.duty") }}</label>
        <p class="muted hint">{{ msgKind === "info" ? t("messages.kind.infoHint") : t("messages.kind.dutyHint") }}</p>
      </fieldset>
      <label class="field"><span>{{ t("messages.subject") }}</span><input v-model="subject" maxlength="200" /></label>
      <MarkdownEditor ref="editor" v-model="body" :label="t('messages.body')" :preview="(x) => messagePreview(x, pictureSrc)" :picture-src="pictureSrc" :rows="8" :max="10000" />
      <fieldset v-if="usesEmail" class="stack">
        <legend>{{ t("messages.files.title") }}</legend>
        <div v-for="f in files" :key="f.number" class="row">
          <span class="grow">{{ f.name }} <span class="muted">· {{ t(shown.has(f.number) ? "messages.files.inText" : "messages.files.attached") }}</span></span>
          <button v-if="f.picture && !shown.has(f.number)" type="button" @click="editor?.insert(pictureMarkdown(f.name.replace(/\.[^.]+$/, ''), f.number))">{{ t("messages.files.insert") }}</button>
          <button type="button" @click="removeFile(f)">{{ t("common.remove") }}</button>
        </div>
        <label class="button add">
          <input type="file" accept="application/pdf,image/jpeg,image/png,image/webp,image/gif" multiple class="sr-only" :disabled="busy" @change="addFiles($event.target as HTMLInputElement)" />
          {{ t("messages.files.add") }}
        </label>
        <p v-if="refused" class="note error">{{ refused }}</p>
        <p class="muted hint">{{ t("messages.files.hint") }}</p>
      </fieldset>
      <p v-if="files.length && usesWhatsapp" class="note">{{ t(usesEmail ? "messages.files.notWhatsapp" : "messages.files.onlyWhatsapp") }}</p>
      <p v-if="lost.length && usesEmail" class="note warn">{{ t("messages.files.lost") }}</p>
      <p class="muted">{{ t("messages.bodyHint") }}</p>
      <label v-if="usesEmail" class="field">
        <span>{{ t("messages.replyTo") }}</span>
        <input v-model="replyTo" type="email" autocomplete="email" />
      </label>
    </section>

    <ErrorNote :error="error" />
    <p v-if="hasDraft" class="muted">
      {{ t("messages.draftKept") }}
      <button type="button" class="link" @click="discard">{{ t("messages.discardDraft") }}</button>
    </p>
    <div class="actions">
      <button type="submit" :disabled="busy || !canPreview">{{ t("messages.preview") }}</button>
      <DeleteButton :label="t(waits ? 'releases.message.submit' : 'messages.send')" :question="question" tone="primary" :busy="!canSend" @confirm="send" />
    </div>
    <p v-if="!preview" class="muted small">{{ t("messages.previewFirst") }}</p>
  </form>

  <section v-if="preview" class="card stack preview">
    <h2>{{ t("messages.previewTitle") }}</h2>
    <p v-if="stale" class="note">{{ t("messages.previewStale") }}</p>
    <p>{{ t("messages.previewCounts", counts(preview)) }}</p>
    <p v-if="waits" class="note" data-test="waits">{{ waitText }}</p>
    <p v-for="w in warnings" :key="w" class="note error">{{ t(`messages.warnings.${w}`) }}</p>
    <p v-if="blocking.length" class="muted">{{ t("messages.blockingNote") }}</p>
    <p v-if="usesWhatsapp" class="muted">
      {{ preview.whatsapp_mode === "links" ? t("messages.byHandNote") : t("messages.apiNote") }}
    </p>
    <table class="list">
      <thead>
        <tr>
          <th>{{ t("members.name") }}</th>
          <th v-if="usesEmail">{{ t("messages.channels.email") }}</th>
          <th v-if="usesWhatsapp">{{ t("messages.channels.whatsapp") }}</th>
          <th>{{ t("messages.gaps") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in preview.people" :key="p.key" :class="{ unreachable: !p.reachable }">
          <td>
            {{ p.name }}
            <span v-if="p.about.length" class="muted"> · {{ t("messages.contactOf", { names: p.about.join(", ") }) }}</span>
          </td>
          <td v-if="usesEmail" class="wrap" :data-label="t('messages.channels.email')">{{ p.email || "–" }}</td>
          <td v-if="usesWhatsapp" :data-label="t('messages.channels.whatsapp')" class="nowrap">{{ p.whatsapp || "–" }}</td>
          <td :data-label="p.missing.length ? t('messages.gaps') : undefined" class="muted" :class="{ none: !p.missing.length }">{{ missingText(p.missing) }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.kinds {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}
.chosen {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.chosen li:not(.muted) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 0 2px 10px;
  border-left: 3px solid var(--accent-soft);
}
.chosen button {
  min-height: 32px;
  padding: 0 10px;
}
.add {
  width: fit-content;
}
.row .grow {
  min-width: 0;
  overflow-wrap: anywhere;
}
.preview {
  margin-top: 16px;
}
tr.unreachable td:first-child {
  color: var(--muted);
}
.hint {
  width: 100%;
  margin: 0;
}
@media (max-width: 719px) {
  td.none {
    display: none;
  }
}
</style>
