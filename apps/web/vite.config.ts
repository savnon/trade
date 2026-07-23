import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const apiTarget = process.env.TRADE_WORKBENCH_API_URL ?? 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': apiTarget,
    },
  },
})
