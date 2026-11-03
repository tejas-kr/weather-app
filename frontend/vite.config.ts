import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The dev server proxies the API so there is no CORS setup and the app works
// with the default relative URLs. Override with VITE_API_BASE_URL if needed.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
    },
  },
})
