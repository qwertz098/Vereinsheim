<script setup lang="ts">
// The API reference, generated from the server's OpenAPI description (every command, its route and its fields).
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";

interface Operation {
  operationId: string;
  summary?: string;
  tags?: string[];
  parameters?: { name: string; in: string; required?: boolean }[];
  requestBody?: { content: Record<string, { schema: { $ref?: string } }> };
}
interface Spec {
  paths: Record<string, Record<string, Operation>>;
  components?: { schemas?: Record<string, { properties?: Record<string, unknown>; required?: string[] }> };
}

const { t } = useI18n();
const spec = ref<Spec | null>(null);
const filter = ref("");
const { error, run } = useAction();

onMounted(() =>
  run(async () => {
    const response = await fetch("/api/openapi.json", { credentials: "same-origin" });
    spec.value = (await response.json()) as Spec;
  }),
);

function bodyFields(op: Operation): string[] {
  const schemaRef = Object.values(op.requestBody?.content ?? {})[0]?.schema.$ref;
  const schema = schemaRef ? spec.value?.components?.schemas?.[schemaRef.split("/").pop() ?? ""] : undefined;
  return Object.keys(schema?.properties ?? {}).map((name) => (schema?.required?.includes(name) ? `${name}*` : name));
}

const operations = computed(() => {
  const q = filter.value.trim().toLowerCase();
  const out: { method: string; path: string; op: Operation; fields: string[] }[] = [];
  for (const [path, methods] of Object.entries(spec.value?.paths ?? {})) {
    for (const [method, op] of Object.entries(methods)) {
      const text = `${op.operationId} ${op.summary ?? ""} ${path}`.toLowerCase();
      if (q && !text.includes(q)) continue;
      const params = (op.parameters ?? []).map((p) => (p.required ? `${p.name}*` : p.name));
      out.push({ method: method.toUpperCase(), path, op, fields: [...params, ...bodyFields(op)] });
    }
  }
  return out.toSorted((a, b) => a.op.operationId.localeCompare(b.op.operationId));
});
</script>

<template>
  <div class="stack">
    <p class="muted">
      {{ t("settings.api.intro") }} <a href="/api/openapi.json" target="_blank" rel="noopener">openapi.json</a>
    </p>
    <input v-model="filter" type="search" :placeholder="t('settings.api.filter')" />
    <ErrorNote :error="error" />
    <div v-for="item in operations" :key="item.op.operationId" class="card op">
      <div class="route">
        <code class="method">{{ item.method }}</code>
        <code>{{ item.path }}</code>
        <span class="muted name">{{ item.op.operationId }}</span>
      </div>
      <p>{{ item.op.summary }}</p>
      <p v-if="item.fields.length" class="muted fields">{{ t("settings.api.fields") }}: {{ item.fields.join(", ") }}</p>
    </div>
  </div>
</template>

<style scoped>
.op p {
  margin: 6px 0 0;
}
.route {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.route code {
  min-width: 0;
  overflow-wrap: anywhere; /* long paths (/api/v1/public/homepage/coach/…) wrap on a phone */
}
.method {
  font-weight: 600;
  color: var(--accent-text);
}
.name {
  margin-left: auto;
  font-size: 0.85rem;
}
.fields {
  font-size: 0.85rem;
}
</style>
