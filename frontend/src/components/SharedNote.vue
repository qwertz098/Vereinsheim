<script setup lang="ts">
// On every page of the administration: that this computer only reads, why, and what can be done about it.
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";

import { useAction } from "../composables";
import { ask, followShared, outdated, shared, stopShared } from "../shared";
import ConfirmBox from "./ConfirmBox.vue";
import ErrorNote from "./ErrorNote.vue";

const { t, d } = useI18n();
const route = useRoute();
const { busy, error, run } = useAction();
const asking = ref(""); // take, or the id of a choice ("own": this computer's)
onMounted(followShared);
onBeforeUnmount(stopShared);

const s = computed(() => shared.value);
const time = (at: string): string => (at ? d(new Date(at), "datetime") : "–");
const onItsPage = computed(() => route.name === "settings" && route.params.tab === "shared");
const setUp = computed(() => s.value?.mode === "off" && s.value.folder && !s.value.left && !onItsPage.value);
const text = computed(() => {
  const v = s.value;
  if (!v || v.mode !== "reading") return "";
  if (v.reason === "busy") return t(v.other?.stale ? "shared.note.stale" : "shared.note.busy", [v.other?.computer, time(v.other?.since ?? ""), time(v.other?.seen ?? "")]);
  return t(`shared.note.${v.reason || "arriving"}`);
});
// with a wrong key or an old program there is nothing to take over
const mayTake = computed(() => s.value && ["busy", "free", "offline", "arriving", "empty"].includes(s.value.reason));
const question = computed(() => {
  const v = s.value;
  if (v?.reason === "busy") return t("shared.ask.busy", [v.other?.computer]);
  return t(`shared.ask.${v?.reason}`);
});

async function take(): Promise<void> {
  asking.value = "";
  await run(() => ask("take"));
}
async function choose(id: string): Promise<void> {
  asking.value = "";
  await run(() => ask("choose", { state: id === "own" ? "" : id }));
}
const reload = (): void => window.location.reload();
</script>

<template>
  <div v-if="s && (text || setUp || s.busy || s.unreachable || outdated.page || (s.problem && !onItsPage) || error)" class="shared stack">
    <p v-if="s.busy" class="note" role="status">{{ t(`shared.running.${s.busy}`) }}</p>
    <template v-else>
      <div v-if="text" class="note stack" :class="{ warn: s.reason !== 'free' }" role="status">
        <span>{{ text }}</span>
        <template v-if="s.reason === 'conflict'">
          <ul class="choices">
            <li v-if="s.own_choice">
              <span><strong>{{ t("shared.choice.own", [s.computer]) }}</strong><br />{{ t("shared.choice.changed", [time(s.own_changed)]) }}</span>
              <button v-if="asking !== 'own'" type="button" :disabled="busy" @click="asking = 'own'">{{ t("shared.choice.use") }}</button>
              <ConfirmBox v-else :text="t('shared.choice.sureOwn')" :yes="t('shared.choice.yes')" danger @yes="choose('own')" @no="asking = ''" />
            </li>
            <li v-for="c in s.choices" :key="c.id">
              <span><strong>{{ c.computer }}</strong><br />{{ t("shared.choice.written", [time(c.at)]) }}</span>
              <button v-if="asking !== c.id" type="button" :disabled="busy" @click="asking = c.id">{{ t("shared.choice.use") }}</button>
              <ConfirmBox v-else :text="t('shared.choice.sureOther', [c.computer])" :yes="t('shared.choice.yes')" danger @yes="choose(c.id)" @no="asking = ''" />
            </li>
          </ul>
        </template>
        <div v-else-if="mayTake" class="actions wrap">
          <button v-if="s.reason === 'free'" type="button" class="primary" :disabled="busy" @click="take">{{ t("shared.take") }}</button>
          <button v-else-if="asking !== 'take'" type="button" :disabled="busy" @click="asking = 'take'">{{ t("shared.takeAnyway") }}</button>
          <ConfirmBox v-else :text="question" :yes="t('shared.takeAnyway')" danger @yes="take" @no="asking = ''" />
        </div>
        <RouterLink v-else-if="s.reason === 'key' && !onItsPage" :to="{ name: 'settings', params: { tab: 'shared' } }">{{ t("shared.enterKey") }}</RouterLink>
      </div>
      <p v-else-if="setUp" class="note" role="status">
        {{ t("shared.note.setUp") }} <RouterLink :to="{ name: 'settings', params: { tab: 'shared' } }">{{ t("shared.setUp") }}</RouterLink>
      </p>
      <p v-if="s.unreachable" class="note warn" role="status">{{ t("shared.note.unreachable") }}</p>
      <div v-if="outdated.page" class="note actions wrap" role="status">
        <span>{{ t("shared.note.replaced", [s.by]) }}</span>
        <button type="button" @click="reload">{{ t("shared.reload") }}</button>
      </div>
      <p v-if="s.problem && !onItsPage" class="note error" role="alert">{{ s.problem }}</p>
    </template>
    <ErrorNote :error="error" />
  </div>
</template>

<style scoped>
.shared {
  margin: 0 0 12px;
}
.shared p {
  margin: 0;
}
.shared .choices {
  display: grid;
  gap: 8px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}
.choices li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 8px 12px;
  border-radius: var(--radius);
  background: var(--panel);
  color: var(--fg);
}
</style>
