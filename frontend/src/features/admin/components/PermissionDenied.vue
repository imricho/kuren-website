<script setup lang="ts">
import { useAppLocale } from '@/composables/useAppLocale'

const { t } = useAppLocale()
</script>

<template>
  <section class="adm-panel" data-testid="adm-denied" aria-labelledby="adm-denied-title">
    <h2 id="adm-denied-title">{{ t('admDeniedTitle') }}</h2>
    <p class="adm-intro" style="margin-top: 6px">{{ t('admDeniedBody') }}</p>
  </section>
</template>
