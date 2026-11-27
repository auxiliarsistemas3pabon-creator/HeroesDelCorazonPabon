import { api } from './api'

// Material de apoyo de una evaluación: videos y presentaciones de casi cualquier formato. El servidor mide cada
// archivo y convierte lo que el navegador no reproduce (videos a MP4 con ffmpeg, presentaciones a PDF con
// LibreOffice); ver backend/common/media_convert.py, que acepta exactamente estas extensiones.
const VIDEO_EXTENSIONS = ['.mp4', '.m4v', '.webm', '.mov', '.qt', '.avi', '.wmv', '.asf', '.mkv', '.flv', '.f4v', '.3gp',
  '.3g2', '.mpeg', '.mpg', '.mpe', '.m2v', '.ts', '.mts', '.m2ts', '.vob', '.ogv', '.ogg', '.divx', '.xvid', '.dv']
const PRESENTATION_EXTENSIONS = ['.pdf', '.ppt', '.pptx', '.pptm', '.pps', '.ppsx', '.ppsm', '.pot', '.potx', '.potm',
  '.odp', '.otp', '.key']
// Los que el navegador puede abrir para medir la duración antes de subir (si falla, la mide el servidor).
const BROWSER_VIDEO = ['.mp4', '.m4v', '.webm', '.mov', '.ogv']
export const MATERIAL_ACCEPT = [...VIDEO_EXTENSIONS, ...PRESENTATION_EXTENSIONS, 'video/*'].join(',')
export const MATERIAL_MAX_FILES = 10
export const MATERIAL_MAX_MB = 500

function extension(file) {
  const name = file.name.toLowerCase()
  return name.includes('.') ? name.slice(name.lastIndexOf('.')) : ''
}

/** Extensión para mostrar: ".pptx" -> "PPTX". */
export function fileExtension(file) {
  return extension(file).slice(1).toUpperCase()
}

export function materialKind(file) {
  const ext = extension(file)
  if (PRESENTATION_EXTENSIONS.includes(ext)) return 'document'
  if (VIDEO_EXTENSIONS.includes(ext)) return 'video'
  return null
}

export function formatSize(bytes) {
  return bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

export function formatDuration(seconds) {
  const s = Math.round(seconds)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

// pdf.js pesa ~1 MB: se carga solo cuando hace falta (al subir o al ver una presentación), no en la carga inicial.
// Versión "legacy": la normal (v6) usa funciones de JavaScript muy recientes (Map.getOrInsertComputed,
// Math.sumPrecise…) y en navegadores que aún no las tienen falla con CUALQUIER PDF. La legacy las incluye.
let pdfjsPromise = null
export function loadPdfjs() {
  pdfjsPromise ??= Promise.all([
    import('pdfjs-dist/legacy/build/pdf.mjs'),
    import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'),
  ]).then(([pdfjs, worker]) => {
    pdfjs.GlobalWorkerOptions.workerSrc = worker.default
    return pdfjs
  })
  return pdfjsPromise
}

// Duración del video leída por el propio navegador (si no la puede leer, tampoco podría reproducirlo).
function readVideoDuration(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.onloadedmetadata = () => {
      URL.revokeObjectURL(url)
      Number.isFinite(video.duration) && video.duration > 0 ? resolve(Math.ceil(video.duration)) : reject(new Error('duración'))
    }
    video.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('video'))
    }
    video.src = url
  })
}

async function readPdfPages(file) {
  const pdfjs = await loadPdfjs()
  const task = pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) })
  try {
    return (await task.promise).numPages
  } finally {
    // pdf.js 6: se libera la tarea de carga (el documento ya no tiene destroy()).
    task.destroy().catch(() => {})
  }
}

/**
 * Revisa el archivo antes de subirlo y, si el navegador puede, lo mide (duración o páginas) para mostrarlo en la
 * lista. `duration`/`pages` quedan en null cuando lo medirá (y convertirá) el servidor. Lanza Error con un mensaje.
 */
export async function describeMaterial(file) {
  const kind = materialKind(file)
  if (!kind) throw new Error(`«${file.name}» no es un video ni una presentación (PowerPoint, Impress, Keynote o PDF).`)
  if (file.size > MATERIAL_MAX_MB * 1024 * 1024) throw new Error(`«${file.name}» supera el máximo de ${MATERIAL_MAX_MB} MB.`)
  const ext = extension(file)
  if (kind === 'video') {
    // Un MP4 con HEVC (iPhone) o un AVI no se abren aquí: no es un error, el servidor lo convierte.
    const duration = BROWSER_VIDEO.includes(ext) ? await readVideoDuration(file).catch(() => null) : null
    return { file, kind, duration, convert: duration === null }
  }
  if (ext !== '.pdf') return { file, kind, pages: null, convert: true }
  // Si este navegador no logra leerlo, no se bloquea: el servidor cuenta las páginas y rechaza un PDF dañado.
  const pages = await readPdfPages(file).catch(() => null)
  return { file, kind, pages, convert: false }
}

/** Sube un material (ver describeMaterial) a la evaluación `evaluationId`. El servidor lo mide y convierte. */
export function uploadMaterial(evaluationId, item) {
  const body = new FormData()
  body.append('file', item.file)
  body.append('title', item.file.name.replace(/\.[^.]+$/, ''))
  // Solo sirve si el servidor no tiene ffmpeg; si lo tiene, mide la duración él mismo.
  if (item.kind === 'video' && item.duration) body.append('duration_seconds', String(item.duration))
  return api(`/questions/evaluations/${evaluationId}/materials/`, { method: 'POST', body })
}
