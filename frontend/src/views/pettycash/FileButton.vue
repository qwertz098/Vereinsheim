<script setup lang="ts">
// A file of the petty cash (cash book as Excel, CSV or PDF, receipts as ZIP): the server makes it in the background,
// this button shows the progress, then saves it on a click (browsers allow downloads on a gesture). The file is
// fetched once and kept on the server for an hour at most.
import { onBeforeUnmount, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api, ApiError, fetchFile, saveFile } from "../../api";
import type { Job } from "../messages/types";

// `download`: where the finished file is fetched (the petty cash's by default; competitions use the same button)
const props = withDefaults(defineProps<{ path: string; body: Record<string, unknown>; label: string; download?: string }>(), {
  download: "/pettycash/downloads",
});
const emit = defineEmits<{ error: [unknown] }>();
const { t } = useI18n();
const job = ref<(Job & { target_id: number }) | null>(null);
let timer: ReturnType<typeof setTimeout> | undefined;
onBeforeUnmount(() => clearTimeout(timer));

function follow(id: number): void {
  timer = setTimeout(async () => {
    try {
      job.value = await api.get<Job & { target_id: number }>(`/jobs/${id}`);
    } catch (err) {
      job.value = null;
      emit("error", err);
      return;
    }
    if (job.value.status === "queued" || job.value.status === "running") follow(id);
    else if (job.value.status !== "done") {
      emit("error", new ApiError(500, job.value.error_code || "internal", job.value.error));
      job.value = null;
    }
  }, 500);
}
async function ask(): Promise<void> {
  try {
    job.value = await api.post<Job & { target_id: number }>(props.path, props.body);
    follow(job.value.id);
  } catch (err) {
    emit("error", err);
  }
}
async function save(): Promise<void> {
  if (!job.value) return;
  const target = job.value.target_id;
  job.value = null;
  try {
    saveFile(await fetchFile(`${props.download}/${target}`));
  } catch (err) {
    emit("error", err);
  }
}
</script>

<template>
  <button v-if="!job" type="button" @click="ask">{{ label }}</button>
  <span v-else-if="job.status !== 'done'" class="muted making" role="status">{{ t("pettycash.files.making", [job.done, job.total]) }}</span>
  <button v-else type="button" class="primary" @click="save">{{ t("pettycash.files.save", [label]) }}</button>
</template>

<style scoped>
.making {
  align-self: center;
}
</style>
