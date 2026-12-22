<script setup lang="ts">
// The member's account on the member page: the claims they pay with their state, claims of the family's payer that
// include them, further claims waiting for a run, and what is owed or held as credit. A claim opens its history.
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";

import { api } from "../../api";
import ErrorNote from "../../components/ErrorNote.vue";
import { useAction } from "../../composables";
import { formatDay } from "../../dates";
import { money } from "../../money";
import ClaimPanel from "./ClaimPanel.vue";
import type { Claim } from "./payments";
import { periodLabel } from "./payments";

interface Account {
  claims: Claim[];
  covered: Claim[];
  pending: { id: number; kind: string; amount_cents: number; note: string; created_at: string }[];
  owed_cents: number;
  credit_cents: number;
}

const props = defineProps<{ memberId: number }>();
const { t, locale } = useI18n();
const account = ref<Account | null>(null);
const openId = ref<number | null>(null);
const { error, run } = useAction();
const day = (iso: string) => formatDay(iso, locale.value);

const load = () => run(async () => (account.value = await api.get<Account>(`/members/${props.memberId}/account`)));
onMounted(load);
</script>

<template>
  <section v-if="account && (account.claims.length || account.covered.length || account.pending.length)" class="card stack account">
    <h2>{{ t("payments.account.title") }}</h2>
    <p class="sums">
      <span>{{ t("payments.account.owed") }} <b class="num">{{ money(account.owed_cents, locale) }}</b></span>
      <span v-if="account.credit_cents">{{ t("payments.credit") }} <b class="num">{{ money(account.credit_cents, locale) }}</b></span>
    </p>
    <ClaimPanel v-if="openId" :item-id="openId" :owed-of-payer="account.claims" @changed="load" @close="openId = null" />
    <table v-if="account.claims.length" class="list">
      <tbody>
        <tr v-for="c in account.claims" :key="c.item_id">
          <td><a href="#" @click.prevent="openId = c.item_id">{{ periodLabel(c, day) }}</a></td>
          <td :data-label="t('payments.amount')" class="num">{{ money(c.amount_cents, locale) }}</td>
          <td :data-label="t('payments.open')" class="num">{{ money(c.open_cents, locale) }}</td>
          <td>
            <span class="state" :class="c.state">{{ t(`payments.state.${c.state}`) }}</span>
            <span v-if="c.overdue" class="warn small overdue">{{ t("payments.overdue") }}</span>
          </td>
        </tr>
      </tbody>
    </table>
    <template v-if="account.covered.length">
      <h3>{{ t("payments.account.covered") }}</h3>
      <ul class="small plain-list">
        <li v-for="c in account.covered" :key="c.item_id">
          {{ periodLabel(c, day) }} · {{ c.payer_name }} · <span class="state" :class="c.state">{{ t(`payments.state.${c.state}`) }}</span>
        </li>
      </ul>
    </template>
    <template v-if="account.pending.length">
      <h3>{{ t("payments.further.title") }}</h3>
      <ul class="small plain-list">
        <li v-for="p in account.pending" :key="p.id">
          {{ p.kind === "return_fee" ? t("payments.further.returnFee", [p.note]) : p.note }} · {{ money(p.amount_cents, locale) }}
        </li>
      </ul>
    </template>
  </section>
  <ErrorNote :error="error" />
</template>

<style scoped>
.sums {
  display: flex;
  gap: 16px;
  margin: 0;
}
.small {
  font-size: 0.9rem;
}
.warn {
  color: var(--warn);
}
.plain-list {
  margin: 0;
  padding-left: 1.2em;
}
</style>
