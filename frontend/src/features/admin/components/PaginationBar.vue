<script setup lang="ts">
import { computed } from 'vue'

import { useAppLocale } from '@/composables/useAppLocale'

import { formatNumber } from '../format'

const props = defineProps<{ page: number; pageSize: number; total: number }>()
const emit = defineEmits<{ change: [page: number] }>()
const { t, locale } = useAppLocale()

const pages = computed(() => Math.max(1, Math.ceil(props.total / Math.max(1, props.pageSize))))
const first = computed(() => (props.total ? (props.page - 1) * props.pageSize + 1 : 0))
const last = computed(() => Math.min(props.total, props.page * props.pageSize))
const n = (v: number) => formatNumber(v, locale.value)
</script>

<template>
  <nav class="adm-pager" :aria-label="t('admPagination')">
    <span role="status">{{ t('admShowing', { from: n(first), to: n(last), total: n(total) }) }}</span>
    <div class="adm-pager-buttons">
      <button type="button" class="adm-btn adm-btn--small" data-action="prev" :disabled="page <= 1" @click="emit('change', page - 1)">{{ t('admPrev') }}</button>
      <span>{{ t('admPageOf', { page: n(page), pages: n(pages) }) }}</span>
      <button type="button" class="adm-btn adm-btn--small" data-action="next" :disabled="page >= pages" @click="emit('change', page + 1)">{{ t('admNext') }}</button>
    </div>
  </nav>
</template>
