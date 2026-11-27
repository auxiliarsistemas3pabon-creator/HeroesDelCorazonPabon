const RETRY_BASE_MS = 1000
const RETRY_MAX_MS = 30000
// Con cientos de equipos conectados, un evento (o un reinicio del backend) no debe hacer que todos pidan datos en el
// mismo instante: cada navegador espera un tiempo aleatorio y agrupa los eventos del mismo tipo que lleguen mientras.
// Así un jefe recarga su tablero como máximo una vez por ventana aunque lleguen decenas de evaluaciones seguidas.
export const EVENT_WINDOW_MIN_MS = 1500
export const EVENT_WINDOW_MAX_MS = 4000

function between(min, max) {
  return min + Math.random() * (max - min)
}

function websocketUrl() {
  // Siempre el origen de la página: en producción Nginx y en desarrollo/intranet Vite reenvían
  // /ws al backend. Así las cookies de sesión viajan en el handshake y los equipos de la red
  // no intentan conectarse a su propio localhost.
  const url = new URL(window.location.origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = '/ws/events/'
  url.search = ''
  url.hash = ''
  return url.toString()
}

export function connectRealtime({ onStatus, onEvent, refreshSession }) {
  let socket
  let retryTimer
  let retryCount = 0
  let stopped = false
  let refreshing = false
  // Eventos pendientes por tipo (se entrega el último de cada tipo al cerrar la ventana).
  const pending = new Map()
  let flushTimer

  function flush() {
    flushTimer = null
    const events = [...pending.values()]
    pending.clear()
    if (!stopped) events.forEach(onEvent)
  }

  function queueEvent(event) {
    pending.set(event.type, event)
    flushTimer ??= window.setTimeout(flush, between(EVENT_WINDOW_MIN_MS, EVENT_WINDOW_MAX_MS))
  }

  function scheduleReconnect() {
    if (stopped || retryTimer) return
    // Retroceso exponencial con jitter: tras un reinicio, los equipos no se reconectan todos en el mismo segundo.
    const cap = Math.min(RETRY_BASE_MS * 2 ** retryCount, RETRY_MAX_MS)
    const delay = between(cap / 2, cap)
    retryCount += 1
    retryTimer = window.setTimeout(() => {
      retryTimer = null
      connect()
    }, delay)
  }

  function connect() {
    if (stopped) return
    socket = new WebSocket(websocketUrl())
    onStatus('connecting')

    socket.onopen = () => {
      retryCount = 0
      onStatus('connected')
    }

    socket.onmessage = ({ data }) => {
      try {
        const event = JSON.parse(data)
        if (typeof event.type === 'string') queueEvent(event)
      } catch {
        onStatus('error')
      }
    }

    socket.onerror = () => onStatus('disconnected')

    socket.onclose = async ({ code }) => {
      if (stopped) return
      onStatus('disconnected')
      if (code === 4401 && !refreshing) {
        refreshing = true
        const refreshed = await refreshSession()
        refreshing = false
        if (!refreshed || stopped) return
      }
      scheduleReconnect()
    }
  }

  connect()

  return () => {
    stopped = true
    if (retryTimer) window.clearTimeout(retryTimer)
    if (flushTimer) window.clearTimeout(flushTimer)
    socket?.close()
  }
}
