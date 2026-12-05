<script setup lang="ts">
/**
 * Loading skeleton, error with Retry, or "your role does not include this" for one admin
 * resource; renders the default slot once ready.
 */
import type { ApiError } from '@/api/http'
import { useAppLocale } from '@/composables/useAppLocale'

import type { ResourceState } from '../useAdminResource'
import PermissionDenied from './PermissionDenied.vue'

withDefaults(defineProps<{ state: ResourceState; error?: ApiError | null; blocks?: number; errorMessage?: string }>(), { error: null, blocks: 4, errorMessage: undefined })
const emit = defineEmits<{ retry: [] }>()
const { t } = useAppLocale()
</script>

<template>
  <div v-if="state === 'loading'" class="adm-skeleton" role="status" data-testid="adm-loading">
    <span class="sr-only">{{ t('admLoading') }}</span>
    <div class="adm-skeleton-row" aria-hidden="true">
      <div v-for="n in blocks" :key="n" class="adm-skeleton-block" />
    </div>
    <div class="adm-skeleton-block" style="height: 180px" aria-hidden="true" />
  </div>
  <PermissionDenied v-else-if="state === 'denied'" />
  <div v-else-if="state === 'error'" class="adm-alert" role="alert" data-testid="adm-error">
    <span>{{ errorMessage ?? (error?.isNetworkError ? t('admLoadErrorNetwork') : t('admLoadError')) }}</span>
    <button type="button" class="adm-btn" data-action="retry" @click="emit('retry')">{{ t('admRetry') }}</button>
  </div>
  <slot v-else />
</template>
