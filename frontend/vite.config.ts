import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 开发时把 /api 转发到本机后端；生产环境由后端直接托管 dist
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:18650' } },
  build: { chunkSizeWarningLimit: 2500, target: 'es2022' },
})
