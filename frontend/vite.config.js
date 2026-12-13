import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    // Installable app (docs/agents/frontend.md, "Installed app"). The service worker keeps the
    // app's own files on the phone; /api always goes to the network.
    VitePWA({
      registerType: 'prompt', // a new version waits for "Reload" (UpdateBar), never mid-game
      injectRegister: false, // registered by useRegisterSW in UpdateBar
      includeAssets: ['favicon.ico', 'apple-touch-icon-180x180.png', 'logo.svg'],
      manifest: {
        id: '/',
        name: 'Møgspar',
        short_name: 'Møgspar',
        description: 'Bids, tricks and scores for a game of Møgspar at the table.',
        lang: 'en',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        theme_color: '#1D9E75',
        background_color: '#ffffff',
        icons: [
          { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
          { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          { src: 'maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
        // Pages are the React app: any navigation gets the saved index.html, except the API
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        // Nothing under /api is ever cached: no runtimeCaching, and the precache holds only build files
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  server: {
    host: '0.0.0.0',   // needed inside Docker
    port: 5173,
    proxy: {
      // All /api calls go to the backend — keeps CORS simple
      '/api': {
        target: 'http://backend:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
