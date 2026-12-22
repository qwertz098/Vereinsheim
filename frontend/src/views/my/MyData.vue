<script setup lang="ts">
// What the club keeps about oneself or a child under 18: read only. Bank data and notes are not here.
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import type { PersonRef, Profile } from "./types";

const props = defineProps<{ people: PersonRef[] }>();
const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, run } = useAction();
const profile = ref<Profile | null>(null);
const who = computed({
  get: () => props.people.find((p) => String(p.id) === route.query.person)?.id ?? props.people[0]?.id ?? 0,
  set: (id: number) => void router.replace({ query: { person: id } }),
});
watch(who, (id) => {
  profile.value = null;
  void run(async () => {
    const p = await api.get<Profile>(`/public/my/people/${id}`);
    if (p.id === who.value) profile.value = p; // not a late answer for somebody chosen before
  });
}, { immediate: true });
const country = computed(() => {
  const code = profile.value?.country ?? "";
  try {
    return code ? (new Intl.DisplayNames(locale.value, { type: "region" }).of(code) ?? code) : "";
  } catch {
    return code;
  }
});
</script>

<template>
  <div class="stack">
    <h1>{{ t("my.tabs.data") }}</h1>
    <label v-if="people.length > 1" class="field">
      <span>{{ t("my.who") }}</span>
      <select v-model.number="who">
        <option v-for="p in people" :key="p.id" :value="p.id">{{ p.first_name }} {{ p.last_name }}</option>
      </select>
    </label>
    <ErrorNote :error="error" />
    <template v-if="profile">
      <section class="card stack">
        <h2>{{ t("my.person") }}</h2>
        <dl>
          <dt>{{ t("my.name") }}</dt><dd>{{ profile.first_name }} {{ profile.last_name }}</dd>
          <dt>{{ t("my.birthDate") }}</dt><dd>{{ formatDay(profile.birth_date, locale) || "–" }}</dd>
          <template v-if="profile.member_no"><dt>{{ t("my.memberNo") }}</dt><dd>{{ profile.member_no }}</dd></template>
          <dt>{{ t("my.since") }}</dt><dd>{{ formatDay(profile.joined_on, locale) }}</dd>
          <template v-if="profile.left_on"><dt>{{ t("my.until") }}</dt><dd>{{ formatDay(profile.left_on, locale) }}</dd></template>
        </dl>
      </section>
      <section class="card stack">
        <h2>{{ t("my.reach") }}</h2>
        <dl>
          <dt>{{ t("my.address") }}</dt>
          <dd>
            <template v-if="profile.street || profile.city">{{ profile.street }}<br />{{ profile.postcode }} {{ profile.city }}<br />{{ country }}</template>
            <template v-else>–</template>
          </dd>
          <dt>{{ t("my.phone") }}</dt><dd>{{ profile.phone || "–" }}</dd>
          <dt>{{ t("my.mail") }}</dt><dd>{{ profile.email || "–" }}</dd>
        </dl>
      </section>
      <section v-if="profile.departments.length || profile.groups.length" class="card stack">
        <h2>{{ t("my.sport") }}</h2>
        <ul>
          <li v-for="d in profile.departments" :key="d.name">{{ d.name }} <span class="muted">({{ t("my.sinceDay", [formatDay(d.since, locale)]) }})</span></li>
          <li v-for="g in profile.groups" :key="`${g.name}-${g.role}`">{{ g.name }} <span class="muted">({{ t(`my.roles.${g.role}`) }})</span></li>
        </ul>
      </section>
      <section v-if="profile.contacts.length" class="card stack">
        <h2>{{ t("my.contacts") }}</h2>
        <div v-for="(c, i) in profile.contacts" :key="i" class="contact">
          <strong>{{ c.name }}</strong> <span class="muted">{{ t(`my.kinds.${c.kind}`) }}<template v-if="c.relation"> · {{ c.relation }}</template></span>
          <div v-if="c.phone || c.email">{{ [c.phone, c.email].filter(Boolean).join(" · ") }}</div>
        </div>
      </section>
      <p v-if="profile.contact_email" class="muted">{{ t("my.wrongMail") }} <a :href="`mailto:${profile.contact_email}`">{{ profile.contact_email }}</a>.</p>
      <p v-else class="muted">{{ t("my.wrong") }}</p>
    </template>
  </div>
</template>

<style scoped>
dl {
  display: grid;
  grid-template-columns: minmax(7em, auto) 1fr;
  gap: 6px 16px;
  margin: 0;
}
dt {
  color: var(--muted);
}
dd,
.contact,
li {
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
}
ul {
  margin: 0;
  padding-left: 1.2em;
}
</style>
