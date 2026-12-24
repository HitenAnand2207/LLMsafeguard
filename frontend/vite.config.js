import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backend = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    // Same origin as in production, so login cookies behave identically.
    proxy: { '/api': backend, '/v1': backend, '/guard': backend, '/health': backend, '/docs': backend, '/openapi.json': backend },
  },
})
