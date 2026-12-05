/**
 * Display names for invitation categories, variants and templates, copied from the organizer
 * app (frontend/src/features/invitation/registry.ts and features/themes) so this app does not
 * import across apps. Only ids and labels: unknown ids fall back to a humanized id.
 * Keep in sync when the organizer adds a category, variant or template.
 */
export interface Label {
  en: string
  id: string
}

export interface CategoryDef {
  id: string
  label: Label
}

export interface VariantDef {
  id: string
  category: string
  label: Label
}

export const CATEGORIES: readonly CategoryDef[] = [
  { id: 'wedding', label: { en: 'Wedding', id: 'Pernikahan' } },
  { id: 'celebration', label: { en: 'Celebration', id: 'Perayaan' } },
  { id: 'gathering', label: { en: 'Gathering', id: 'Kumpul & Komunitas' } },
  { id: 'corporate', label: { en: 'Corporate', id: 'Perusahaan' } },
]

export const VARIANTS: readonly VariantDef[] = [
  { id: 'wedding_ceremony', category: 'wedding', label: { en: 'Wedding Ceremony', id: 'Akad / Pemberkatan' } },
  { id: 'wedding_reception', category: 'wedding', label: { en: 'Wedding Reception', id: 'Resepsi Pernikahan' } },
  { id: 'birthday', category: 'celebration', label: { en: 'Birthday', id: 'Ulang Tahun' } },
  { id: 'sweet_17', category: 'celebration', label: { en: 'Sweet 17', id: 'Sweet Seventeen' } },
  { id: 'khitanan', category: 'celebration', label: { en: 'Khitanan', id: 'Khitanan' } },
  { id: 'aqiqah', category: 'celebration', label: { en: 'Aqiqah', id: 'Aqiqah' } },
  { id: 'engagement', category: 'celebration', label: { en: 'Engagement', id: 'Lamaran / Tunangan' } },
  { id: 'anniversary', category: 'celebration', label: { en: 'Anniversary', id: 'Anniversary' } },
  { id: 'graduation', category: 'celebration', label: { en: 'Graduation', id: 'Wisuda' } },
  { id: 'religious_celebration', category: 'celebration', label: { en: 'Religious Celebration', id: 'Perayaan Keagamaan' } },
  { id: 'family_reunion', category: 'gathering', label: { en: 'Family Reunion', id: 'Reuni Keluarga' } },
  { id: 'family_gathering', category: 'gathering', label: { en: 'Family Gathering', id: 'Kumpul Keluarga' } },
  { id: 'community_gathering', category: 'gathering', label: { en: 'Community Gathering', id: 'Acara Komunitas' } },
  { id: 'corporate_event', category: 'corporate', label: { en: 'Corporate Event', id: 'Acara Perusahaan' } },
  { id: 'company_celebration', category: 'corporate', label: { en: 'Company Celebration', id: 'Perayaan Perusahaan' } },
  { id: 'seminar', category: 'corporate', label: { en: 'Seminar', id: 'Seminar' } },
  { id: 'workshop', category: 'corporate', label: { en: 'Workshop', id: 'Workshop' } },
]

/** Template id → catalog display name (template names are not translated). */
export const TEMPLATE_NAMES: Readonly<Record<string, string>> = {
  'international': 'Editorial Ivory',
  'traditional': 'Royal Maroon',
  'royal-maroon-v2': 'Royal Maroon v2',
  'ethnic': 'Woven Indigo',
  'conventional': 'Blush Garden',
  'artistic': 'Gallery Bold',
  'still-form': 'Still Form',
  'wildwood-gathering': 'Field Notes',
  'ivory-processional': 'Ivory Processional',
  'terracotta-geometry': 'Terracotta Geometry',
  'gilded-vow': 'Gilded Vow',
  'candlelit-hall': 'Candlelit Hall',
  'pressed-filigree': 'Pressed Filigree',
  'loomed-lines': 'Loomed Lines',
  'the-monograph': 'The Monograph',
  'coastal-issue': 'Coastal Issue',
  'the-sunday-edit': 'The Sunday Edit',
  'city-journal': 'City Journal',
  'gallery-no-08': 'Gallery No. 08',
  'modern-heirloom': 'Modern Heirloom',
  'afterglow': 'Afterglow',
  'rosewater': 'Rosewater',
  'lily-and-lace': 'Lily & Lace',
  'the-conservatory': 'The Conservatory',
  'pearl-keepsake': 'Pearl Keepsake',
  'peony-season': 'Peony Season',
  'bluebell-manor': 'Bluebell Manor',
  'garden-at-dusk': 'Garden at Dusk',
  'cut-paper': 'Cut Paper',
  'color-study': 'Color Study',
  'chromatic-vows': 'Chromatic Vows',
  'afterimage': 'Afterimage',
  'sunday-collage': 'Sunday Collage',
  'the-exhibition': 'The Exhibition',
  'negative-space': 'Negative Space',
  'monogram': 'Monogram',
  'soft-grid': 'Soft Grid',
  'paper-light': 'Paper Light',
  'black-tie': 'Black Tie',
  'quiet-contrast': 'Quiet Contrast',
  'outline': 'Outline',
  'atelier': 'Atelier',
  'meadowlight': 'Meadowlight',
  'olive-grove': 'Olive Grove',
  'orchard-table': 'Orchard Table',
  'coastal-pine': 'Coastal Pine',
  'golden-hour-garden': 'Golden Hour Garden',
  'gathered-branch': 'Gathered Branch',
  'wildflower-press': 'Wildflower Press',
  'temuvibe-elegant': 'Temuvibe Elegant',
  'temuvibe-minimal': 'Temuvibe Minimal',
  'temuvibe-festive': 'Temuvibe Festive',
  'temuvibe-corporate': 'Temuvibe Corporate',
}
