import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// In development the Django API runs on :8000; Vite proxies /api and /admin to it.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      '/admin': 'http://localhost:8000',
      '/static': 'http://localhost:8000',
      '/media': 'http://localhost:8000',
    },
  },
});
