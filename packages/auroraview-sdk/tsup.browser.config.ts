import { defineConfig } from 'tsup';

// One public SDK for static pages and native hosts. No host transport is bundled.
export default defineConfig({
  entry: { auroraview: 'src/browser.ts' },
  format: ['iife'],
  globalName: 'AuroraViewSDK',
  platform: 'browser',
  target: 'chrome59',
  outDir: 'dist',
  outExtension: () => ({ js: '.js' }),
  clean: false,
  splitting: false,
  sourcemap: false,
  minify: false,
  banner: { js: '// @auroraview/sdk — MIT License; browser build (Chromium 59+).' },
});
