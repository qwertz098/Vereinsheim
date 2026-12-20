<script setup lang="ts">
// Main contact and deputy of a level; what the level leaves empty comes from above (shown as inherited).
import { useI18n } from "vue-i18n";

import type { Contacts, PersonRef } from "../types";
import MemberPicker from "./MemberPicker.vue";

defineProps<{ contacts: Contacts }>();
const emit = defineEmits<{ change: [body: { contact_member_id?: number; deputy_member_id?: number }] }>();
const { t } = useI18n();

function describe(p: PersonRef | null): string {
  if (!p) return t("structure.nobody");
  return p.source === "own" ? p.name : t("structure.inherited", [p.name, t(`structure.from.${p.source}`)]);
}
</script>

<template>
  <div class="persons">
    <MemberPicker
      :label="t('structure.contact')"
      :current="describe(contacts.contact)"
      :clearable="contacts.own_contact_member_id !== null"
      @pick="(m) => emit('change', { contact_member_id: m.id })"
      @clear="emit('change', { contact_member_id: 0 })"
    />
    <MemberPicker
      :label="t('structure.deputy')"
      :current="describe(contacts.deputy)"
      :clearable="contacts.own_deputy_member_id !== null"
      @pick="(m) => emit('change', { deputy_member_id: m.id })"
      @clear="emit('change', { deputy_member_id: 0 })"
    />
  </div>
</template>

<style scoped>
.persons {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
}
</style>
