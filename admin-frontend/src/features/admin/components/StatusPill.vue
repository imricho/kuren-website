<script setup lang="ts">
/** Status pill: mint = ok, gold = warning, lilac = planned/unavailable, rose = issue. Text always states the status. */
defineProps<{ tone?: 'ok' | 'warning' | 'planned' | 'issue' }>()
</script>

<template>
  <span class="adm-pill" :class="tone && tone !== 'ok' ? `adm-pill--${tone}` : undefined"><slot /></span>
</template>
