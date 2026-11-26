import path from 'node:path';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';
import { changelogPlugin } from './plugins/changelog';

export default defineConfig({
  plugins: [tailwindcss(), react(), changelogPlugin(path.resolve(__dirname, '..'))],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // 5173 is the Vite default and collides with other front-end projects on
    // the same machine; the Tauri shell uses the same port so both dev
    // entrypoints behave identically.
    port: 39443,
    strictPort: true,
  },
});
