<script setup lang="ts">
// The shifts of tasks the coach leads (module "workhours"): who helped (hours booked) and who did not come.
import { onMounted, ref } from "vue";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import ShiftConfirm from "../workhours/ShiftConfirm.vue";
import type { ShiftToConfirm } from "../workhours/types";
import type { CoachAuth } from "./types";

const props = defineProps<{ auth: CoachAuth }>();
const { error, busy, run } = useAction();
const shifts = ref<ShiftToConfirm[]>([]);

onMounted(() => run(async () => (shifts.value = (await api.post<{ leads: ShiftToConfirm[] }>("/public/coach/workhours/page", { ...props.auth })).leads)));
const confirm = (slotId: number, outcomes: Record<number, string>) =>
  run(async () => {
    shifts.value = (await api.post<{ leads: ShiftToConfirm[] }>("/public/coach/workhours/confirm", { ...props.auth, slot_id: slotId, outcomes })).leads;
  });
</script>

<template>
  <div class="stack">
    <ErrorNote :error="error" />
    <ShiftConfirm :shifts="shifts" :busy="busy" @confirm="confirm" />
  </div>
</template>
