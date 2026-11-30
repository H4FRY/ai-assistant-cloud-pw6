import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const target = process.env.API_URL || 'http://127.0.0.1:8086'
const proxy = {
  '/api/': { target, rewrite: (path: string) => path.replace(/^\/api/, ''), timeout: 120000 },
  // Swagger uses the original paths published in the OpenAPI schema.
  '^/(openapi\\.json|health|chat|conversations|subscription)(/|\\?|$)': { target, timeout: 120000 },
}

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5174, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 5174, strictPort: true, proxy },
})
