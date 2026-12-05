<script setup lang="ts">
/** Support / Revenue: planned, not connected. No numbers, no actions. */
import { computed } from 'vue'

import { useAppLocale } from '@/composables/useAppLocale'
import AdminPageHeader from '@/features/admin/components/AdminPageHeader.vue'
import StatusPill from '@/features/admin/components/StatusPill.vue'

const props = defineProps<{ kind: 'support' | 'revenue' }>()
const { t } = useAppLocale()
const title = computed(() => (props.kind === 'support' ? t('admNavSupport') : t('admNavRevenue')))
const intro = computed(() => (props.kind === 'support' ? t('admSupportIntro') : t('admRevenueIntro')))
</script>

<template>
  <AdminPageHeader :eyebrow="t('admGroupManagement')" :title="title">
    <StatusPill tone="planned">{{ t('admPlanned') }}</StatusPill>
  </AdminPageHeader>
  <section class="adm-panel" :data-testid="`planned-${kind}`">
    <p>{{ intro }}</p>
    <p class="adm-note" style="margin-top: 12px">{{ t('admPlannedNote') }}</p>
  </section>
</template>
