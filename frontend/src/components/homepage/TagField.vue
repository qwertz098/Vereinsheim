<script setup lang="ts">
// The people on a photo, in one line ("3 tagged: Mia, Tom +1"; conventions, multi-select): the list with ticks opens
// on demand, unticking removes a person. People are added by name or as a whole group.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";

import type { Editing } from "../../site/editing";
import type { GroupChoice } from "../../site/types";
import MemberPicker from "../MemberPicker.vue";
import SearchSelect from "../SearchSelect.vue";

export interface TagEntry {
  key: string;
  member_id: number | null;
  name: string;
}

const props = defineProps<{ tags: TagEntry[]; editing: Editing; groups: GroupChoice[]; label: string }>();
const emit = defineEmits<{ add: [memberId: number, name: string]; group: [groupId: number]; remove: [memberId: number | null] }>();
const { t } = useI18n();
const open = ref(false);
const group = ref<number | null>(null);
const shown = computed(() => props.tags.map((x) => x.name || t("homepage.photos.unknownPerson")));
const line = computed(() => {
  if (!shown.value.length) return t("homepage.photos.nobodyTagged");
  const first = shown.value.slice(0, 3).join(", ");
  return shown.value.length > 3 ? `${first} +${shown.value.length - 3}` : first;
});
const tagged = computed(() => props.tags.map((x) => x.member_id).filter((x): x is number => x !== null));

function pickGroup(id: number | null): void {
  if (id !== null) emit("group", id);
  group.value = null;
}
</script>

<template>
  <div class="tag-field">
    <button type="button" class="line" :aria-expanded="open" :title="shown.join(', ')" @click="open = !open">
      <span v-if="tags.length" class="count">{{ t("homepage.photos.tagged", tags.length) }}</span>
      <span class="names" :class="{ muted: !tags.length }">{{ line }}</span>
    </button>
    <div v-if="open" class="panel">
      <ul v-if="tags.length" class="ticks">
        <li v-for="tag in tags" :key="tag.key">
          <label class="check"><input type="checkbox" checked @change="emit('remove', tag.member_id)" /> {{ tag.name || t("homepage.photos.unknownPerson") }}</label>
        </li>
      </ul>
      <MemberPicker :label="label" :placeholder="t('homepage.people.placeholder')" :search="editing.people" :detail="(m) => ('groups' in m ? String(m.groups) : '')" :exclude="tagged" @pick="emit('add', $event.id, `${$event.first_name} ${$event.last_name}`)" />
      <div v-if="groups.length" class="field">
        <span class="small muted">{{ t("homepage.photos.wholeGroup") }}</span>
        <SearchSelect :model-value="group" :options="groups.map((g) => ({ id: g.id, label: g.title }))" :label="t('homepage.photos.wholeGroup')" @update:model-value="pickGroup" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.tag-field {
  min-width: 0;
}
.line {
  display: flex;
  gap: 8px;
  width: 100%;
  justify-content: flex-start;
  overflow: hidden;
}
.count {
  flex: none;
  font-weight: 500;
}
.names {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.panel {
  border: 1px solid var(--line);
  border-top: 0;
  border-radius: 0 0 var(--radius) var(--radius);
  padding: 8px 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ticks {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 220px;
  overflow-y: auto;
}
.small {
  font-size: 0.85rem;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
</style>
