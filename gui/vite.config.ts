import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'

// One version for the whole demo (design_versioning.md R1): the bundle carries
// its own, so the footer can show it next to the server's.
const pkg = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as {
  version: string
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  define: {
    'import.meta.env.VITE_GUI_VERSION': JSON.stringify(pkg.version),
  },
})
