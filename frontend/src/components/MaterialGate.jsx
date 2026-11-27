import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, FileText, Film, Lock, Maximize2, MoveHorizontal, PlayCircle, X, ZoomIn, ZoomOut } from 'lucide-react'
import { Button } from './ui/Button'
import { Card } from './ui/Card'
import { ALERT_ERROR } from './ui/styles'
import { api, apiFile, apiUrl, errorMessage } from '../lib/api'
import { cn } from '../lib/cn'
import { formatDuration, loadPdfjs } from '../lib/materials'
import { markActivity } from '../lib/useIdleLogout'

// Avisa al backend que terminó un material. El backend puede responder "todavía no" si llegó antes de lo que dura.
function complete(material) {
  return api(`/questions/materials/${material.id}/complete/`, { method: 'POST' })
}

// Video sin adelantar: se puede pausar y retroceder, pero no saltar más allá de lo ya visto ni acelerar.
// `progress` (del padre) recuerda hasta dónde llegó, así al cerrar y volver a abrir el modal continúa ahí.
function VideoPlayer({ material, progress, onEnded }) {
  const ref = useRef(null)
  const lastActivity = useRef(0)
  const [error, setError] = useState(null)
  const [reloads, setReloads] = useState(0)
  const watched = () => progress.read(material.id)

  function onTimeUpdate() {
    const video = ref.current
    const seen = watched()
    if (!video.seeking && video.currentTime > seen && video.currentTime - seen < 2) {
      progress.save(material.id, video.currentTime)
    }
    // Ver el video no mueve el mouse: sin esto la sesión se cerraría por inactividad a mitad del video.
    if (Date.now() - lastActivity.current > 10_000) {
      lastActivity.current = Date.now()
      markActivity()
    }
  }

  function onSeeking() {
    const video = ref.current
    if (video.currentTime > watched() + 1) video.currentTime = watched()
  }

  // La sesión pudo vencer durante el video: se renueva y se vuelve a cargar desde donde iba.
  async function onError() {
    if (reloads >= 3) {
      setError('No se pudo reproducir el video. Cierra esta ventana e intenta de nuevo.')
      return
    }
    await api('/auth/refresh/', { method: 'POST' }).catch(() => {})
    setReloads((n) => n + 1)
  }

  return (
    <div className="grid gap-2">
      <video
        key={reloads}
        ref={ref}
        className="max-h-[65vh] w-full rounded-lg bg-black"
        src={apiUrl(material.url)}
        controls
        autoPlay
        controlsList="nodownload noplaybackrate"
        disablePictureInPicture
        playsInline
        preload="metadata"
        onLoadedMetadata={() => { if (watched() > 0) ref.current.currentTime = watched() }}
        onTimeUpdate={onTimeUpdate}
        onSeeking={onSeeking}
        onRateChange={() => { if (ref.current.playbackRate !== 1) ref.current.playbackRate = 1 }}
        onEnded={onEnded}
        onError={onError}
      />
      <p className="text-xs text-app-muted">Duración {formatDuration(material.duration_seconds)}. Debes verlo completo; no se puede adelantar.</p>
      {error && <div role="alert" className={ALERT_ERROR}>{error}</div>}
    </div>
  )
}

// Zoom del visor de presentaciones: 1 = ajustado al ancho.
const ZOOM_MIN = 0.25
const ZOOM_MAX = 3
const ZOOM_STEP = 0.25
const PAGE_MARGIN = 12
const MAX_CANVAS_PIXELS = 16_000_000

// Presentación PDF página por página, ajustada al ancho y con zoom. Avisa (onAllSeen) al llegar a la última página.
// `children` (el botón Continuar del modal) va en la misma barra que la navegación y el zoom, para dejarle al
// documento todo el alto posible.
function PdfViewer({ material, onAllSeen, children }) {
  const canvasRef = useRef(null)
  const scrollRef = useRef(null)
  const [doc, setDoc] = useState(null)
  const [page, setPage] = useState(1)
  const [zoom, setZoom] = useState(1)
  const [error, setError] = useState(null)

  useEffect(() => {
    let current = true
    // En pdf.js 6 se libera la TAREA de carga (loadingTask.destroy); el documento ya no tiene destroy() y llamarlo
    // rompía la página entera al cerrar el visor ("No se pudo cargar esta página" tras pulsar Continuar).
    let task = null
    const release = () => { task?.destroy().catch(() => {}) }
    Promise.all([loadPdfjs(), apiFile(material.url)])
      .then(([pdfjs, data]) => {
        if (!current) return null
        task = pdfjs.getDocument({ data: new Uint8Array(data) })
        return task.promise
      })
      .then((pdf) => {
        if (pdf && current) setDoc(pdf)
      })
      .catch((e) => current && setError(errorMessage(e, 'No se pudo abrir la presentación.')))
    return () => {
      current = false
      release()
    }
  }, [material.url])

  // Tamaño del área visible: al cambiar (ventana, modal) se vuelve a dibujar nítido.
  const [box, setBox] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const element = scrollRef.current
    if (!element) return undefined
    if (typeof ResizeObserver === 'undefined') {
      setBox({ width: element.clientWidth || 800, height: element.clientHeight || 600 })
      return undefined
    }
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      setBox((current) => (Math.abs(current.width - width) < 2 && Math.abs(current.height - height) < 2 ? current : { width, height }))
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  // Cómo se ajusta la página: 'auto' (diapositivas horizontales completas; documentos verticales al ancho),
  // 'width', 'page', o null = zoom manual (`zoom`, relativo al ancho). Los ajustes se recalculan si cambia el tamaño.
  const [fit, setFit] = useState('auto')
  // Zoom que se está viendo (relativo al ancho), para mostrar el % y para que +/− partan de ahí.
  const [shownZoom, setShownZoom] = useState(1)

  useEffect(() => {
    if (!doc || !box.width) return undefined
    let task = null
    let cancelled = false
    doc.getPage(page).then((pdfPage) => {
      if (cancelled) return
      const canvas = canvasRef.current
      const base = pdfPage.getViewport({ scale: 1 })
      const widthScale = (box.width - PAGE_MARGIN * 2) / base.width
      const pageScale = Math.min(widthScale, (box.height - PAGE_MARGIN * 2) / base.height)
      const mode = fit === 'auto' ? (base.width > base.height ? 'page' : 'width') : fit
      // Ancho: la página ocupa el ancho del visor. Página: cabe entera. Manual: `zoom` veces el ancho, con barras.
      const cssScale = mode === 'page' ? pageScale : mode === 'width' ? widthScale : widthScale * zoom
      setShownZoom(cssScale / widthScale)
      // Nitidez según la pantalla, con tope de píxeles para no agotar la memoria con zoom alto.
      const ratio = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(MAX_CANVAS_PIXELS / (base.width * base.height * cssScale ** 2)))
      const viewport = pdfPage.getViewport({ scale: cssScale * ratio })
      canvas.width = Math.floor(viewport.width)
      canvas.height = Math.floor(viewport.height)
      canvas.style.width = `${Math.floor(viewport.width / ratio)}px`
      canvas.style.height = `${Math.floor(viewport.height / ratio)}px`
      task = pdfPage.render({ canvasContext: canvas.getContext('2d'), viewport })
      task.promise.catch(() => {})
    })
    return () => {
      cancelled = true
      task?.cancel()
    }
  }, [doc, page, zoom, fit, box.width, box.height])

  const total = doc?.numPages ?? material.page_count

  function go(next) {
    setPage(next)
    markActivity()
    scrollRef.current?.scrollTo({ top: 0 })
    if (next >= total) onAllSeen()
  }

  const clamp = (value) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(value * 100) / 100))
  // +/− parten del zoom que se está viendo (aunque venga de un ajuste) y pasan a zoom manual.
  function zoomBy(step) {
    setFit(null)
    setZoom(clamp(shownZoom + step))
  }
  const shownZoomRef = useRef(1)
  useEffect(() => { shownZoomRef.current = shownZoom }, [shownZoom])

  // Ctrl + rueda del mouse: zoom (sin que el navegador amplíe toda la página).
  useEffect(() => {
    const element = scrollRef.current
    if (!element) return undefined
    const onWheel = (event) => {
      if (!event.ctrlKey) return
      event.preventDefault()
      setFit(null)
      setZoom(clamp(shownZoomRef.current + (event.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP)))
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [])

  useEffect(() => {
    if (doc && total === 1) onAllSeen()
  }, [doc, total, onAllSeen])

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {/* Con zoom, la página se recorre con las barras de desplazamiento de este recuadro. */}
      <div ref={scrollRef} className="min-h-[240px] flex-1 overflow-auto rounded-lg border border-app bg-gray-200">
        {!doc && !error && <p className="p-6 text-sm text-app-muted">Cargando presentación...</p>}
        {/* w-max + min-w-full: centrada si es más angosta que el visor; si es más ancha, se desplaza. */}
        <div className="w-max min-w-full" style={{ padding: PAGE_MARGIN }}>
          <canvas ref={canvasRef} className={cn('mx-auto block bg-white shadow-md', !doc && 'hidden')} />
        </div>
      </div>
      {error && <div role="alert" className={ALERT_ERROR}>{error}</div>}
      {/* Una sola barra: páginas a la izquierda, zoom al centro y Continuar a la derecha. */}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex items-center gap-2">
          <Button type="button" variant="secondary" size="sm" disabled={!doc || page === 1} onClick={() => go(page - 1)}>Anterior</Button>
          <span className="whitespace-nowrap text-sm text-app-muted">Página {page} de {total}</span>
          <Button type="button" variant="secondary" size="sm" disabled={!doc || page >= total} onClick={() => go(page + 1)}>Siguiente</Button>
        </div>
        <div className="flex items-center gap-1.5">
          <Button type="button" variant="secondary" size="sm" aria-label="Alejar" disabled={!doc || shownZoom <= ZOOM_MIN} onClick={() => zoomBy(-ZOOM_STEP)}>
            <ZoomOut className="size-4" aria-hidden="true" />
          </Button>
          <span className="w-12 text-center text-sm tabular-nums text-app" aria-live="polite">{Math.round(shownZoom * 100)} %</span>
          <Button type="button" variant="secondary" size="sm" aria-label="Acercar" disabled={!doc || shownZoom >= ZOOM_MAX} onClick={() => zoomBy(ZOOM_STEP)}>
            <ZoomIn className="size-4" aria-hidden="true" />
          </Button>
          <Button type="button" variant="secondary" size="sm" title="Ajustar al ancho" disabled={!doc} onClick={() => setFit('width')}>
            <MoveHorizontal className="size-4" aria-hidden="true" /> Ancho
          </Button>
          <Button type="button" variant="secondary" size="sm" title="Ver la página completa" disabled={!doc} onClick={() => setFit('page')}>
            <Maximize2 className="size-4" aria-hidden="true" /> Página completa
          </Button>
        </div>
        {children}
      </div>
    </div>
  )
}

// Ventana sobre la pantalla con el video o la presentación. «Continuar» se habilita al terminar el video o llegar a
// la última página; registra el material como visto y cierra. Cerrar antes (X o Esc) no lo marca como visto.
function MaterialModal({ material, progress, onClose, onDone }) {
  const [finished, setFinished] = useState(Boolean(material.completed))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const isVideo = material.kind === 'video'

  useEffect(() => {
    const onKey = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  async function onContinue() {
    if (material.completed) {
      onClose()
      return
    }
    setError(null)
    setSaving(true)
    try {
      await complete(material)
      onDone()
    } catch (e) {
      setError(errorMessage(e, 'No se pudo registrar el material como visto.'))
    } finally {
      setSaving(false)
    }
  }

  const continueButton = (
    <Button
      type="button"
      disabled={!finished || saving}
      title={finished ? undefined : isVideo ? 'Se habilita cuando termine el video' : 'Se habilita al llegar a la última página'}
      onClick={onContinue}
    >
      {saving ? 'Guardando...' : 'Continuar'}
    </Button>
  )

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      {/* La presentación usa casi toda la pantalla (alto fijo: el visor ocupa lo que sobra); el video, lo que necesite. */}
      <section role="dialog" aria-modal="true" aria-labelledby="material-modal-title" className={cn(
        'flex w-full flex-col gap-4 rounded-xl border border-app bg-surface p-5 shadow-xl',
        isVideo ? 'max-h-[95vh] max-w-4xl overflow-y-auto' : 'h-[94vh] max-w-6xl',
      )}>
        <div className="flex items-center gap-2">
          <h2 id="material-modal-title" className="flex-1 text-lg font-semibold text-app">{material.title}</h2>
          <button type="button" className="rounded p-1 text-app-muted hover:text-primary" aria-label="Cerrar" onClick={onClose}>
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>
        {error && <div role="alert" className={ALERT_ERROR}>{error}</div>}
        {isVideo ? (
          <>
            <VideoPlayer material={material} progress={progress} onEnded={() => setFinished(true)} />
            <div className="flex items-center justify-end gap-3">
              {!finished && <span className="text-xs text-app-muted">El botón se habilita cuando termine el video.</span>}
              {continueButton}
            </div>
          </>
        ) : (
          <PdfViewer material={material} onAllSeen={() => setFinished(true)}>{continueButton}</PdfViewer>
        )}
      </section>
    </div>
  )
}

/**
 * Material de apoyo de una evaluación: cada video o presentación se abre en un modal desde su botón, en orden, y hasta
 * terminarlo todo el formulario no aparece. `children` es el formulario.
 */
export function MaterialGate({ evaluation, children }) {
  const [materials, setMaterials] = useState(null)
  const [error, setError] = useState(null)
  const [open, setOpen] = useState(null)
  // Hasta dónde llegó cada video (id -> segundos); sobrevive a cerrar y abrir el modal.
  const watchedRef = useRef({})
  const [progress] = useState(() => ({
    read: (id) => watchedRef.current[id] ?? 0,
    save: (id, seconds) => { watchedRef.current[id] = seconds },
  }))
  const hasMaterials = evaluation.materials > 0

  useEffect(() => {
    if (!hasMaterials) return
    api(`/questions/evaluations/${evaluation.id}/materials/?participant=1`)
      .then(setMaterials)
      .catch((e) => setError(errorMessage(e)))
  }, [evaluation.id, hasMaterials])

  if (!hasMaterials) return children
  if (error) return <div role="alert" className={ALERT_ERROR}>{error}</div>
  if (!materials) return <p className="text-sm text-app-muted">Cargando material de apoyo...</p>

  const pending = materials.filter((m) => !m.completed).length
  const current = materials.find((m) => m.id === open)

  function markDone(id) {
    setMaterials((list) => list.map((m) => (m.id === id ? { ...m, completed: true } : m)))
    setOpen(null)
  }

  return (
    <div className="space-y-4">
      <Card>
        <h3 className="text-base font-semibold text-app">Material de apoyo</h3>
        <p className="mt-1 text-sm text-app-muted">
          {pending > 0
            ? `Antes de responder debes ver todo el material: ${materials.length - pending} de ${materials.length} terminado(s).`
            : 'Terminaste el material de apoyo. Ya puedes responder la evaluación.'}
        </p>
        <ol className="mt-3 grid gap-2">
          {materials.map((m, index) => {
            // Se ven en orden: un material se habilita cuando los anteriores están terminados.
            const locked = !m.completed && materials.slice(0, index).some((prev) => !prev.completed)
            const isVideo = m.kind === 'video'
            const Icon = m.completed ? CheckCircle2 : locked ? Lock : isVideo ? Film : FileText
            return (
              <li key={m.id} className={cn('flex flex-wrap items-center gap-2 rounded-lg border border-app px-3 py-2.5 text-sm', locked && 'opacity-60')}>
                <Icon className={cn('size-4 shrink-0', m.completed ? 'text-green-600' : 'text-primary')} aria-hidden="true" />
                <span className="min-w-0 flex-1 font-medium text-app">{m.title}</span>
                <span className="text-xs text-app-muted">
                  {m.completed
                    ? 'Visto'
                    : isVideo
                      ? `Video${m.extension ? ` ${m.extension.slice(1).toUpperCase()}` : ''} · ${formatDuration(m.duration_seconds)}`
                      : `Presentación${m.extension ? ` ${m.extension.slice(1).toUpperCase()}` : ''} · ${m.page_count} pág.`}
                </span>
                <Button type="button" size="sm" variant={m.completed ? 'secondary' : 'primary'} disabled={locked} onClick={() => setOpen(m.id)}>
                  {isVideo && <PlayCircle className="size-4" aria-hidden="true" />}
                  {m.completed ? 'Ver de nuevo' : isVideo ? 'Ver video' : 'Ver presentación'}
                </Button>
              </li>
            )
          })}
        </ol>
      </Card>
      {current && (
        <MaterialModal
          key={current.id}
          material={current}
          progress={progress}
          onClose={() => setOpen(null)}
          onDone={() => markDone(current.id)}
        />
      )}
      {pending === 0 ? children : (
        <Card className="flex items-center gap-2 text-sm text-app-muted">
          <Lock className="size-4 shrink-0" aria-hidden="true" />
          La evaluación se habilita cuando termines de ver todo el material.
        </Card>
      )}
    </div>
  )
}
