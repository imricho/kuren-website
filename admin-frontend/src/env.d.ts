/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Organizer app origin for the "Organizer app" link (default http://localhost:5173). */
  readonly VITE_ORGANIZER_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
