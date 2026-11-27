// Cliente de la API. Las cookies httpOnly viajan solas (credentials) y las
// peticiones que modifican datos llevan el token CSRF de la cookie `csrftoken`.
// La API siempre se llama por el mismo origen del frontend, así las cookies httpOnly de
// sesión son first-party. En desarrollo Vite reenvía /api al backend local de Django
// (VITE_API_URL; en la intranet https://localhost:8001 con daphne, ver `.\heroes.ps1 back`).
const BASE = '/api/v1'
let csrfTokenValue = ''

// Django exige el token CSRF en cabecera para métodos no seguros; se lee de la cookie que emite el backend.
function csrfToken() {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : csrfTokenValue
}

async function ensureCsrfToken(forceRefresh = false) {
  if (!forceRefresh && csrfToken()) return csrfToken()
  const response = await fetch(`${BASE}/auth/csrf/`, { credentials: 'include' })
  const data = await response.json().catch(() => null)
  if (!response.ok || !data?.csrfToken) {
    throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status, data })
  }
  csrfTokenValue = data.csrfToken
  return csrfTokenValue
}

// Convierte un error lanzado por `api` en texto para el usuario. Soporta el formato de DRF:
// { detail: '...' } o { campo: ['mensaje'] } (se toma el primer mensaje).
export function errorMessage(error, fallback = 'Ocurrió un error') {
  if (error?.code === 'SESSION_NOT_ESTABLISHED') {
    return import.meta.env.DEV
      ? 'El backend aceptó el inicio de sesión, pero no se conservó la cookie. Comprueba que Docker y el proxy local estén activos.'
      : 'El backend aceptó el inicio de sesión, pero no se conservó la cookie. Comprueba el proxy /api del frontend de Render.'
  }
  // Respuesta única de seguridad del backend (common/exceptions.py): no distingue el motivo a propósito.
  if (error?.data?.code === 'unauthorized_access') {
    console.warn('Permiso no autorizado')
    return 'Acceso no autorizado.'
  }
  // 502/503/504: el backend se está reiniciando o no responde; fetch sin status: no hay conexión.
  if (error?.status >= 502) return 'El servidor no está disponible en este momento. Intenta de nuevo en unos segundos.'
  if (error instanceof TypeError) return 'No hay conexión con el servidor. Revisa tu red e intenta de nuevo.'
  const data = error?.data
  if (error?.status === 404) return 'El servidor no encontró esta ruta de la API. Verifica el despliegue y la ruta solicitada.'
  if (error?.status === 401) return 'Render rechazó el usuario o la contraseña. Verifica las credenciales de esta cuenta.'
  if (error?.status === 403) {
    if (typeof data?.detail === 'string') return data.detail
    return 'La cuenta no tiene permiso para realizar esta acción. Inicia sesión con una cuenta de jefe o administrador.'
  }
  if (error?.status === 429) return 'Se alcanzó el límite de intentos. Espera antes de volver a iniciar sesión.'
  if (!data) return fallback
  if (typeof data.detail === 'string') return data.detail
  const first = Object.values(data).flat()[0]
  return typeof first === 'string' ? first : fallback
}

// Petición sin reintentos. Lanza Error con `status` y `data` (cuerpo JSON del error) para errorMessage.
// `body` puede ser objeto (se serializa a JSON) o FormData (subida de archivos).
async function send(path, { method = 'GET', body } = {}) {
  const headers = {}
  const isForm = body instanceof FormData // archivos: el navegador pone el Content-Type con su boundary
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  if (method !== 'GET') headers['X-CSRFToken'] = await ensureCsrfToken()

  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body === undefined || isForm ? body : JSON.stringify(body),
  })
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status, data })
  return data
}

// Descarga un archivo de la API (ej. un PDF del material) como ArrayBuffer, renovando la sesión una vez si venció.
export async function apiFile(path) {
  const get = () => fetch(`${BASE}${path}`, { credentials: 'include' })
  let response = await get()
  if (response.status === 401) {
    await send('/auth/refresh/', { method: 'POST' })
    response = await get()
  }
  if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status, data: null })
  return response.arrayBuffer()
}

// URL del archivo para <video src>: el navegador envía las cookies de sesión (mismo origen).
export function apiUrl(path) {
  return `${BASE}${path}`
}

// Punto de entrada para llamar al backend; `path` es relativo a /api/v1. Devuelve el JSON (null en 204).
export async function api(path, options) {
  try {
    return await send(path, options)
  } catch (error) {
    // El backend responde lo mismo a todo 403 ("Acceso no autorizado."), así que un token CSRF vencido no se
    // distingue de un permiso negado: en escrituras se renueva el token y se reintenta UNA vez (un 403 no cambió
    // nada, el reintento es seguro). El login no se reintenta: contaría doble en el bloqueo por intentos.
    const method = options?.method ?? 'GET'
    if (error.status === 403 && method !== 'GET' && path !== '/auth/login/') {
      csrfTokenValue = ''
      await ensureCsrfToken(true)
      return send(path, options)
    }
    // Access token vencido: intenta renovarlo una vez y repite la petición.
    if (error.status === 401 && !path.startsWith('/auth/')) {
      await send('/auth/refresh/', { method: 'POST' })
      return send(path, options)
    }
    throw error
  }
}
