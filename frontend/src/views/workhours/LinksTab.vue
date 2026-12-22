<script setup lang="ts">
// Helper links: a personal link per member (/helper#…) to sign up for shifts for themselves and their family, see the
// year's hours and report hours. The link is shown once; a new one stops the older.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import CopyLink from "../../components/CopyLink.vue";
import DeleteButton from "../../components/DeleteButton.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import MemberPicker from "../../components/MemberPicker.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { publicBase } from "../../theme";
import type { MemberHit } from "../../types";
import type { LinkRow } from "./types";

const { t, locale } = useI18n();
const { error, busy, run } = useAction();
const rows = ref<LinkRow[]>([]);
const made = ref<{ name: string; url: string } | null>(null);

async function load(): Promise<void> {
  rows.value = (await api.get<{ items: LinkRow[] }>("/workhours/links")).items;
}
onMounted(() => run(load));

const make = (memberId: number) =>
  run(async () => {
    const res = await api.post<{ items: { name: string; path: string }[] }>("/workhours/links", { member_ids: [memberId] });
    const first = res.items[0];
    if (first) made.value = { name: first.name, url: `${publicBase()}${first.path}` };
    await load();
  });
const block = (row: LinkRow) =>
  run(async () => {
    await api.post(`/workhours/links/${row.id}/block`);
    await load();
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted small">{{ t("workhours.links.intro") }}</p>
    <section class="card stack">
      <MemberPicker :label="t('workhours.links.for')" @pick="(m: MemberHit) => make(m.id)" />
      <CopyLink v-if="made" :link="made.url" :intro="t('workhours.links.made', [made.name])" />
    </section>
    <section class="card">
      <table class="list">
        <thead>
          <tr>
            <th>{{ t("workhours.links.member") }}</th>
            <th>{{ t("workhours.links.state") }}</th>
            <th>{{ t("workhours.links.until") }}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td class="wrap">{{ r.name }}</td>
            <td :data-label="t('workhours.links.state')">{{ t(`workhours.links.states.${r.state}`) }}</td>
            <td :data-label="t('workhours.links.until')">{{ r.expires_at ? formatDay(r.expires_at.slice(0, 10), locale) : "–" }}</td>
            <td>
              <div class="row-actions">
                <button type="button" :disabled="busy" @click="make(r.member_id)">{{ t("workhours.links.renew") }}</button>
                <DeleteButton v-if="r.state === 'active'" :label="t('workhours.links.block')" :question="t('workhours.links.confirmBlock', [r.name])" :busy="busy" @confirm="block(r)" />
              </div>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td colspan="4" class="muted">{{ t("workhours.links.none") }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.small {
  font-size: 0.88rem;
}
.wrap {
  overflow-wrap: anywhere;
}
.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}
</style>
