<script setup lang="ts">
// Main contact and deputy of a level. What the level leaves empty comes from above and is shown as inherited.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import type { Contacts, PersonRef } from "../types";
import MemberPicker from "./MemberPicker.vue";

const props = defineProps<{ contacts: Contacts; top?: boolean }>();
const emit = defineEmits<{ change: [body: { contact_member_id?: number | null; deputy_member_id?: number | null }] }>();
const { t } = useI18n();
const editing = ref<"contact" | "deputy" | null>(null);

function own(role: "contact" | "deputy"): boolean {
  return (role === "contact" ? props.contacts.own_contact_member_id : props.contacts.own_deputy_member_id) !== null;
}

function person(role: "contact" | "deputy"): PersonRef | null {
  return role === "contact" ? props.contacts.contact : props.contacts.deputy;
}

function set(role: "contact" | "deputy", id: number | null): void {
  emit("change", role === "contact" ? { contact_member_id: id } : { deputy_member_id: id });
  editing.value = null;
}
</script>

<template>
  <dl class="persons">
    <div v-for="role in ['contact', 'deputy'] as const" :key="role" class="person">
      <dt>{{ t(`structure.${role}`) }}</dt>
      <dd>
        <template v-if="editing !== role">
          <span v-if="person(role)" :class="{ inherited: !own(role) }">
            {{ person(role)?.name }}
            <span v-if="!own(role)" class="muted">({{ t(`structure.from.${person(role)?.source}`) }})</span>
          </span>
          <span v-else class="muted">{{ t("structure.nobody") }}</span>
          <button type="button" class="small" @click="editing = role">{{ t("common.change") }}</button>
          <button v-if="own(role)" type="button" class="small" @click="set(role, null)">
            {{ top ? t("common.remove") : t("structure.inheritAgain") }}
          </button>
        </template>
        <div v-else class="edit">
          <MemberPicker :label="t(`structure.${role}`)" @pick="(m) => set(role, m.id)" />
          <button type="button" class="small" @click="editing = null">{{ t("common.cancel") }}</button>
        </div>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.persons {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px 16px;
  margin: 0;
}
dt {
  font-size: 0.85rem;
  color: var(--muted);
}
dd {
  margin: 2px 0 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.inherited {
  font-style: italic;
}
.edit {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  width: 100%;
}
.edit > :first-child {
  flex: 1;
}
/* the role stands above already */
.edit :deep(label.field > span) {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
button.small {
  min-height: 28px;
  padding: 0 8px;
  font-size: 0.85rem;
}
@media (pointer: coarse) {
  button.small {
    min-height: 40px;
  }
}
</style>
