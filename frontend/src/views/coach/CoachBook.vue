<script setup lang="ts">
// The address book of the coach's groups: names and roles; phone and e-mail (also of guardians and emergency
// contacts) of members who agreed (consent "contact details for coaches"). Contacts go to the phone as vCards.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { downloadPost } from "./download";
import type { CoachAuth, CoachStart } from "./types";

interface Contact {
  kind: string;
  name: string;
  relation: string;
  phone: string;
  email: string;
}
interface Person {
  member_id: number;
  name: string;
  role: string;
  shared: boolean;
  phone: string;
  email: string;
  contacts: Contact[];
}
interface Book {
  topic_set: boolean;
  groups: { id: number; name: string; people: Person[] }[];
}

const props = defineProps<{ auth: CoachAuth; start: CoachStart }>();
const { t } = useI18n();
const book = ref<Book | null>(null);
const { error, run } = useAction();

const load = () =>
  run(async () => {
    book.value = await api.post<Book>("/public/coach/book", { ...props.auth });
  });

const vcard = (group_id: number | null, member_id: number | null = null) =>
  run(() => downloadPost("/public/coach/vcard", { ...props.auth, group_id, member_id }, "contacts.vcf"));

const tel = (phone: string) => `tel:${phone.replace(/[^0-9+]/g, "")}`;

onMounted(load);
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <p class="muted">{{ book?.topic_set ? t("coachApp.bookIntro") : t("coachApp.bookNoTopic") }}</p>
    <section v-for="g in book?.groups ?? []" :key="g.id" class="card stack">
      <div class="head">
        <h2>{{ g.name }}</h2>
        <button v-if="g.people.some((p) => p.shared)" type="button" @click="vcard(g.id)">{{ t("coachApp.saveAll") }}</button>
      </div>
      <ul class="book">
        <li v-for="p in g.people" :key="p.member_id">
          <div class="who">
            <strong>{{ p.name }}</strong>
            <small v-if="p.role !== 'participant'" class="muted role">{{ t(`members.roles.${p.role}`) }}</small>
          </div>
          <div v-if="p.shared" class="ways">
            <a v-if="p.phone" :href="tel(p.phone)">{{ p.phone }}</a>
            <a v-if="p.email" :href="`mailto:${p.email}`">{{ p.email }}</a>
            <div v-for="c in p.contacts" :key="c.name + c.phone" class="contact">
              <span class="muted">{{ t(`members.kinds.${c.kind}`) }}: {{ c.name }}</span>
              <a v-if="c.phone" :href="tel(c.phone)">{{ c.phone }}</a>
              <a v-if="c.email" :href="`mailto:${c.email}`">{{ c.email }}</a>
            </div>
            <button v-if="p.phone || p.email || p.contacts.length" type="button" class="small" @click="vcard(g.id, p.member_id)">{{ t("coachApp.saveContact") }}</button>
          </div>
          <span v-else class="muted small">{{ t("coachApp.nameOnly") }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.book {
  list-style: none;
  margin: 0;
  padding: 0;
}
.book li {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere;
}
.ways {
  display: grid;
  gap: 2px;
  justify-items: start;
}
.contact {
  display: grid;
  gap: 2px;
}
.small {
  font-size: 0.85rem;
}
.role {
  margin-left: 6px;
}
</style>
