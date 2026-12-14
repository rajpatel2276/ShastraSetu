import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/auth': 'http://127.0.0.1:8000',
      '/evaluate_claim': 'http://127.0.0.1:8000',
      '/generate_artifact': 'http://127.0.0.1:8000',
      '/documents': 'http://127.0.0.1:8000',
      '/upload_pdf': 'http://127.0.0.1:8000',
      '/ingestion_status': 'http://127.0.0.1:8000',
      '/data': 'http://127.0.0.1:8000'
    }
  }
})