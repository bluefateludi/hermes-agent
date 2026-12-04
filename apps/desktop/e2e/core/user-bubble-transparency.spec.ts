import { fileURLToPath } from 'node:url'

import { type Browser, chromium, expect, test } from '@playwright/test'
import { createServer, type ViteDevServer } from 'vite'

const desktopRoot = fileURLToPath(new URL('../..', import.meta.url))
let server: ViteDevServer
let browser: Browser
let url: string

test.beforeAll(async () => {
  server = await createServer({
    cacheDir: `${desktopRoot}/node_modules/.cache/user-bubble-transparency`,
    configFile: `${desktopRoot}/vite.config.ts`,
    optimizeDeps: { noDiscovery: true, include: [] },
    root: desktopRoot,
    server: { host: '127.0.0.1', port: 0, strictPort: false },
    plugins: [
      {
        name: 'user-bubble-transparency-fixture',
        configureServer(vite) {
          vite.middlewares.use('/user-bubble-transparency-test', async (_request, response, next) => {
            try {
              response.setHeader('Content-Type', 'text/html')
              response.end(
                await vite.transformIndexHtml(
                  '/user-bubble-transparency-test',
                  `<!doctype html>
<html lang="en" data-shell="portal" class="dark">
<body><div data-chat-surface>
  <div data-slot="aui_thread-content">
    <div data-slot="aui_user-message-root"><div class="composer-human-message">Prompt</div></div>
    <div data-slot="aui_edit-composer-root"><div class="composer-human-message">Edit prompt</div></div>
    <div data-slot="code-card">Code</div>
  </div>
</div>
<div data-room-transcript><div data-room-message="user"><div class="composer-human-message">Group prompt</div></div></div>
<script type="module">
  import '/src/styles.css';
  import '/src/app/redesign/tokens/index.css';
  import '/src/components/assistant-ui/thread/redesign.css';
  import { setUserBubbleTransparency } from '/src/store/user-bubble-transparency.ts';
  Object.assign(window, { setUserBubbleTransparency });
</script></body></html>`
                )
              )
            } catch (error) {
              next(error)
            }
          })
        }
      }
    ]
  })
  await server.listen()
  url = `${server.resolvedUrls!.local[0]}user-bubble-transparency-test`
  browser = await chromium.launch({ executablePath: process.env.HERMES_E2E_CHROMIUM || undefined })
})

test.afterAll(async () => {
  await browser?.close()
  await server?.close()
})

test('native bubble transparency affects prompt and edit fills without fading code cards', async () => {
  const page = await browser.newPage()

  try {
    await page.goto(url)
    await page.waitForFunction(() => 'setUserBubbleTransparency' in window)

    for (const dark of [true, false]) {
      const fills = await page.evaluate(isDark => {
        const { setUserBubbleTransparency } = window as unknown as {
          setUserBubbleTransparency: (value: number) => void
        }

        document.documentElement.classList.toggle('dark', isDark)
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = 1
        const context = canvas.getContext('2d')!

        const alpha = (colour: string) => {
          context.clearRect(0, 0, 1, 1)
          context.fillStyle = colour
          context.fillRect(0, 0, 1, 1)

          return context.getImageData(0, 0, 1, 1).data[3]
        }

        return [0, 50, 100, 0].map(transparency => {
          setUserBubbleTransparency(transparency)

          return {
            bubbles: [...document.querySelectorAll('.composer-human-message')].map(element => alpha(getComputedStyle(element).backgroundColor)),
            outlines: [...document.querySelectorAll('[data-chat-surface] .composer-human-message')].map(element => alpha(getComputedStyle(element).borderTopColor)),
            code: alpha(getComputedStyle(document.querySelector('[data-slot="code-card"]')!).backgroundColor)
          }
        })
      }, dark)

      for (const [index, original] of fills[0].bubbles.entries()) {
        expect(original).toBeGreaterThan(0)
        expect(fills[1].bubbles[index]).toBeLessThan(original)
        // Canvas quantizes CSS alpha to an 8-bit channel.
        expect(Math.abs(fills[1].bubbles[index] - original / 2)).toBeLessThanOrEqual(1)
        expect(fills[2].bubbles[index]).toBe(0)
        expect(fills[3].bubbles[index]).toBe(original)
      }

      expect(fills[0].code).toBeGreaterThan(0)
      expect(fills.map(fill => fill.code)).toEqual(Array(4).fill(fills[0].code))
      expect(fills[0].outlines[0]).toBe(0)
      expect(Math.min(...fills[2].outlines)).toBeGreaterThan(0)
    }
  } finally {
    await page.close()
  }
})
