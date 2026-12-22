<script setup lang="ts">
// The own access: how this device is signed in, choosing or changing the password, signing out here or elsewhere.
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import type { Access } from "./types";

defineProps<{ busy: boolean }>();
const emit = defineEmits<{ changed: []; signOut: [] }>();
const { t, locale } = useI18n();
const { error, busy: working, run } = useAction();
const access = ref<Access | null>(null);
const form = ref({ login: "", old: "", password: "", repeat: "" });
const saved = ref(false);
const differ = computed(() => form.value.repeat !== "" && form.value.repeat !== form.value.password);

function take(a: Access): void {
  access.value = a;
  form.value = { login: a.login, old: "", password: "", repeat: "" };
}
onMounted(() => run(async () => take(await api.get<Access>("/public/my/access"))));
const save = () =>
  run(async () => {
    saved.value = false;
    const f = form.value;
    try {
      take(await api.put<Access>("/public/my/access", { login: f.login.trim(), new_password: f.password, old_password: access.value?.needs_old ? f.old : null }));
    } catch (err) {
      // the hour after the link by e-mail is over: the field for the current password appears, what was typed stays
      if (err instanceof ApiError && err.code === "ma_old_password" && access.value) access.value.needs_old = true;
      throw err;
    }
    saved.value = true;
    emit("changed"); // the start no longer suggests a password
  });
const endOthers = () => run(async () => {
  const a = await api.post<Access>("/public/my/access/others");
  if (access.value) access.value = a;
});
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.access") }}</h1>
    <ErrorNote :error="error" />
    <template v-if="access">
      <section class="card stack">
        <h2>{{ t("my.device") }}</h2>
        <p>{{ t(`my.via.${access.via}`) }} <template v-if="access.link_until">{{ t("my.linkUntil", [formatDay(access.link_until, locale)]) }}</template></p>
        <p v-if="access.via === 'link'" class="muted">{{ t("my.linkSecret") }}</p>
        <p v-if="access.others">{{ t("my.others", { n: access.others }, access.others) }}</p>
        <div class="actions">
          <button type="button" :disabled="busy" @click="emit('signOut')">{{ t("my.signOut") }}</button>
          <button v-if="access.others" type="button" :disabled="working" @click="endOthers">{{ t("my.signOutOthers") }}</button>
        </div>
      </section>
      <form v-if="access.can_login" class="card stack" @submit.prevent="save">
        <h2>{{ access.password ? t("my.changePassword") : t("my.choosePassword") }}</h2>
        <label class="field"><span>{{ t("my.chooseLogin") }}</span><input v-model="form.login" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" inputmode="email" required maxlength="200" /></label>
        <p class="muted">{{ t("my.loginHint") }}</p>
        <template v-if="access.needs_old">
          <label class="field"><span>{{ t("my.oldPassword") }}</span><input v-model="form.old" type="password" autocomplete="current-password" required maxlength="200" /></label>
          <p class="muted">{{ t(access.mail ? "my.forgotOld" : "my.forgotOldAsk") }}</p>
        </template>
        <label class="field"><span>{{ t("my.newPassword") }}</span><input v-model="form.password" type="password" autocomplete="new-password" required :minlength="access.min_password" maxlength="200" /></label>
        <p class="muted">{{ t("my.passwordHint", [access.min_password]) }}</p>
        <label class="field"><span>{{ t("common.repeatPassword") }}</span><input v-model="form.repeat" type="password" autocomplete="new-password" required maxlength="200" :aria-invalid="differ" /></label>
        <p v-if="differ" class="note error" role="alert">{{ t("common.passwordsDiffer") }}</p>
        <p v-if="saved" class="note ok" role="status">{{ t("my.passwordSaved") }}</p>
        <div class="actions"><button type="submit" class="primary" :disabled="working || form.repeat !== form.password">{{ t("common.save") }}</button></div>
      </form>
    </template>
  </div>
</template>
