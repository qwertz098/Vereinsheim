<script setup lang="ts">
// Coaches' personal links (/coach#<token>): one per member, for the attendance lists and the website. Made, renewed
// (the old link stops), blocked, with an optional PIN; a link locked by wrong PINs opens again with a new PIN. Used under
// Attendance › Coach links and Website › Coaches; only who manages attendance makes and changes links (right
// "attendance", whether that module is on or not: a link opens whole groups once it is).
import { computed, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../api";
import { useAction } from "../composables";
import { formatDay } from "../dates";
import { can } from "../session";
import { publicBase } from "../theme";
import CopyLink from "./CopyLink.vue";
import ConfirmBox from "./ConfirmBox.vue";
import ErrorNote from "./ErrorNote.vue";
import QrCode from "./site/QrCode.vue";

interface Row {
  member_id: number;
  name: string;
  groups: { id: number; name: string; role: string }[];
  website: boolean;
  candidate: boolean;
  link: {
    id: number;
    state: "active" | "blocked" | "expired" | "locked";
    created_at: string;
    expires_at: string | null;
    pin: boolean;
    pin_failures: number;
  } | null;
}

// `only`: the links of these members (a guided procedure about them)
const props = defineProps<{ only?: number[] }>();
const { t, locale } = useI18n();
const rows = ref<Row[]>([]);
const making = ref<Row | null>(null);
const form = reactive({ days: 365 as number | null, pin: "" });
const pinFor = ref<Row | null>(null);
const pin = ref("");
const blocking = ref<Row | null>(null);
const made = ref<{ name: string; url: string } | null>(null);
const { error, busy, run } = useAction();
// a link opens whole groups once the attendance module is on: only who manages attendance makes and blocks links
const mayManage = computed(() => can("attendance"));

const load = () =>
  run(async () => {
    const { items } = await api.get<{ items: Row[] }>("/coaches");
    rows.value = props.only ? items.filter((r) => props.only?.includes(r.member_id)) : items;
  });

function startMaking(r: Row): void {
  making.value = r;
  pinFor.value = null;
  blocking.value = null;
  form.days = 365;
  form.pin = "";
}

const make = () =>
  run(async () => {
    const r = making.value;
    if (!r) return;
    const res = await api.post<{ name: string; path: string }>("/coaches", {
      member_id: r.member_id, days: form.days || null, ...(form.pin ? { pin: form.pin } : {}),
    });
    made.value = { name: res.name, url: `${publicBase()}${res.path}` };
    making.value = null;
    await load();
  });

const block = () =>
  run(async () => {
    const r = blocking.value;
    if (!r?.link) return;
    await api.del(`/coaches/links/${r.link.id}`);
    blocking.value = null;
    await load();
  });

const savePin = (value: string | null) =>
  run(async () => {
    const r = pinFor.value;
    if (!r?.link) return;
    await api.put(`/coaches/links/${r.link.id}/pin`, { pin: value });
    pinFor.value = null;
    pin.value = "";
    await load();
  });

onMounted(load);
defineExpose({ load });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ t("coachLinks.intro") }}</p>
    <p v-if="!mayManage" class="muted">{{ t("coachLinks.manageNote") }}</p>
    <div v-if="made" class="made">
      <QrCode :text="made.url" :label="t('homepage.coaches.qr')" :size="140" />
      <CopyLink :link="made.url" :intro="t('coachLinks.made', [made.name])" :invite="{ code: 'own_invite_coach', first_name: made.name.split(' ')[0] }" />
    </div>
    <p v-if="!rows.length" class="muted">{{ t(only ? "coachLinks.noneHere" : "coachLinks.none") }}</p>
    <div v-for="r in rows" :key="r.member_id" class="row stack">
      <div class="line">
        <strong>{{ r.name }}</strong>
        <span class="muted grow">
          {{ [...r.groups.map((g) => `${g.name} (${t(`members.roles.${g.role}`)})`), r.website ? t("coachLinks.website") : ""].filter(Boolean).join(", ") }}
        </span>
        <span v-if="r.link" :class="['state', r.link.state]">
          {{ t(`coachLinks.state.${r.link.state}`) }}<template v-if="r.link.pin"> · {{ t("coachLinks.withPin") }}</template>
          <template v-if="r.link.pin_failures && r.link.state === 'active'"> · {{ t("coachLinks.failures", [r.link.pin_failures]) }}</template>
          <template v-if="r.link.state === 'active' && r.link.expires_at"> · {{ t("homepage.coaches.until", [formatDay(r.link.expires_at.slice(0, 10), locale)]) }}</template>
        </span>
      </div>
      <div v-if="mayManage" class="actions">
        <button v-if="r.candidate" type="button" @click="startMaking(r)">{{ r.link ? t("coachLinks.renew") : t("coachLinks.make") }}</button>
        <template v-if="r.link?.state === 'active' || r.link?.state === 'locked'">
          <button type="button" @click="pinFor = r; making = null; blocking = null; pin = ''">{{ t("coachLinks.pin") }}</button>
          <button type="button" class="danger" @click="blocking = r; making = null; pinFor = null">{{ t("coachLinks.block") }}</button>
        </template>
      </div>
      <form v-if="making === r" class="stack" @submit.prevent="make">
        <p v-if="r.link?.state === 'active'" class="note warn">{{ t("coachLinks.renewNote") }}</p>
        <div class="fields">
          <label class="field"><span>{{ t("homepage.coaches.days") }}</span><input v-model.number="form.days" type="number" min="1" max="1825" /></label>
          <label class="field"><span>{{ t("coachLinks.pinOptional") }}</span><input v-model="form.pin" inputmode="numeric" pattern="[0-9]{4,8}" maxlength="8" autocomplete="off" /></label>
        </div>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("coachLinks.make") }}</button>
          <button type="button" @click="making = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <form v-if="pinFor === r" class="stack" @submit.prevent="savePin(pin)">
        <label class="field"><span>{{ t("coachLinks.newPin") }}</span><input v-model="pin" inputmode="numeric" pattern="[0-9]{4,8}" maxlength="8" autocomplete="off" required /></label>
        <div class="actions">
          <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
          <button v-if="r.link?.pin" type="button" :disabled="busy" @click="savePin(null)">{{ t("coachLinks.removePin") }}</button>
          <button type="button" @click="pinFor = null">{{ t("common.cancel") }}</button>
        </div>
      </form>
      <ConfirmBox v-if="blocking === r" :text="t('coachLinks.confirmBlock', [r.name])" :yes="t('coachLinks.block')" danger :busy="busy" @yes="block" @no="blocking = null" />
    </div>
  </div>
</template>

<style scoped>
.row {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.line {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
  overflow-wrap: anywhere;
}
.grow {
  flex: 1;
  min-width: 160px;
}
.state.blocked,
.state.expired {
  color: var(--muted);
}
.state.locked {
  color: var(--danger);
}
.made {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
}
.made > :last-child {
  flex: 1;
  min-width: 220px;
}
</style>
