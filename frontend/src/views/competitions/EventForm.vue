<script setup lang="ts">
// The fields of a competition: name, days, venue, kind and level (the club's lists), group (and in the
// administration department, results on the website), note. The administration and the coach's link use it.
import { ref } from "vue";
import { useI18n } from "vue-i18n";

import type { Option } from "../../structure";
import { look } from "../../theme";
import { kindLabel, levelLabel } from "./labels";

export interface EventInput {
  name: string;
  start_date: string;
  end_date: string | null;
  place: string;
  kind: string;
  level: string;
  department_id: number | null;
  group_id: number | null;
  results_public: boolean;
  note: string;
}

const props = defineProps<{
  value: EventInput;
  kinds: string[];
  levels: string[];
  groups: Option[];
  departments?: Option[];
  admin?: boolean;
  busy?: boolean;
}>();
const emit = defineEmits<{ save: [EventInput]; cancel: [] }>();
const { t } = useI18n();
const f = ref<EventInput>({ ...props.value }); // the form is made anew each time it opens (v-if)

const withOld = (list: string[], old: string) => (old && !list.includes(old) ? [...list, old] : list);
function submit(): void {
  emit("save", { ...f.value, end_date: f.value.end_date || null, name: f.value.name.trim() });
}
</script>

<template>
  <form class="card stack" @submit.prevent="submit">
    <div class="fields">
      <label class="field wide"><span>{{ t("competitions.eventName") }}</span><input v-model="f.name" required maxlength="200" /></label>
      <label class="field"><span>{{ t("competitions.firstDay") }}</span><input v-model="f.start_date" type="date" required /></label>
      <label class="field"><span>{{ t("competitions.lastDay") }}</span><input v-model="f.end_date" type="date" :min="f.start_date" /></label>
      <label class="field"><span>{{ t("competitions.venue") }}</span><input v-model="f.place" maxlength="200" /></label>
      <label class="field">
        <span>{{ t("competitions.kind") }}</span>
        <select v-model="f.kind">
          <option value="">–</option>
          <option v-for="k in withOld(kinds, value.kind)" :key="k" :value="k">{{ kindLabel(t, k) }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("competitions.level") }}</span>
        <select v-model="f.level">
          <option value="">–</option>
          <option v-for="k in withOld(levels, value.level)" :key="k" :value="k">{{ levelLabel(t, k) }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t("competitions.group") }}</span>
        <select v-model="f.group_id" :required="!admin">
          <option v-if="admin" :value="null">–</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.label }}</option>
        </select>
      </label>
      <label v-if="departments" class="field">
        <span>{{ t("competitions.department") }}</span>
        <select v-model="f.department_id">
          <option :value="null">{{ t("competitions.departmentOfGroup") }}</option>
          <option v-for="d in departments" :key="d.id" :value="d.id">{{ d.label }}</option>
        </select>
      </label>
    </div>
    <label v-if="admin" class="field"><span>{{ t("competitions.note") }}</span><textarea v-model="f.note" rows="2" maxlength="1000" /></label>
    <label v-if="admin && !look.local" class="check"><input v-model="f.results_public" type="checkbox" /> {{ t("competitions.resultsPublic") }}</label>
    <div class="actions">
      <button class="primary" type="submit" :disabled="busy">{{ t("common.save") }}</button>
      <button type="button" @click="emit('cancel')">{{ t("common.cancel") }}</button>
    </div>
  </form>
</template>

<style scoped>
.wide {
  grid-column: 1 / -1;
}
</style>
