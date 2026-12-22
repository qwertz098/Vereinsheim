<script setup lang="ts">
// One training: when and where, cancelled or not, "cannot come" with one tap, what was entered, and the plan if the
// coach opened it.
import { computed, ref, useId } from "vue";
import { useI18n } from "vue-i18n";

import { dayParts } from "../../site/dates";
import MyPlan from "./MyPlan.vue";
import type { MySession } from "./training";

const props = defineProps<{ session: MySession; member: number; name?: string; busy?: boolean }>();
const emit = defineEmits<{ tell: [absent: boolean] }>();
const { t, locale } = useI18n();
const plan = ref(false);
const id = useId(); // the buttons of many rows sound alike: the day belongs to them
const when = computed(() => `${dayParts(props.session.day, locale.value).full}, ${props.session.start_time}–${props.session.end_time}`);
</script>

<template>
  <article class="session">
    <div class="text">
      <h3>{{ name ? `${name}: ${session.group_name}` : session.group_name }}</h3>
      <p :id="id" class="muted">{{ when }}<template v-if="session.place"> · {{ session.place }}</template></p>
      <p v-if="session.cancelled"><span class="state returned">{{ t("my.training.cancelled") }}</span> {{ session.break_label }}</p>
      <p v-else-if="session.status"><span class="state" :class="session.status === 'present' ? 'paid' : 'open'">{{ t(`my.training.status.${session.status}`) }}</span></p>
      <p v-else-if="session.absent"><span class="state open">{{ t("my.training.told") }}</span></p>
    </div>
    <div class="actions">
      <button v-if="session.may_tell" type="button" :disabled="busy" :aria-describedby="id" @click="emit('tell', !session.absent)">{{ session.absent ? t("my.training.comes") : t("my.training.cannot") }}</button>
      <button v-if="session.plan_id" type="button" :aria-describedby="id" :aria-expanded="plan" @click="plan = !plan">{{ plan ? t("my.training.planHide") : t("my.training.plan") }}</button>
    </div>
    <MyPlan v-if="plan && session.plan_id" class="plan" :member="member" :plan="session.plan_id" />
  </article>
</template>

<style scoped>
.session {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
}
.text {
  flex: 1 1 240px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.text > * {
  margin: 0 0 2px;
}
.actions {
  margin: 0;
}
.plan {
  flex-basis: 100%;
  min-width: 0;
}
</style>
