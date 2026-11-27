import { useEffect, useState } from 'react'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { ALERT_ERROR, ALERT_OK, FIELD, LABEL, PAGE_SUBTITLE, PAGE_TITLE } from '../components/ui/styles'
import { useAuth } from '../context/AuthContext'
import { api, errorMessage } from '../lib/api'
import { RATING_SCALES, RETIRED_SCALES, registerCustomScales } from '../lib/ratingScales'

const URL = '/questions/rating-scales/'
const MIN_LEVELS = 2
const MAX_LEVELS = 10
const EMPTY_FORM = { name: '', levels: ['', '', ''], notApplicable: false }

// «Tipos de calificación» (coordinador y superadmin): crear escalas propias para usarlas en «Crear evaluación».
// Los niveles se escriben de menor a mayor; el sistema les asigna 1, 2, 3… («No aplica» vale 0 y no promedia).
export function RatingScalesPage() {
  const { user } = useAuth()
  const [scales, setScales] = useState(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let current = true
    api(URL)
      .then((list) => { if (current) setScales(list) })
      .catch((e) => { if (current) setError(errorMessage(e)) })
    return () => { current = false }
  }, [])

  // La lista de la página y el registro que usan las demás pantallas se actualizan juntos.
  function applyScales(list) {
    setScales(list)
    registerCustomScales(list)
  }

  const setLevel = (index, value) => setForm((f) => ({ ...f, levels: f.levels.map((level, i) => (i === index ? value : level)) }))
  const addLevel = () => setForm((f) => ({ ...f, levels: [...f.levels, ''] }))
  const removeLevel = (index) => setForm((f) => ({ ...f, levels: f.levels.filter((_, i) => i !== index) }))
  const moveLevel = (index, delta) => setForm((f) => {
    const levels = [...f.levels]
    const target = index + delta
    ;[levels[index], levels[target]] = [levels[target], levels[index]]
    return { ...f, levels }
  })

  const cleanLevels = form.levels.map((level) => level.trim())
  const canSave = form.name.trim() && cleanLevels.length >= MIN_LEVELS && cleanLevels.every(Boolean)

  async function create(event) {
    event.preventDefault()
    setError(''); setNotice(''); setSaving(true)
    try {
      const created = await api(URL, { method: 'POST', body: { name: form.name.trim(), levels: cleanLevels, not_applicable: form.notApplicable } })
      applyScales([...scales, created].sort((a, b) => a.name.localeCompare(b.name)))
      setForm(EMPTY_FORM)
      setNotice(`Tipo de calificación «${created.name}» creado. Ya puedes elegirlo en «Crear Evaluación».`)
    } catch (e) { setError(errorMessage(e)) }
    finally { setSaving(false) }
  }

  async function remove(scale) {
    if (!window.confirm(`¿Quitar el tipo de calificación «${scale.name}»?`)) return
    setError(''); setNotice('')
    try {
      const result = await api(`${URL}${scale.id}/`, { method: 'DELETE' })
      if (result?.deactivated) {
        applyScales(scales.map((item) => (item.id === scale.id ? { ...item, is_active: false } : item)))
        setNotice(`«${scale.name}» está en uso por evaluaciones: se desactivó y ya no aparece para evaluaciones nuevas.`)
      } else {
        applyScales(scales.filter((item) => item.id !== scale.id))
        setNotice(`Tipo de calificación «${scale.name}» quitado.`)
      }
    } catch (e) { setError(errorMessage(e)) }
  }

  const canRemove = (scale) => user.role === 'superadmin' || scale.created_by === user.id
  const builtin = Object.entries(RATING_SCALES).filter(([key]) => !RETIRED_SCALES.has(key))

  return (
    <div className="space-y-6">
      <div>
        <h1 className={PAGE_TITLE}>Tipos de calificación</h1>
        <p className={PAGE_SUBTITLE}>Crea escalas propias para usarlas al crear una evaluación.</p>
      </div>
      {error && <div role="alert" className={ALERT_ERROR}>{error}</div>}
      {notice && <div role="status" className={ALERT_OK}>{notice}</div>}

      <Card>
        <h2 className="text-base font-semibold text-app">Nuevo tipo de calificación</h2>
        <form className="mt-4 grid gap-4" onSubmit={create}>
          <label className={LABEL}>
            Nombre
            <input className={FIELD} value={form.name} maxLength={100} placeholder="Ej. Nivel de satisfacción"
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} required />
          </label>
          <fieldset className="grid gap-2">
            <legend className={LABEL}>Niveles, de menor a mayor</legend>
            {form.levels.map((level, index) => (
              <div key={index} className="flex flex-wrap items-center gap-2">
                <span className="w-6 text-right text-sm font-semibold text-app-muted">{index + 1}</span>
                <input className={`${FIELD} min-w-48 flex-1`} value={level} maxLength={40}
                  aria-label={`Nivel ${index + 1}`} placeholder={index === 0 ? 'Ej. Muy bajo' : `Nivel ${index + 1}`}
                  onChange={(e) => setLevel(index, e.target.value)} />
                <Button type="button" variant="secondary" size="sm" disabled={index === 0} onClick={() => moveLevel(index, -1)} aria-label={`Subir nivel ${index + 1}`}>↑</Button>
                <Button type="button" variant="secondary" size="sm" disabled={index === form.levels.length - 1} onClick={() => moveLevel(index, 1)} aria-label={`Bajar nivel ${index + 1}`}>↓</Button>
                <Button type="button" variant="secondary" size="sm" disabled={form.levels.length <= MIN_LEVELS} onClick={() => removeLevel(index)}>Quitar</Button>
              </div>
            ))}
            <div>
              <Button type="button" variant="secondary" size="sm" disabled={form.levels.length >= MAX_LEVELS} onClick={addLevel}>+ Agregar nivel</Button>
            </div>
            <p className="text-xs text-app-muted">Entre {MIN_LEVELS} y {MAX_LEVELS} niveles. El primero vale 1 y el último {form.levels.length}; los promedios se muestran con el nombre del nivel más cercano.</p>
          </fieldset>
          <label className="flex items-center gap-2 text-sm text-app">
            <input type="checkbox" className="accent-primary" checked={form.notApplicable}
              onChange={(e) => setForm((f) => ({ ...f, notApplicable: e.target.checked }))} />
            Incluir la opción «No aplica» (no cuenta para el promedio)
          </label>
          <div className="flex justify-end">
            <Button type="submit" loading={saving} disabled={!canSave}>Guardar tipo de calificación</Button>
          </div>
        </form>
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-app">Tipos creados</h2>
        {!scales ? <p className="mt-3 text-sm text-app-muted">Cargando…</p>
          : scales.length === 0 ? <p className="mt-3 text-sm text-app-muted">Aún no hay tipos de calificación creados.</p>
          : (
            <ul className="mt-3 grid gap-2">
              {scales.map((scale) => (
                <li key={scale.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-app px-3 py-2.5">
                  <span className="min-w-0">
                    <strong className="text-app">{scale.name}</strong>{' '}
                    {!scale.is_active && <small className="rounded bg-app-muted px-1.5 py-0.5 text-xs text-app-muted">Desactivado</small>}
                    {scale.used && <small className="ml-1 rounded bg-primary/10 px-1.5 py-0.5 text-xs text-primary">En uso</small>}
                    <small className="block text-xs text-app-muted">
                      {[...scale.options].sort((a, b) => (a.score || 99) - (b.score || 99)).map((option) => option.label).join(' · ')}
                    </small>
                  </span>
                  {scale.is_active && canRemove(scale) && <Button type="button" variant="secondary" size="sm" onClick={() => remove(scale)}>Quitar</Button>}
                </li>
              ))}
            </ul>
          )}
      </Card>

      <Card>
        <h2 className="text-base font-semibold text-app">Tipos incluidos en el sistema</h2>
        <ul className="mt-3 grid gap-1 text-sm">
          {builtin.map(([key, scale]) => (
            <li key={key}><strong className="text-app">{scale.label}</strong> <span className="text-app-muted">— {scale.description}</span></li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
