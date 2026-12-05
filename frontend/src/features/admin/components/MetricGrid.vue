<script setup lang="ts">
import type { Metric } from '@/api/admin'

import MetricCard from './MetricCard.vue'

defineProps<{ metrics: readonly Metric[]; timezone?: string; trackingSince?: string | null; label?: string }>()
</script>

<template>
  <ul class="adm-grid" :aria-label="label">
    <li v-for="m in metrics" :key="m.key">
      <MetricCard :metric="m" :timezone="timezone" :tracking-since="trackingSince" />
    </li>
  </ul>
</template>
