// Makes the app's icons from public/logo.svg: `npm run icons`, then commit the PNGs in public/.
// To change the icon, replace logo.svg and run it again.
import { defineConfig, minimal2023Preset } from '@vite-pwa/assets-generator/config'

const teal = '#1D9E75'

export default defineConfig({
  headLinkOptions: { preset: '2023' },
  preset: {
    ...minimal2023Preset,
    // The logo is full bleed teal, so the padding around the maskable and Apple icons is teal too
    transparent: { ...minimal2023Preset.transparent, padding: 0 },
    maskable: { ...minimal2023Preset.maskable, resizeOptions: { background: teal } },
    apple: { ...minimal2023Preset.apple, resizeOptions: { background: teal } },
  },
  images: ['public/logo.svg'],
})
