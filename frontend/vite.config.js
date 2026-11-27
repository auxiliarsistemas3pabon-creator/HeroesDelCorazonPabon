import fs from 'node:fs'
import { Agent as HttpAgent } from 'node:http'
import { Agent } from 'node:https'
import path from 'node:path'
import process from 'node:process'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // VITE_API_URL (en .env) = origen del backend, sin /api/v1 (ej. http://localhost:8001).
  const env = loadEnv(mode, process.cwd(), '')
  const jsxTransform = mode === 'test'
    ? { esbuild: { jsx: 'automatic' } }
    : { oxc: { jsx: { runtime: 'automatic' } } }

  // HTTPS de la intranet: certificado generado con certs/generar_certificados.py.
  // Si los archivos no existen (otro equipo de desarrollo, CI), Vite sigue en HTTP.
  const certDir = path.resolve(process.cwd(), env.VITE_HTTPS_CERT_DIR || '../certs')
  const certFile = path.join(certDir, 'servidor.crt')
  const keyFile = path.join(certDir, 'servidor.key')
  const https = mode !== 'test' && fs.existsSync(certFile) && fs.existsSync(keyFile)
    ? { cert: fs.readFileSync(certFile), key: fs.readFileSync(keyFile) }
    : undefined

  // Backend en HTTPS (daphne con el mismo certificado): el proxy verifica su certificado
  // contra la CA de la intranet en vez de desactivar la verificación.
  const apiTarget = env.VITE_API_URL || 'http://localhost:8001'
  const caFile = path.join(certDir, 'ca.crt')
  // IP real del equipo de la clínica para auditoría, axes y límites de peticiones. Se REEMPLAZA
  // X-Forwarded-For (no se añade al final): el backend toma el primer valor, y si se conservara
  // el que manda el navegador cualquiera podría falsear su IP.
  // Se fija sobre la petición ENTRANTE (middleware forwardedFor, antes del proxy), no sobre la saliente: con el tope
  // de conexiones una petición puede esperar turno, y escribirle cabeceras cuando ya salió tumba el proceso de Vite
  // (ERR_HTTP_HEADERS_SENT). http-proxy copia estas cabeceras al crear la petición hacia el backend.
  const clientIp = (req) => (req.socket.remoteAddress || '').replace(/^::ffff:/, '')
  const markForwarded = (req) => {
    req.headers['x-forwarded-for'] = clientIp(req)
    req.headers['x-forwarded-proto'] = https ? 'https' : 'http'
  }
  const forwardedFor = {
    name: 'forwarded-for',
    configureServer(server) { server.middlewares.use((req, _res, next) => { markForwarded(req); next() }) },
    configurePreviewServer(server) { server.middlewares.use((req, _res, next) => { markForwarded(req); next() }) },
  }
  // WebSocket: el handshake no pasa por los middlewares; su petición al backend se crea en el acto (sin cola), así
  // que ahí sí se escriben las cabeceras, comprobando igual que no hayan salido.
  const setForwarded = (proxyReq, req) => {
    if (proxyReq.headersSent) return
    proxyReq.setHeader('X-Forwarded-For', clientIp(req))
    proxyReq.setHeader('X-Forwarded-Proto', https ? 'https' : 'http')
  }
  // daphne en Windows admite ~512 conexiones en total (select()); si se pasan, el backend entero se cae.
  // Por eso el proxy usa como máximo 150 conexiones HTTP hacia el backend (las demás peticiones esperan turno
  // unos milisegundos) y los WebSocket van por un grupo aparte que el backend limita a 300 (REALTIME_MAX_SOCKETS).
  const ca = apiTarget.startsWith('https:') && fs.existsSync(caFile) ? fs.readFileSync(caFile) : null
  const proxyTo = (agent) => ({
    target: apiTarget,
    configure: (proxy) => {
      proxy.on('proxyReqWs', setForwarded)
    },
    ...(ca ? { secure: true } : {}),
    agent,
  })
  const AgentClass = ca ? Agent : HttpAgent
  const tls = ca ? { ca } : {}
  const backendProxy = proxyTo(new AgentClass({ ...tls, keepAlive: true, maxSockets: 150, maxFreeSockets: 50 }))
  // Un WebSocket deja de contar en el agente al conectarse, así que su tope se lleva aquí: por encima de
  // WS_MAX abiertos, el handshake nuevo se corta ANTES de abrir la conexión al backend (el navegador reintenta).
  const WS_MAX = 300
  let openWebsockets = 0
  const websocketProxy = {
    ...proxyTo(new AgentClass({ ...tls, keepAlive: false })),
    ws: true,
    configure: (proxy) => {
      // El lugar se reserva al LLEGAR el handshake (no al abrirse): si llegan 1000 a la vez, solo WS_MAX pasan al
      // backend. Se libera cuando se cierra la conexión del navegador, termine bien, con error o rechazada.
      proxy.on('proxyReqWs', (proxyReq, req, socket) => {
        if (openWebsockets >= WS_MAX) {
          proxyReq.destroy()
          socket.destroy()
          return
        }
        openWebsockets += 1
        socket.once('close', () => { openWebsockets = Math.max(0, openWebsockets - 1) })
        setForwarded(proxyReq, req)
      })
    },
  }

  // Igual para `vite` (desarrollo) y `vite preview` (build de producción, lo que usa la intranet: ver heroes.ps1 front).
  const intranetServer = {
    https,
    // Escucha en todas las interfaces para que los equipos de la clínica entren por la IP.
    host: true,
    // Puerto fijo: la URL de la clínica y CSRF_TRUSTED_ORIGINS dependen de él.
    port: 5173,
    strictPort: true,
    // API, WebSocket y panel de Django usan el mismo origen del navegador (HTTPS :5173);
    // Vite los reenvía al backend, que no queda expuesto a la red.
    proxy: {
      '/api': backendProxy,
      '/ws': websocketProxy,
      '/django-admin': backendProxy,
      '/static': backendProxy,
    },
  }

  // vite preview: los archivos de /assets/ llevan un hash en el nombre (cambia si cambia el contenido), así que el
  // navegador puede guardarlos un año sin volver a pedirlos. index.html sigue sin caché para tomar cada nuevo build.
  const cacheHashedAssets = {
    name: 'cache-hashed-assets',
    configurePreviewServer(previewServer) {
      previewServer.middlewares.use((req, res, next) => {
        if (req.url?.startsWith('/assets/')) res.setHeader('Cache-Control', 'public, max-age=31536000, immutable')
        next()
      })
    },
  }

  return {
    plugins: [react(), tailwindcss(), cacheHashedAssets, forwardedFor],
    // Vitest usa esbuild para JSX y el build de Vite 8 usa Oxc.
    ...jsxTransform,
    preview: intranetServer,
    server: {
      ...intranetServer,
    },
    test: {
      // vitest 5.1 + Node 24 no inicializa el runner en los pools forks/threads de este entorno.
      pool: 'vmThreads',
      environment: 'jsdom',
      globals: true,
      setupFiles: './src/test/setup.js',
      include: ['src/**/*.{test,spec}.{js,jsx}'],
      clearMocks: true,
      restoreMocks: true,
      coverage: {
        provider: 'v8',
        reporter: ['text', 'html'],
        include: ['src/**/*.{js,jsx}'],
        exclude: ['src/**/*.test.{js,jsx}', 'src/**/test/**'],
      }
    }
  }
})
