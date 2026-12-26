import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  optimizeDeps: { include: ['echarts/core','echarts/charts','echarts/components','echarts/renderers'] },
  build: { rollupOptions: { output: { manualChunks(id) { if (id.includes('/zrender/')) return 'render' } } } },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:5002' }
  }
})
