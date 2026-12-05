import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: { host: true, proxy: { '/api': process.env.VITE_API_TARGET || 'http://127.0.0.1:18090' } },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules')) {
            if (id.includes('vue') || id.includes('pinia') || id.includes('vue-router')) return 'vue-vendor'
            if (id.includes('qrcode')) return 'qr-vendor'
            return 'vendor'
          }
        },
      },
    },
  },
})
