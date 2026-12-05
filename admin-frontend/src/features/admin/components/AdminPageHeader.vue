<script setup lang="ts">
defineProps<{ eyebrow?: string; title: string; intro?: string }>()
</script>

<template>
  <header class="adm-head">
    <div>
      <slot name="before" />
      <p v-if="eyebrow" class="adm-eyebrow">{{ eyebrow }}</p>
      <h1 class="adm-h1">{{ title }}</h1>
      <p v-if="intro" class="adm-intro">{{ intro }}</p>
    </div>
    <slot />
  </header>
</template>
