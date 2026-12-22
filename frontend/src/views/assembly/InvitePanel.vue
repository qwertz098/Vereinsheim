<script setup lang="ts">
// The invitation: the latest day per form (a warning when it has passed), who gets an e-mail or a letter, minors
// through guardians; sending (late only after confirming), the letters to print, who was invited how.
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import { ApiError, api, download } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { reachOf } from "./reach";
import { look } from "../../theme";
import type { InvitePreview, Invitation, Meeting } from "./types";

const props = defineProps<{ meeting: Meeting }>();
const emit = defineEmits<{ update: [m: Meeting] }>();
const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const preview = ref<InvitePreview | null>(null);
const invitations = ref<Invitation[]>([]);
const lateAsked = ref(false);
const result = ref<{ emails: number; letters: number; without: number; failed: number } | null>(null);

const load = () =>
  run(async () => {
    const [p, i] = await Promise.all([
      api.get<InvitePreview>(`/assembly/meetings/${props.meeting.id}/invite`),
      api.get<{ items: Invitation[] }>(`/assembly/meetings/${props.meeting.id}/invitations`),
    ]);
    preview.value = p;
    invitations.value = i.items;
  });
onMounted(load);
watch(() => `${props.meeting.id} ${props.meeting.status} ${props.meeting.day}`, load);

async function invite(again: boolean): Promise<void> {
  result.value = null;
  try {
    busy.value = true;
    const got = await api.post<{ meeting: Meeting; emails: number; letters: number; without: number; failed: number }>(
      `/assembly/meetings/${props.meeting.id}/invite`, { again, late_ok: lateAsked.value },
    );
    error.value = null;
    lateAsked.value = false;
    result.value = got;
    emit("update", got.meeting);
    await load();
  } catch (err) {
    if (err instanceof ApiError && err.code === "asm_late") lateAsked.value = true;
    error.value = err;
  } finally {
    busy.value = false;
  }
}
const letters = (all: boolean) => run(() => download(`/assembly/meetings/${props.meeting.id}/letters`, { all })).then((x) => (error.value ? x : load()));
const reach = computed(() => reachOf(preview.value));
const now = computed(() => invitations.value.filter((i) => i.replaced_day === null));
const printed = computed(() => now.value.filter((i) => i.status === "printed").length);
const unprinted = computed(() => now.value.filter((i) => i.status === "to_print").length);
const failed = computed(() => now.value.filter((i) => ["failed", "skipped"].includes(i.status)).length);
const day = (d: string | null | undefined) => formatDay(d ?? "", locale.value);
</script>

<template>
  <section v-if="meeting.status !== 'cancelled'" class="card stack">
    <h2>{{ t("assembly.invitation") }}</h2>
    <ErrorNote :error="error" />
    <template v-if="preview">
      <ul class="plain">
        <li v-for="f in preview.forms" :key="f">{{ t(`assembly.forms.${f}`) }}: {{ t("assembly.latestDay", [day(preview.deadlines[f])]) }}</li>
      </ul>
      <p v-if="preview.late && !meeting.invited_on" class="note warn" role="status">{{ t("assembly.lateNow", [day(preview.latest)]) }}</p>
      <p>{{ t("assembly.reach", [preview.voters, reach.emails, reach.letters]) }}</p>
      <p v-if="preview.letters_without_address" class="note warn">{{ t("assembly.noAddress", [preview.letters_without_address]) }}</p>
      <p v-if="preview.through_guardian" class="muted">{{ t("assembly.throughGuardian", [preview.through_guardian]) }}</p>
      <p v-if="preview.resting" class="muted">{{ t("assembly.restingInvited", [preview.resting]) }}</p>
      <p v-if="preview.copies" class="muted">{{ t("assembly.copies", [preview.copies]) }}</p>
      <p v-if="preview.without" class="note warn">{{ t("assembly.without", [preview.without]) }}</p>
      <p v-if="preview.no_birth_date" class="muted">{{ t("assembly.noBirthDate", [preview.no_birth_date]) }}</p>
      <p v-if="Object.keys(preview.excluded).length" class="muted">
        {{ t("assembly.excluded") }}: {{ Object.entries(preview.excluded).map(([k, n]) => `${t(`assembly.why.${k}`)} ${n}`).join(", ") }}
      </p>
      <p v-if="preview.emails && !preview.email_ready" class="note warn">{{ t("assembly.noMail") }}</p>
      <p v-if="!look.local && preview.forms.includes('website') && !preview.website_ready" class="note warn">{{ t("assembly.noWebsite") }}</p>
      <p v-if="lateAsked" class="note warn">{{ t("assembly.lateConfirm") }}</p>
      <div v-if="!meeting.locked && ['planned', 'invited'].includes(meeting.status)" class="actions">
        <button v-if="meeting.status === 'planned'" type="button" class="primary" :class="{ danger: lateAsked }" :disabled="busy || (preview.emails > 0 && !preview.may_send)" @click="invite(false)">
          {{ lateAsked ? t("assembly.inviteAnyway") : t("assembly.invite") }}
        </button>
        <button v-else type="button" :class="{ danger: lateAsked }" :disabled="busy" @click="invite(true)">{{ lateAsked ? t("assembly.inviteAnyway") : t("assembly.inviteMissing") }}</button>
      </div>
      <p v-if="result" class="note ok" role="status">{{ t("assembly.invited", [result.emails, result.letters]) }}<template v-if="result.failed"> {{ t("assembly.retried", [result.failed]) }}</template></p>
    </template>
    <template v-if="invitations.length">
      <p v-if="failed && meeting.status === 'invited'" class="note warn">{{ t("assembly.mailFailed", [failed]) }}</p>
      <p v-if="now.length">{{ t("assembly.invitedSoFar", [meeting.invitations.email, meeting.invitations.post]) }} <span v-if="meeting.invited_on" class="muted">({{ day(meeting.invited_on) }})</span></p>
      <div v-if="meeting.invitations.post" class="actions">
        <button v-if="unprinted" type="button" :disabled="busy" @click="letters(false)">{{ t("assembly.letters", [unprinted]) }}</button>
        <button v-if="printed" type="button" :disabled="busy" @click="letters(true)">{{ t("assembly.lettersAll") }}</button>
        <span class="muted">{{ t("assembly.printed", [printed, meeting.invitations.post]) }}</span>
      </div>
      <details>
        <summary>{{ t("assembly.whoInvited") }}</summary>
        <ul class="plain">
          <li v-for="i in invitations" :key="i.id">
            {{ i.name }}<span v-if="i.guardian" class="muted"> ({{ t("assembly.guardian") }})</span>
            <span class="muted"> · {{ t(`assembly.forms.${i.channel}`) }} · {{ t(`assembly.inviteState.${i.status}`, i.status) }}<template v-if="i.replaced_day"> · {{ t("assembly.replaced", [day(i.replaced_day)]) }}</template></span>
          </li>
        </ul>
      </details>
    </template>
    <p v-if="meeting.calendar_id" class="muted">{{ t("assembly.calendar", [t(`assembly.calendarState.${meeting.calendar_status || 'draft'}`)]) }}</p>
  </section>
</template>

<style scoped>
.plain {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 4px;
}
</style>
