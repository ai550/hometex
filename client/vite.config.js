import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  server: {
    // In development the API is served by the Django dev server (`make -C ../server run`).
    // The Host header is kept, so Django's CSRF check sees the same origin the browser sends.
    proxy: {
      '/api': { target: process.env.HOMETEX_API ?? 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
})
