<script setup lang="ts">
// Several computers, one club (backend app/shared): set the chosen folder up, take part in the club that lies in it,
// and what can be changed later. Who works right now is said above every page (SharedNote.vue).
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";

import ConfirmBox from "../../components/ConfirmBox.vue";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { ask, changeShared, refresh, shared } from "../../shared";

const { t, d } = useI18n();
const { busy, error, run } = useAction();
const form = reactive({ computer: "", readable: true, passphrase: "", repeat: "" });
const differ = ref(false);
const asking = ref<"" | "join" | "leave">("");
onMounted(refresh);
watch(
  () => [shared.value?.computer, shared.value?.readable, shared.value?.mode],
  () => {
    const s = shared.value;
    if (!s) return;
    form.computer = s.computer;
    if (s.mode !== "off") form.readable = s.readable;
  },
  { immediate: true },
);
const s = computed(() => shared.value);
const time = (at: string): string => (at ? d(new Date(at), "datetime") : "–");
/** the last changes cannot be written into the folder now, or that was tried in vain: leaving is asked with that in mind */
const unwritten = computed(() => s.value?.mode === "working" && (s.value.unreachable || !!s.value.held || s.value.problem_code === "shared_not_left"));
const waits = computed(() => busy.value || !!s.value?.busy);

async function start(): Promise<void> {
  differ.value = !s.value?.has_key && form.passphrase !== form.repeat;
  if (differ.value) return;
  await run(() => ask("start", { computer: form.computer, readable: form.readable, passphrase: form.passphrase || null }));
  Object.assign(form, { passphrase: "", repeat: "" });
}
async function join(): Promise<void> {
  asking.value = "";
  await run(() => ask("join", { computer: form.computer, passphrase: form.passphrase }));
  form.passphrase = "";
}
async function leave(): Promise<void> {
  asking.value = "";
  await run(() => ask("leave", { anyway: unwritten.value }));
}
</script>

<template>
  <div v-if="s" class="stack">
    <p class="muted">{{ t("shared.intro") }}</p>
    <ErrorNote :error="error" />
    <p v-if="s.problem && !s.busy" class="note error" role="alert">{{ s.problem }}</p>

    <section v-if="s.mode === 'off' && (!s.folder || s.folder_problem)" class="card stack">
      <h2>{{ t("shared.pick.title") }}</h2>
      <p v-if="s.folder_problem" class="note warn">{{ s.folder_problem }}</p>
      <p>{{ t("shared.pick.how") }}</p>
      <p>{{ t("shared.pick.where") }}</p>
    </section>

    <form v-else-if="s.mode === 'off' && s.found" class="card stack" @submit.prevent="asking = 'join'">
      <h2>{{ t("shared.join.title") }}</h2>
      <code class="path">{{ s.folder }}</code>
      <p>{{ t("shared.join.text", [s.found.computer, time(s.found.at)]) }}</p>
      <div class="fields">
        <label class="field">
          <span>{{ t("shared.computer") }}</span>
          <input v-model="form.computer" required maxlength="200" />
        </label>
        <label class="field">
          <span>{{ t("shared.key") }}</span>
          <input v-model="form.passphrase" type="password" autocomplete="off" required />
          <small>{{ t("shared.join.keyHint") }}</small>
        </label>
      </div>
      <div class="actions">
        <button v-if="!asking" class="primary" type="submit" :disabled="waits">{{ t("shared.join.do") }}</button>
        <ConfirmBox v-else :text="t('shared.join.sure')" :yes="t('shared.join.do')" danger @yes="join" @no="asking = ''" />
      </div>
    </form>

    <form v-else-if="s.mode === 'off'" class="card stack" @submit.prevent="start">
      <h2>{{ t("shared.start.title") }}</h2>
      <code class="path">{{ s.folder }}</code>
      <p>{{ t("shared.start.text") }}</p>
      <div class="fields">
        <label class="field">
          <span>{{ t("shared.computer") }}</span>
          <input v-model="form.computer" required maxlength="200" />
          <small>{{ t("shared.computerHint") }}</small>
        </label>
        <template v-if="!s.has_key">
          <label class="field">
            <span>{{ t("shared.start.newKey", [s.min_key]) }}</span>
            <input v-model="form.passphrase" type="password" autocomplete="new-password" :minlength="s.min_key" required />
            <small>{{ t("shared.start.keyHint") }}</small>
          </label>
          <label class="field">
            <span>{{ t("shared.start.repeat") }}</span>
            <input v-model="form.repeat" type="password" autocomplete="new-password" required />
          </label>
        </template>
      </div>
      <p v-if="s.has_key">{{ t("shared.start.hasKey") }}</p>
      <label class="check"><input v-model="form.readable" type="checkbox" /> <span>{{ t("shared.readable") }}</span></label>
      <p class="note" :class="{ warn: form.readable }">{{ form.readable ? t("shared.readableOn") : t("shared.readableOff") }}</p>
      <p v-if="differ" class="note error" role="alert">{{ t("shared.start.differ") }}</p>
      <div class="actions"><button class="primary" type="submit" :disabled="waits">{{ t("shared.start.do") }}</button></div>
    </form>

    <template v-else>
      <section class="card stack">
        <h2>{{ t("shared.now.title") }}</h2>
        <code class="path">{{ s.folder }}</code>
        <p>{{ s.mode === "working" ? t("shared.now.working") : t("shared.now.reading") }}</p>
        <p>{{ t("shared.now.state", [s.by, time(s.at)]) }}</p>
        <p v-if="s.waiting" class="note warn">{{ t("shared.now.waiting", s.waiting) }}</p>
        <div v-if="s.mode === 'working'" class="actions">
          <button type="button" :disabled="waits" @click="run(() => ask('release'))">{{ t("shared.release") }}</button>
        </div>
      </section>
      <form v-if="s.reason === 'key'" class="card stack" @submit.prevent="join">
        <h2>{{ t("shared.newKey.title") }}</h2>
        <p>{{ t("shared.newKey.text") }}</p>
        <div class="fields">
          <label class="field">
            <span>{{ t("shared.key") }}</span>
            <input v-model="form.passphrase" type="password" autocomplete="off" required />
          </label>
        </div>
        <div class="actions"><button class="primary" type="submit" :disabled="waits">{{ t("shared.newKey.do") }}</button></div>
      </form>
      <form v-if="s.mode === 'working'" class="card stack" @submit.prevent="run(() => changeShared({ computer: form.computer, readable: form.readable }))">
        <h2>{{ t("shared.change.title") }}</h2>
        <div class="fields">
          <label class="field">
            <span>{{ t("shared.computer") }}</span>
            <input v-model="form.computer" required maxlength="200" />
          </label>
        </div>
        <label class="check"><input v-model="form.readable" type="checkbox" /> <span>{{ t("shared.readable") }}</span></label>
        <p class="note" :class="{ warn: form.readable }">{{ form.readable ? t("shared.readableOn") : t("shared.readableOff") }}</p>
        <div class="actions"><button type="submit" :disabled="waits">{{ t("common.save") }}</button></div>
      </form>
      <section class="card stack">
        <h2>{{ t("shared.leave.title") }}</h2>
        <p>{{ t("shared.leave.text") }}</p>
        <div class="actions">
          <button v-if="asking !== 'leave'" type="button" :disabled="waits" @click="asking = 'leave'">{{ t("shared.leave.do") }}</button>
          <ConfirmBox v-else :text="t(unwritten ? 'shared.leave.sureUnwritten' : 'shared.leave.sure')" :yes="t('shared.leave.do')" danger @yes="leave" @no="asking = ''" />
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.fields {
  align-items: start; /* the hints below the fields differ in length */
}
.path {
  overflow-wrap: anywhere;
  user-select: all;
}
</style>
