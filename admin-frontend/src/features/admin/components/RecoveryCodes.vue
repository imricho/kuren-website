<script setup lang="ts">
/**
 * Recovery codes shown once (after enrolling or regenerating): Copy, Download .txt, and an
 * "I have saved these codes" acknowledgement that must be ticked before Continue.
 */
import { computed, ref, useId } from 'vue'

import { useAppLocale } from '@/composables/useAppLocale'

import { formatInstant } from '../format'
import { copyText, downloadText, recoveryCodesText } from '../mfa'

const props = defineProps<{ codes: readonly string[]; email: string; continueLabel: string }>()
const emit = defineEmits<{ continue: [] }>()
const { t, locale } = useAppLocale()
const id = useId()

const saved = ref(false)
const showRequired = ref(false)
const status = ref<{ tone: 'ok' | 'error'; text: string } | null>(null)

const fileText = computed(() =>
  recoveryCodesText(
    props.codes,
    t('admMfaCodesFileTitle', { email: props.email }),
    t('admMfaCodesFileNote', { time: formatInstant(new Date().toISOString(), locale.value) }),
  ),
)

async function copy() {
  const ok = await copyText(props.codes.join('\n'))
  status.value = ok ? { tone: 'ok', text: t('admMfaCopied') } : { tone: 'error', text: t('admMfaCopyFailed') }
}

function download() {
  const ok = downloadText('temuvibe-admin-recovery-codes.txt', fileText.value)
  if (!ok) status.value = { tone: 'error', text: t('admMfaCopyFailed') }
}

function onContinue() {
  if (!saved.value) {
    showRequired.value = true
    return
  }
  emit('continue')
}
</script>

<template>
  <div class="adm-codes" data-testid="recovery-codes">
    <ol class="adm-codes-list" :aria-label="t('admMfaCodesListLabel')">
      <li v-for="code in codes" :key="code"><code>{{ code }}</code></li>
    </ol>
    <div class="adm-codes-actions">
      <button type="button" class="adm-btn" data-action="copy-codes" @click="copy">{{ t('admMfaCopyCodes') }}</button>
      <button type="button" class="adm-btn" data-action="download-codes" @click="download">{{ t('admMfaDownloadCodes') }}</button>
      <span role="status" aria-live="polite" class="adm-small" :class="status?.tone === 'error' ? 'adm-field-error' : 'adm-muted'">{{ status?.text ?? '' }}</span>
    </div>
    <label class="adm-check">
      <input
        v-model="saved"
        type="checkbox"
        name="saved"
        :aria-invalid="showRequired && !saved ? 'true' : undefined"
        :aria-describedby="showRequired && !saved ? `${id}-saved-err` : undefined"
      />
      <span>{{ t('admMfaSavedCheck') }}</span>
    </label>
    <p v-if="showRequired && !saved" :id="`${id}-saved-err`" class="adm-field-error" role="alert">{{ t('admMfaSavedRequired') }}</p>
    <p>
      <button type="button" class="adm-btn adm-btn--primary" data-action="continue" :aria-disabled="saved ? undefined : 'true'" @click="onContinue">
        {{ continueLabel }}
      </button>
    </p>
  </div>
</template>
