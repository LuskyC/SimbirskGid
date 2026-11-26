import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000', '/admin-api': 'http://127.0.0.1:8000' },
  },
  build: {
    sourcemap: false,
    // Две отдельные страницы: сайт для туристов и админка (код админки не попадает в сайт)
    rollupOptions: {
      input: { main: resolve(__dirname, 'index.html'), admin: resolve(__dirname, 'admin.html') },
    },
  },
})
