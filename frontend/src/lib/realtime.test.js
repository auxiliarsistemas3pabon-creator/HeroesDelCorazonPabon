import { afterEach, describe, expect, it, vi } from 'vitest'
import { connectRealtime, EVENT_WINDOW_MAX_MS, EVENT_WINDOW_MIN_MS } from './realtime'

class MockWebSocket {
  static instances = []

  constructor(url) {
    this.url = url
    MockWebSocket.instances.push(this)
  }

  close() {}
}

describe('connectRealtime', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
    MockWebSocket.instances = []
  })

  it('conecta al backend configurado usando WSS en producción', () => {
    vi.stubEnv('DEV', false)
    vi.stubEnv('VITE_API_URL', 'https://heroesdelcorazon-pabon.onrender.com')
    vi.stubGlobal('WebSocket', MockWebSocket)

    const disconnect = connectRealtime({
      onStatus: vi.fn(),
      onEvent: vi.fn(),
      refreshSession: vi.fn(),
    })

    expect(MockWebSocket.instances[0].url).toBe(
      `${window.location.origin.replace(/^http/, 'ws')}/ws/events/`,
    )
    disconnect()
  })

  it('agrupa los eventos del mismo tipo y los entrega tras una espera aleatoria', () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', MockWebSocket)
    const onEvent = vi.fn()
    const disconnect = connectRealtime({ onStatus: vi.fn(), onEvent, refreshSession: vi.fn() })
    const socket = MockWebSocket.instances[0]
    for (let i = 0; i < 20; i += 1) {
      socket.onmessage({ data: JSON.stringify({ type: 'questions.submitted', sent_at: String(i) }) })
    }
    socket.onmessage({ data: JSON.stringify({ type: 'staff.updated', sent_at: 'x' }) })

    vi.advanceTimersByTime(EVENT_WINDOW_MIN_MS - 1)
    expect(onEvent).not.toHaveBeenCalled()
    vi.advanceTimersByTime(EVENT_WINDOW_MAX_MS)
    // 21 mensajes -> una entrega por tipo, con el último de cada uno.
    expect(onEvent.mock.calls.map(([event]) => event)).toEqual([
      { type: 'questions.submitted', sent_at: '19' },
      { type: 'staff.updated', sent_at: 'x' },
    ])
    disconnect()
    vi.useRealTimers()
  })

  it('en desarrollo usa el origen de la página aunque VITE_API_URL apunte al backend local', () => {
    vi.stubEnv('DEV', true)
    vi.stubEnv('VITE_API_URL', 'https://localhost:8001')
    vi.stubGlobal('WebSocket', MockWebSocket)

    const disconnect = connectRealtime({
      onStatus: vi.fn(),
      onEvent: vi.fn(),
      refreshSession: vi.fn(),
    })

    expect(MockWebSocket.instances[0].url).toBe(
      `${window.location.origin.replace(/^http/, 'ws')}/ws/events/`,
    )
    disconnect()
  })
})
