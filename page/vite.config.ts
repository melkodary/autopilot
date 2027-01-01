import react from '@vitejs/plugin-react'
import {defineConfig, type Plugin} from 'vite'

// Where the page's own server is, for `tests/shots.py --dev`. Nothing else uses Vite's server: in front of the real page,
// any user of this Mac could press its buttons.
const ours = process.env.AUTOPILOT_PAGE ?? ''

// Vite's server puts a script into the page that its policy forbids.
const withoutPolicy: Plugin = {
  name: 'without-policy', apply: 'serve',
  transformIndexHtml: html => html.replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/, '')
}

const needed: Plugin = {
  name: 'needed', apply: 'serve',
  config: () => { if (!ours) throw new Error('Use “python3 tests/shots.py --dev”, which serves made-up tasks.') }
}

export default defineConfig({
  plugins: [needed, react(), withoutPolicy],
  clearScreen: false,
  css: {modules: {generateScopedName: (name, file) => `${name}_${file.replace(/.*\//, '').split('.')[0]}`}},
  build: {
    target: 'esnext', assetsInlineLimit: 0, chunkSizeWarningLimit: 2000,
    rolldownOptions: {output: {codeSplitting: false}}  // one bundle: an open tab never asks for a file that an update removed
  },
  server: {
    strictPort: true,
    proxy: {'/api': {target: ours, configure: proxy => {
      // The page's own server answers only its own address. An `Origin` of anyone else stays, or any website could press buttons through this.
      proxy.on('proxyReq', (sent, request) => {
        sent.setHeader('Host', new URL(ours).host)
        if ([`http://localhost:${request.socket.localPort}`, `http://127.0.0.1:${request.socket.localPort}`].includes(request.headers.origin ?? '')) sent.setHeader('Origin', ours)
      })
    }}}
  }
})
