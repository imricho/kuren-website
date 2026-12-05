<script setup lang="ts">
/**
 * Invitation list — the signed-in home. One card per invitation (newest-updated
 * first): name, variant, template, publish status, event date, the public link
 * with a copy button, and Edit / Preview / Responses / Delete. Deleting asks first,
 * naming the invitation and saying its RSVP replies go too. No invitations yet →
 * an empty state that starts the wizard.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import { FOCUS_RING } from '@/components/ui/styles'
import { localizedCatalogText, useAppLocale, type AppMessageKey } from '@/composables/useAppLocale'
import { useToast } from '@/composables/useToast'
import { useConfirm } from '@/features/cms/composables/useConfirm'
import { invitationName, publicUrlOf, publishStateOf, type InvitationPublishState } from '@/features/invitation/catalog'
import { CATEGORIES, variantOf, type CategoryId } from '@/features/invitation/registry'
import { invitationsApi, type InvitationRead, type RsvpResponsePage } from '@/api/invitations'
import { getTheme } from '@/features/themes/core/registry'
import { isIsoDate, type WeddingDraft } from '@/features/wedding/draft'
import { formatDate } from '@/features/wedding/format'
import { useInvitationsStore } from '@/stores/invitations'
import type { InvitationSummary } from '@/api/invitations'

const route = useRoute()
const list = useInvitationsStore()
const { t, locale } = useAppLocale()
const toast = useToast()
const confirm = useConfirm()

onMounted(() => void list.load())
const category = ref<CategoryId | 'all'>('all')
const selectedId = computed(() => typeof route.params.id === 'string' ? route.params.id : null)
const isOverview = computed(() => route.name === 'invitation-overview')
const detail = ref<InvitationRead | null>(null)
const replies = ref<RsvpResponsePage | null>(null)
const content = ref<WeddingDraft | null>(null)
const detailState = ref<'idle' | 'loading' | 'ready' | 'error'>('idle')
const visibleCards = computed(() => category.value === 'all' ? cards.value : cards.value.filter(c => c.inv.category === category.value))
const selected = computed(() => cards.value.find(c => c.inv.id === selectedId.value))
let requestId = 0
async function loadOverview(id: string | null) {
  const seq = ++requestId
  detail.value = null; replies.value = null; content.value = null
  if (!id) { detailState.value = 'idle'; return }
  detailState.value = 'loading'
  try {
    const [record, responses, draft] = await Promise.all([invitationsApi.get(id), invitationsApi.rsvpResponses(id, { limit: 5 }), invitationsApi.getContent(id)])
    if (seq !== requestId) return
    detail.value = record; replies.value = responses; content.value = draft.data; detailState.value = 'ready'
  } catch { if (seq === requestId) detailState.value = 'error' }
}
watch(selectedId, id => void loadOverview(id), { immediate: true })
const countdown = computed(() => {
  const date = selected.value?.inv.eventDate
  if (!date || !detail.value || !isIsoDate(date)) return null
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: detail.value.timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const value = (type: string) => Number(parts.find(p => p.type === type)?.value)
  const today = Date.UTC(value('year'), value('month') - 1, value('day'))
  const [year, month, day] = date.split('-').map(Number)
  return Math.round((Date.UTC(year!, month! - 1, day!) - today) / 86400000)
})
const text = (id: string, en: string) => locale.value === 'id' ? id : en


const STATUS: Record<InvitationPublishState, { label: AppMessageKey; tone: string }> = {
  draft: { label: 'statusDraft', tone: 'bg-canvas text-ink-700 ring-line' },
  published: { label: 'statusPublished', tone: 'bg-success-50 text-success-600 ring-success-600/30' },
  unpublished_changes: { label: 'statusUnpublishedChanges', tone: 'bg-[var(--tv-gold-soft)] text-[#6b4a12] ring-[var(--tv-gold)]/60' },
}

const cards = computed(() =>
  list.items.map((inv) => {
    const theme = getTheme(inv.themeId)
    return {
      inv,
      name: invitationName(inv, locale.value),
      variant: variantOf(inv.variant).label[locale.value],
      template: theme ? localizedCatalogText(theme.id, 'name', theme.name) : t('noTemplateYet'),
      state: publishStateOf(inv),
      date: isIsoDate(inv.eventDate ?? undefined) ? formatDate(inv.eventDate!, locale.value, 'long') : null,
      url: inv.status === 'published' ? publicUrlOf(inv.slug) : null,
    }
  }),
)



async function copy(url: string) {
  try {
    await navigator.clipboard.writeText(url)
    toast.success(t('linkCopied'))
  } catch {
    toast.error(t('linkCopyFailed'))
  }
}

async function remove(inv: InvitationSummary, name: string) {
  const ok = await confirm.ask({
    title: t('deleteInvitationTitle', { name }),
    message: t('deleteInvitationBody'),
    confirmLabel: t('deleteInvitation'),
    cancelLabel: t('cancel'),
    tone: 'danger',
  })
  if (!ok) return
  try {
    await list.remove(inv.id)
    toast.success(t('invitationDeleted', { name }))
  } catch {
    toast.error(t('invitationDeleteFailed', { name }))
  }
}

const action = ['inline-flex min-h-11 items-center rounded-md px-3 text-sm font-medium sm:min-h-9', FOCUS_RING]
</script>

<template>
  <div class="dashboard mx-auto max-w-6xl space-y-7" data-testid="invitations-page">
    <header v-if="!isOverview" class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <p class="dash-eyebrow">{{ text('RUANG KERJA ANDA', 'YOUR WORKSPACE') }}</p><h1 class="dashboard-title">{{ t('invitations') }}</h1>
        <p class="mt-1 text-sm text-ink-700">{{ t('invitationsIntro') }}</p>
      </div>
      <RouterLink
        v-if="list.items.length"
        :to="{ name: 'invitation-new' }"
        :class="['inline-flex min-h-11 items-center rounded-lg bg-[var(--tv-plum)] px-5 text-sm font-semibold text-white hover:bg-[var(--tv-plum-soft)]', FOCUS_RING]"
        data-action="create-invitation"
      >
        {{ t('createInvitation') }}
      </RouterLink>
    </header>

    <div v-if="list.loadState === 'error'" role="alert" class="rounded-[var(--radius-card)] border border-danger-600/30 bg-danger-50 p-6 text-sm text-danger-600">
      <p class="font-medium">{{ t('invitationsLoadFailed') }}</p>
      <BaseButton class="mt-3" variant="secondary" data-action="retry" @click="list.load()">{{ t('tryAgain') }}</BaseButton>
    </div>
    <p v-else-if="list.loadState !== 'ready'" role="status" class="text-sm text-ink-500" data-testid="invitations-loading">{{ t('loadingInvitations') }}</p>

    <section
      v-else-if="list.items.length === 0 && !isOverview"
      class="rounded-[var(--radius-card)] border border-line bg-surface p-8 text-center shadow-[var(--shadow-soft)]"
      data-testid="invitations-empty"
    >
      <h2 class="font-display text-2xl font-semibold">{{ t('invitationsEmptyTitle') }}</h2>
      <p class="mx-auto mt-2 max-w-md text-sm text-ink-700">{{ t('invitationsEmptyBody') }}</p>
      <RouterLink
        :to="{ name: 'invitation-new' }"
        :class="['mt-5 inline-flex min-h-11 items-center rounded-full bg-[var(--tv-plum)] px-6 text-sm font-semibold text-white hover:bg-[var(--tv-plum-soft)]', FOCUS_RING]"
        data-action="create-invitation"
      >
        {{ t('createInvitation') }}
      </RouterLink>
    </section>

    <template v-else>
    <div v-if="!isOverview" class="dashboard-filters flex flex-wrap gap-2" role="group" :aria-label="text('Filter kategori', 'Filter by category')">
      <button v-for="option in [{ id: 'all' as const, label: text('Semua', 'All') }, ...CATEGORIES.map(c => ({ id: c.id, label: c.label[locale] }))]" :key="option.id" type="button" :aria-pressed="category === option.id" :class="['min-h-11 rounded-lg border px-4 text-sm font-medium', category === option.id ? 'border-[var(--tv-plum)] bg-[var(--tv-plum)] text-white' : 'border-line bg-surface text-ink-700', FOCUS_RING]" @click="category = option.id">{{ option.label }}</button>
    </div>
    <p v-if="!isOverview && visibleCards.length === 0" class="text-sm text-ink-700">{{ text('Tidak ada undangan dalam kategori ini.', 'No invitations in this category.') }}</p>
    <div v-if="!isOverview" class="dashboard-section-heading"><div><p class="dash-eyebrow">{{ text('KOLEKSI UNDANGAN', 'YOUR COLLECTION') }}</p><h2>{{ text('Undangan Anda', 'Your invitations') }}</h2></div><p>{{ text('Kelola undangan yang telah Anda buat.', 'Manage the invitations you have created.') }}</p></div>
    <ul v-if="!isOverview" class="grid gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="invitation-cards">
      <li
        v-for="c in visibleCards"
        :key="c.inv.id"
        class="invitation-card flex min-w-0 flex-col overflow-hidden"
        :data-invitation="c.inv.id"
      >
        <div class="flex min-w-0 gap-4 p-5">
          <div class="min-w-0 flex-1">
            <p class="dash-category" data-testid="card-variant">{{ c.variant }}</p>
            <h2 class="mt-2 truncate font-display text-xl font-semibold" data-testid="card-name">{{ c.name }}</h2>
            <p class="truncate text-sm text-ink-700" data-testid="card-template">{{ c.template }}</p>
            <div class="mt-2 flex flex-wrap items-center gap-2 text-xs">
              <span :class="['rounded-full px-2 py-0.5 font-medium ring-1', STATUS[c.state].tone]" :data-state="c.state" data-testid="card-status">
                {{ t(STATUS[c.state].label) }}
              </span>
              <span v-if="c.date" class="text-ink-500" data-testid="card-date">{{ c.date }}</span>
            </div>
          </div>
        </div>
        <div v-if="c.url" class="flex min-w-0 items-center gap-2 border-t border-line px-4 py-2 text-sm">
          <a :href="c.url" target="_blank" rel="noopener noreferrer" class="min-w-0 flex-1 truncate text-rose-700 underline underline-offset-2" data-testid="card-url">{{ c.url }}</a>
          <button type="button" :class="[action, 'text-ink-700 hover:bg-rose-50']" :aria-label="t('copyLinkFor', { name: c.name })" data-action="copy-link" @click="copy(c.url)">
            {{ t('copyLink') }}
          </button>
        </div>
        <nav class="mt-auto flex flex-wrap gap-1 border-t border-line px-2 py-2" :aria-label="t('invitationActions', { name: c.name })">
          <RouterLink :to="{ name: 'editor', params: { id: c.inv.id } }" :class="[action, 'text-[var(--tv-plum)] hover:bg-rose-50']" data-action="edit">{{ t('edit') }}</RouterLink>
          <RouterLink :to="{ name: 'invitation-preview', params: { id: c.inv.id }, query: { from: '/invitations' } }" :class="[action, 'text-ink-700 hover:bg-rose-50']" data-action="preview">{{ t('preview') }}</RouterLink>
          <RouterLink :to="{ name: 'invitation-overview', params: { id: c.inv.id } }" :class="[action, 'text-ink-700 hover:bg-rose-50']" data-action="overview">{{ text('Pusat Acara', 'Event Hub') }}</RouterLink>
          <button type="button" :class="[action, 'ml-auto text-danger-600 hover:bg-danger-50']" :aria-label="t('deleteNamed', { name: c.name })" data-action="delete" @click="remove(c.inv, c.name)">
            {{ t('delete') }}
          </button>
        </nav>
      </li>
    </ul>
    <p v-if="isOverview && !selected" role="alert" class="text-ink-700">{{ text('Undangan tidak ditemukan.', 'Invitation not found.') }} <RouterLink :to="{ name: 'invitations' }" class="underline">{{ t('invitations') }}</RouterLink></p>
    <section v-if="isOverview && selected" class="overview-panel space-y-5" aria-live="polite" data-testid="invitation-overview">
      <RouterLink :to="{ name: 'invitations' }" class="inline-block text-sm text-rose-700 underline">{{ text('Kembali ke undangan', 'Back to invitations') }}</RouterLink>
      <div class="flex flex-wrap items-center justify-between gap-3"><div><p class="dash-eyebrow">{{ text('PUSAT ACARA', 'EVENT HUB') }}</p><h1 class="font-display text-3xl font-semibold">{{ selected.name }}</h1><p class="mt-1 text-sm text-ink-700">{{ selected.variant }} · {{ t(STATUS[selected.state].label) }}</p></div><RouterLink :to="{ name: 'editor', params: { id: selected.inv.id } }" :class="[action, 'rounded-lg bg-[var(--tv-plum)] px-5 text-white']">{{ t('edit') }}</RouterLink></div>
      <p v-if="detailState === 'loading'" role="status">{{ text('Memuat pusat acara…', 'Loading event hub…') }}</p>
      <div v-else-if="detailState === 'error'" role="alert" class="rounded-xl border border-danger-600/30 bg-danger-50 p-4 text-danger-600"><p>{{ text('Pusat acara tidak dapat dimuat.', 'Could not load the event hub.') }}</p><BaseButton class="mt-3" variant="secondary" @click="loadOverview(selectedId)">{{ t('tryAgain') }}</BaseButton></div>
      <template v-else-if="detailState === 'ready' && detail && replies && content">
        <div class="countdown-banner"><div class="countdown-icon" aria-hidden="true">✦</div><div><p class="countdown-label">{{ text('TANGGAL ACARA UTAMA · DRAF TERSIMPAN', 'MAIN EVENT DATE · SAVED DRAFT') }}</p><p v-if="countdown !== null" class="countdown-title">{{ countdown > 0 ? text(`${countdown} hari lagi`, `${countdown} days to go`) : countdown === 0 ? text('Hari ini', 'Today') : text('Acara telah berlalu', 'Event completed') }}</p><p v-else class="countdown-title">{{ text('Tanggal belum ditentukan', 'Date not set') }}</p><p v-if="selected.date" class="countdown-date">{{ selected.date }} · {{ detail.timezone }}</p><p v-else class="countdown-date">{{ text('Tambahkan tanggal acara untuk melihat hitung mundur.', 'Add an event date to see the countdown.') }}</p></div></div>
        <div class="attendance-cards">
          <div class="attendance-card attendance-rsvp"><p class="attendance-eyebrow">{{ text('KONFIRMASI KEHADIRAN', 'RSVP RESPONSES') }}</p><div class="attendance-value">{{ replies.summary.responses }}</div><p>{{ text('Respons diterima', 'Responses received') }}</p><div class="attendance-footer">{{ replies.summary.attending }} {{ text('konfirmasi hadir', 'confirmed attending') }} · {{ replies.summary.attendingPeople }} {{ text('orang diperkirakan hadir', 'people expected') }}</div></div>
          <div class="attendance-card attendance-checkin"><p class="attendance-eyebrow">{{ text('KEHADIRAN AKTUAL', 'ACTUAL ATTENDANCE') }}</p><div class="attendance-value">{{ replies.summary.checkedInPeople == null ? '—' : replies.summary.checkedInPeople }}</div><p>{{ replies.summary.checkedInPeople == null ? text('Data check-in tidak tersedia', 'Check-in data unavailable') : text('Orang sudah check-in', 'People checked in') }}</p><div class="attendance-footer"><RouterLink :to="{ name: 'invitation-responses', params: { id: selected.inv.id } }">{{ text('Kelola check-in', 'Manage check-in') }}</RouterLink></div></div>
        </div>
        <p class="text-sm text-ink-700">{{ text('Check-in dicatat secara manual pada setiap respons RSVP. Angka ini berbeda dari perkiraan jumlah tamu.', 'Check-ins are recorded manually against RSVP responses. This count is separate from the expected number of guests.') }}</p>
        <div class="hub-grid">
          <section class="overview-responses">
            <div class="flex flex-wrap items-center justify-between gap-3"><h2 class="font-display text-xl">{{ text('Status undangan', 'Invitation status') }}</h2><span :class="['rounded-full px-2 py-1 text-sm font-medium ring-1', STATUS[selected.state].tone]">{{ t(STATUS[selected.state].label) }}</span></div>
            <p class="text-sm text-ink-700">{{ selected.state === 'draft' ? text('Undangan belum dipublikasikan.', 'Your invitation is not published yet.') : selected.state === 'unpublished_changes' ? text('Ada perubahan yang belum tayang.', 'You have changes that are not live yet.') : text('Undangan Anda sedang tayang.', 'Your invitation is live.') }}</p>
            <div class="mt-4 flex flex-wrap gap-2"><RouterLink :to="{ name: 'invitation-preview', params: { id: selected.inv.id }, query: { from: route.fullPath } }" :class="[action, 'hub-secondary']">{{ t('preview') }}</RouterLink><RouterLink :to="{ name: 'editor-publish', params: { id: selected.inv.id } }" :class="[action, 'hub-secondary']">{{ selected.state === 'draft' ? text('Terbitkan', 'Publish') : selected.state === 'unpublished_changes' ? text('Terbitkan pembaruan', 'Publish updates') : text('Kelola penerbitan', 'Manage publishing') }}</RouterLink><button v-if="selected.url" type="button" :class="[action, 'hub-secondary']" @click="copy(selected.url)">{{ t('copyLink') }}</button></div>
          </section>
          <section class="overview-responses">
            <h2 class="font-display text-xl">{{ text('Langkah selanjutnya', 'Next steps') }}</h2>
            <ul class="hub-steps text-sm"><li v-if="!selected.date"><RouterLink :to="{ name: 'editor-opening', params: { id: selected.inv.id } }">{{ text('Tambahkan tanggal acara', 'Add the event date') }}</RouterLink></li><li v-if="!content.events.length || content.events.some(e => !e.date || !e.startTime || (e.format !== 'online' && (!e.venueName || !e.address)) || (e.format !== 'in_person' && e.format && !e.onlineUrl && !e.onlineInstructions))"><RouterLink :to="{ name: 'editor-events', params: { id: selected.inv.id } }">{{ text('Periksa detail sesi dan lokasi', 'Review session and location details') }}</RouterLink></li><li v-if="selected.state !== 'published'"><RouterLink :to="{ name: 'editor-publish', params: { id: selected.inv.id } }">{{ selected.state === 'draft' ? text('Periksa dan terbitkan undangan', 'Review and publish your invitation') : text('Terbitkan perubahan Anda', 'Publish your changes') }}</RouterLink></li><li v-if="(replies.summary.possibleDuplicates ?? 0) > 0"><RouterLink :to="{ name: 'invitation-responses', params: { id: selected.inv.id } }">{{ text('Periksa kemungkinan respons ganda', 'Review possible duplicate responses') }} ({{ replies.summary.possibleDuplicates }})</RouterLink></li><li v-if="selected.date && content.events.length && !content.events.some(e => !e.date || !e.startTime || (e.format !== 'online' && (!e.venueName || !e.address)) || (e.format !== 'in_person' && e.format && !e.onlineUrl && !e.onlineInstructions)) && selected.state === 'published' && !(replies.summary.possibleDuplicates ?? 0)"><RouterLink :to="{ name: 'editor-publish', params: { id: selected.inv.id } }">{{ text('Periksa daftar penerbitan lengkap', 'Review the complete publishing checklist') }}</RouterLink></li></ul>
          </section>
        </div>
        <section class="overview-responses"><div class="flex flex-wrap items-center justify-between gap-3"><h2 class="font-display text-xl">{{ text('Sesi acara', 'Event sessions') }}</h2><RouterLink :to="{ name: 'editor-events', params: { id: selected.inv.id } }" class="text-sm text-rose-700 underline">{{ text('Kelola sesi', 'Manage sessions') }}</RouterLink></div><p class="text-sm text-ink-700">{{ text('Detail draf tersimpan', 'Saved draft details') }}</p><p v-if="!content.events.length" class="text-sm text-ink-700">{{ text('Belum ada sesi.', 'No sessions yet.') }}</p><ul v-else class="divide-y divide-line"><li v-for="event in content.events" :key="event.id" class="flex flex-wrap items-start justify-between gap-2 py-3 text-sm"><div><p class="font-semibold">{{ event.title || text('Sesi tanpa judul', 'Untitled session') }}</p><p class="mt-1 text-ink-700">{{ [event.date && isIsoDate(event.date) ? formatDate(event.date, locale, 'long') : text('Tanggal belum ditentukan', 'Date not set'), event.startTime, event.venueName || (event.format === 'online' ? text('Online', 'Online') : '')].filter(Boolean).join(' · ') }}</p></div></li></ul></section>
        <div v-if="replies.summary.capacity !== null" class="capacity-note">{{ text('Sisa kapasitas', 'Seats remaining') }}: <strong>{{ Math.max(0, replies.summary.capacity - replies.summary.attendingPeople) }}</strong> / {{ replies.summary.capacity }}</div>
        <div class="overview-responses"><div class="flex flex-wrap items-center justify-between gap-3"><h3 class="font-display text-xl">{{ text('Respons terbaru', 'Recent responses') }}</h3><RouterLink :to="{ name: 'invitation-responses', params: { id: selected.inv.id } }" class="text-sm text-rose-700 underline">{{ text('Lihat semua respons', 'View all responses') }}</RouterLink></div>
        <p v-if="!replies.items.length" class="text-sm text-ink-700">{{ text('Belum ada respons.', 'No responses yet.') }}</p>
        <ul v-else class="divide-y divide-line"><li v-for="reply in replies.items" :key="reply.id" class="flex flex-wrap justify-between gap-2 py-3 text-sm"><span>{{ reply.name }}</span><span>{{ t(reply.attendance === 'attending' ? 'attending' : 'notAttending') }}<span v-if="reply.attendance === 'attending'"> · {{ reply.partySize }} {{ text('orang diperkirakan', 'people expected') }}</span><span v-if="reply.checkedInPeople != null"> · {{ reply.checkedInPeople }} {{ text('check-in', 'checked in') }}</span></span></li></ul>
        <p class="text-sm text-ink-700">{{ text('Daftar undangan dan jumlah yang belum merespons belum tersedia.', 'Guest lists and unanswered invitation counts are not available yet.') }}</p></div>
      </template>
    </section>
    </template>
  </div>
</template>

<style scoped>
.dashboard { color: var(--color-ink-900, #2d1b33); }
.dashboard-title { margin-top: .35rem; font-family: var(--font-display, Georgia, serif); font-size: clamp(2rem, 3vw, 2.6rem); line-height: 1.1; font-weight: 600; }
.dash-eyebrow { color: var(--tv-plum-soft); font-size: .72rem; font-weight: 700; letter-spacing: .12em; }
.dashboard-section-heading { display: flex; align-items: end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.dashboard-section-heading h2 { margin-top: .3rem; font-family: var(--font-display, Georgia, serif); font-size: 1.4rem; font-weight: 600; }
.dashboard-section-heading > p { color: var(--color-ink-700, #665969); font-size: .875rem; }
.invitation-card { border: 1px solid var(--color-line, #e3d9e3); border-radius: 1rem; background: var(--color-surface, #fff); box-shadow: 0 6px 20px rgba(45, 26, 49, .04); transition: border-color .2s, box-shadow .2s; }
.invitation-card-selected { border-color: var(--tv-plum); box-shadow: 0 0 0 2px var(--tv-plum), 0 8px 24px rgba(45, 26, 49, .08); }
.dash-category { display: inline-block; border-radius: .35rem; background: #f4e6d0; color: #704a16; padding: .25rem .5rem; font-size: .68rem; font-weight: 700; letter-spacing: .05em; }
.overview-select { border: 1px solid var(--tv-plum); color: var(--tv-plum); }
.overview-select[aria-pressed="true"] { background: var(--tv-plum); color: white; }
.overview-panel { border-top: 1px solid var(--color-line, #e3d9e3); padding-top: 1.75rem; }
.countdown-banner { display: flex; align-items: center; gap: 1.1rem; border-radius: 1rem; background: var(--tv-plum); color: white; padding: 1.5rem; }
.countdown-icon { display: grid; flex: 0 0 auto; place-items: center; width: 3.4rem; height: 3.4rem; border: 1px solid rgba(255,255,255,.4); border-radius: 50%; color: #e5cf9e; font-size: 1.4rem; }
.countdown-label { font-size: .72rem; font-weight: 600; letter-spacing: .1em; color: #eadfec; }
.countdown-title { margin-top: .3rem; font-family: var(--font-display, Georgia, serif); font-size: 1.7rem; line-height: 1.15; }
.countdown-date { margin-top: .45rem; font-size: .875rem; color: #eadfec; }
.metric-card { border: 1px solid var(--color-line, #e3d9e3); border-radius: .9rem; background: var(--color-surface, #fff); padding: 1.2rem; }
.overview-responses { border: 1px solid var(--color-line, #e3d9e3); border-radius: .9rem; background: var(--color-surface, #fff); padding: 1.2rem; }
.overview-responses > p { margin-top: 1rem; }
.attendance-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.attendance-card { border-radius: 1rem; padding: 1.5rem; color: #1b2530; }
.attendance-rsvp { background: #bce9e4; }
.attendance-checkin { background: #d8b9ec; }
.attendance-eyebrow { font-size: .75rem; font-weight: 700; letter-spacing: .1em; }
.attendance-value { font-size: clamp(2.6rem, 5vw, 4rem); font-weight: 700; line-height: 1.2; margin-top: .75rem; }
.attendance-footer { border-top: 1px solid rgba(30,30,40,.25); margin-top: 1.1rem; padding-top: .8rem; font-size: .875rem; }
.attendance-footer a { font-weight: 600; text-decoration: underline; text-underline-offset: .2em; }
@media (max-width: 640px) { .attendance-cards { grid-template-columns: 1fr; } }
.hub-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.hub-secondary { border: 1px solid var(--color-line, #dfd1e1); color: var(--tv-plum); background: transparent; }
.hub-steps { margin-top: .8rem; padding-left: 1.2rem; list-style: disc; color: var(--tv-plum); }
.hub-steps li { padding: .35rem 0; }
.hub-steps a { text-decoration: underline; text-underline-offset: .18em; }
.capacity-note { border-radius: .75rem; padding: .9rem 1rem; background: var(--color-surface, #fff); border: 1px solid var(--color-line, #e3d9e3); }
@media (max-width: 640px) { .attendance-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.attendance-card { border-radius: 1rem; padding: 1.5rem; color: #1b2530; }
.attendance-rsvp { background: #bce9e4; }
.attendance-checkin { background: #d8b9ec; }
.attendance-eyebrow { font-size: .75rem; font-weight: 700; letter-spacing: .1em; }
.attendance-value { font-size: clamp(2.6rem, 5vw, 4rem); font-weight: 700; line-height: 1.2; margin-top: .75rem; }
.attendance-footer { border-top: 1px solid rgba(30,30,40,.25); margin-top: 1.1rem; padding-top: .8rem; font-size: .875rem; }
.attendance-footer a { font-weight: 600; text-decoration: underline; text-underline-offset: .2em; }
@media (max-width: 640px) { .attendance-cards { grid-template-columns: 1fr; } }
.hub-grid { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { .invitation-card { transition: none; } }
</style>
