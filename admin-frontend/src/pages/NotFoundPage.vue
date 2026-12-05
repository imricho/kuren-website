<script setup lang="ts">
import { useAppLocale } from '@/composables/useAppLocale'

const { t } = useAppLocale()
</script>

<template>
  <div class="tv-admin">
    <main class="adm-issue" data-testid="not-found">
      <section class="adm-panel">
        <p class="adm-eyebrow">{{ t('admBadge') }}</p>
        <h1 class="adm-h1">{{ t('admNotFoundTitle') }}</h1>
        <p class="adm-intro">{{ t('admNotFoundBody') }}</p>
        <p><RouterLink :to="{ name: 'admin-overview' }" class="adm-btn adm-btn--primary">{{ t('admNotFoundAction') }}</RouterLink></p>
      </section>
    </main>
  </div>
</template>
