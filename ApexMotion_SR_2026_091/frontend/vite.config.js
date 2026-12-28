import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The browser only ever talks to one origin; /api is forwarded to FastAPI, so no CORS is needed.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.API_URL || 'http://127.0.0.1:8000',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
