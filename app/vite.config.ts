import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';
import { VitePWA } from 'vite-plugin-pwa';

// base './' so the built app works from any folder of any static host.
export default defineConfig({
  base: './',
  plugins: [
    preact(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      workbox: {
        // The engine is ~17 MB of WebAssembly; cache it so the app works offline.
        globPatterns: ['**/*.{js,css,html,svg,wasm,data}'],
        maximumFileSizeToCacheInBytes: 12 * 1024 * 1024,
      },
      manifest: {
        name: 'Choro Parts',
        short_name: 'Choro Parts',
        description: 'Coloured C, Bb and Eb parts from a MusicXML lead sheet, made on the device.',
        display: 'standalone',
        start_url: '.',
        background_color: '#f6f4ef',
        theme_color: '#8a1c1c',
        icons: [{ src: 'icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any maskable' }],
      },
    }),
  ],
  test: { include: ['tests/**/*.test.ts'] },
} as never);
