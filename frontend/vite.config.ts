import { readFileSync } from 'node:fs'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The product version comes from the repository's VERSION file (single source; scripts/release/set_version.py
// propagates it to the backend, Tauri and Cargo metadata). The About line reads it as __APP_VERSION__.
const APP_VERSION = readFileSync(new URL('../VERSION', import.meta.url), 'utf-8').trim()

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  define: { __APP_VERSION__: JSON.stringify(APP_VERSION) },
})
