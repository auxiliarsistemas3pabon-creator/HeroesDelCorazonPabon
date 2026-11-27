import { FileText, Film, Upload, X } from 'lucide-react'
import { Button } from './ui/Button'
import { ALERT_ERROR, ALERT_OK, FIELD, LABEL } from './ui/styles'
import { cn } from '../lib/cn'
import { fileExtension, formatDuration, formatSize, MATERIAL_ACCEPT, MATERIAL_MAX_FILES, MATERIAL_MAX_MB } from '../lib/materials'
import { useEvaluationProgram } from '../lib/useEvaluationProgram'

// Envuelve useEvaluationProgram + EvaluationProgramFields para una evaluación concreta.
// Se usa con `key={evaluation?.id ?? 'none'}` desde quien la llama: al cambiar de evaluación
// este componente se remonta entero, así el hook arranca con el estado de la nueva evaluación
// sin necesitar un efecto que resetee los campos a mano.
export function EvaluationProgramEditor({ evaluation, staff, onSaved, disabled = false, createNew = false, kind }) {
  const program = useEvaluationProgram({ evaluation, staff, onSaved, createNew, kind })
  return <EvaluationProgramFields program={program} disabled={disabled} createNew={createNew} />
}

// Casilla de una lista (área o colaborador). min-w-0 + break-words: los nombres largos bajan de línea en celular.
const OPTION = 'flex min-w-0 items-center gap-2 rounded-lg border border-app px-3 py-2.5 text-sm text-app'

// Campos de la "programación" de una evaluación (áreas, modo de selección, fecha de cierre y límite
// mensual). `program` viene de useEvaluationProgram. `disabled` deshabilita todo el bloque,
// por ejemplo mientras no se ha elegido ninguna evaluación en el formulario de creación.
//
// Una sola columna, sección tras sección. Responsive con "container queries" (@container): las listas de áreas y
// colaboradores toman más o menos columnas según el ANCHO DEL FORMULARIO (no el de la pantalla), así se ve bien en la
// página y también dentro de la lista de evaluaciones.
export function EvaluationProgramFields({ program, disabled = false, createNew = false }) {
  const {
    availableAreas,
    value, setValue,
    randomSelection, setRandomSelection,
    closeDate, setCloseDate, minCloseDate,
    selectedAreas, toggleArea, selectAllAreas,
    scopedStaff, scopedEvaluators, allAreasSelected,
    evaluatorIds, setAllEvaluators, toggleEvaluator, evaluatorsInvalid,
    validLimit, maxLimit, hasChanges, isSelf = false,
    loading, busy, error, message,
    materials = [], addMaterials, removeMaterial, materialError, reading = false, uploadStatus, uploadedCount = 0,
    submit,
  } = program

  // Se bloquea todo mientras carga el límite mensual o se guarda, para evitar ediciones sobre datos a medias.
  const fieldsDisabled = disabled || loading || busy
  // Material de apoyo: solo al crear una programación individual (autoevaluación).
  const withMaterials = isSelf && createNew

  return (
    <form onSubmit={submit} className="@container grid gap-4">
      <fieldset className="grid min-w-0 gap-2" disabled={fieldsDisabled}>
        <legend className={LABEL}>Área(s) a evaluar</legend>
        <label className={OPTION}>
          <input className="accent-primary" type="checkbox" checked={allAreasSelected} onChange={selectAllAreas} />
          Todas las áreas
        </label>
        <div className="grid gap-2 @xs:grid-cols-2 @3xl:grid-cols-3 @6xl:grid-cols-4">
          {availableAreas.map((area) => (
            <label key={area} className={OPTION}>
              <input
                className="shrink-0 accent-primary"
                type="checkbox"
                checked={selectedAreas === null || selectedAreas.includes(area)}
                onChange={() => toggleArea(area)}
              />
              <span className="min-w-0 break-words">{area}</span>
            </label>
          ))}
        </div>
        <p className="text-xs text-app-muted">
          {isSelf
            ? 'Autoevaluación: cada colaborador de las áreas seleccionadas se evalúa a sí mismo. «Todas las áreas» la habilita en todas.'
            : 'Cada colaborador solo podrá evaluar personas de su propia área. «Todas las áreas» habilita la evaluación en todas.'}
        </p>
      </fieldset>

      <fieldset className="grid min-w-0 gap-2" disabled={fieldsDisabled}>
        <legend className={LABEL}>Usuarios que van a evaluar</legend>
        <label className={OPTION}>
          <input
            className="accent-primary"
            type="checkbox"
            checked={evaluatorIds === null}
            onChange={(event) => setAllEvaluators(event.target.checked)}
          />
          Todos los colaboradores de las áreas seleccionadas
        </label>
        {scopedEvaluators.length === 0 && <p className="text-sm text-app-muted">No hay colaboradores en las áreas seleccionadas.</p>}
        <div className="grid max-h-64 gap-2 overflow-y-auto @sm:grid-cols-2 @4xl:grid-cols-3">
          {scopedEvaluators.map((person) => (
            <label key={person.id} className={OPTION}>
              <input
                className="shrink-0 accent-primary"
                type="checkbox"
                checked={evaluatorIds === null || evaluatorIds.includes(person.id)}
                onChange={() => toggleEvaluator(person.id)}
              />
              {/* El área va debajo del nombre: al lado, un área larga aplastaba el nombre en pantallas angostas. */}
              <span className="min-w-0 flex-1">
                <span className="block break-words">{person.first_name} {person.last_name}</span>
                <span className="block break-words text-xs text-app-muted">{person.area}</span>
              </span>
            </label>
          ))}
        </div>
        <p className="text-xs text-app-muted">
          {evaluatorsInvalid
            ? 'Selecciona al menos un colaborador.'
            : `${evaluatorIds === null ? scopedEvaluators.length : evaluatorIds.length} colaborador(es) evaluarán. No cambia la selección manual o aleatoria de los usuarios a evaluar.`}
        </p>
      </fieldset>

      {withMaterials && (
        <fieldset className="grid min-w-0 gap-2" disabled={fieldsDisabled || reading}>
          <legend className={LABEL}>Material de apoyo (opcional)</legend>
          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-app px-3 py-4 text-center text-sm text-app hover:bg-app-muted">
            <Upload className="size-4 shrink-0" aria-hidden="true" />
            {reading ? 'Leyendo archivo...' : 'Agregar videos o presentaciones'}
            <input
              className="sr-only"
              type="file"
              multiple
              accept={MATERIAL_ACCEPT}
              onChange={(event) => {
                addMaterials(event.target.files)
                event.target.value = ''
              }}
            />
          </label>
          {materials.length > 0 && (
            <ul className="grid gap-2">
              {materials.map((item, index) => (
                <li key={`${item.file.name}-${index}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-app px-3 py-2 text-sm text-app">
                  {item.kind === 'video' ? <Film className="size-4 shrink-0 text-primary" aria-hidden="true" /> : <FileText className="size-4 shrink-0 text-primary" aria-hidden="true" />}
                  <span className="min-w-0 flex-1 truncate">{item.file.name}</span>
                  <span className="shrink-0 text-xs text-app-muted">
                    {item.convert
                      ? `Se conserva en ${fileExtension(item.file)}`
                      : item.kind === 'video' ? formatDuration(item.duration) : item.pages ? `${item.pages} pág.` : 'PDF'} · {formatSize(item.file.size)}
                  </span>
                  {index < uploadedCount
                    ? <span className="shrink-0 text-xs font-medium text-primary">Subido</span>
                    : (
                      <button type="button" className="shrink-0 rounded p-1 text-app-muted hover:text-primary" aria-label={`Quitar ${item.file.name}`} onClick={() => removeMaterial(index)}>
                        <X className="size-4" aria-hidden="true" />
                      </button>
                    )}
                </li>
              ))}
            </ul>
          )}
          {materialError && <div role="alert" className={ALERT_ERROR}>{materialError}</div>}
          <p className="text-xs text-app-muted">
            Videos (MP4, MOV, AVI, WMV, MKV, WebM, 3GP, MPEG y otros) y presentaciones (PowerPoint, Impress, Keynote o PDF).
            Cada archivo se guarda en su formato original; para verlo en la app, el servidor prepara una vista cuando el
            navegador no puede abrirlo (puede tardar unos minutos). Hasta {MATERIAL_MAX_FILES} archivos de {MATERIAL_MAX_MB} MB.
            El colaborador debe ver cada video completo y recorrer todas las páginas antes de poder responder.
          </p>
        </fieldset>
      )}

      <label className={cn(LABEL, 'w-full sm:max-w-xs')}>
        Fecha de cierre
        <input
          className={FIELD}
          type="date"
          value={closeDate}
          min={minCloseDate}
          disabled={fieldsDisabled}
          onChange={(event) => setCloseDate(event.target.value)}
          required
        />
        <span className="text-xs font-normal text-app-muted">La evaluación se cerrará al finalizar ese día.</span>
      </label>

      {/* Individual (autoevaluación): el formulario termina en la fecha de cierre; no hay modo ni cantidad. */}
      {!isSelf && <>
      <fieldset className="grid gap-2" disabled={fieldsDisabled}>
        <legend className={LABEL}>Selección de usuarios</legend>
        <div className="grid gap-2 @sm:grid-cols-2">
          <label className={OPTION}>
            <input className="accent-primary" type="checkbox" checked={!randomSelection} onChange={() => setRandomSelection(false)} />
            Selección manual
          </label>
          <label className={OPTION}>
            <input className="accent-primary" type="checkbox" checked={randomSelection} onChange={() => setRandomSelection(true)} />
            Selección aleatoria
          </label>
        </div>
        <p className="text-xs text-app-muted">
          {randomSelection
            ? `El sistema asigna automáticamente a cada colaborador las personas que va a evaluar, de su misma área (${scopedStaff.length} disponibles).`
            : `Cada colaborador elige a quién evaluar entre las personas de su misma área (${scopedStaff.length} disponibles).`}
        </p>
      </fieldset>

      <label className={cn(LABEL, 'w-full sm:max-w-xs')}>
        Usuarios
        <input
          className={FIELD}
          type="number"
          inputMode="numeric"
          min="1"
          max={maxLimit || undefined}
          step="1"
          value={value}
          placeholder={disabled ? 'Selecciona una evaluación primero' : ''}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => ['-', '+', '.', 'e', 'E'].includes(e.key) && e.preventDefault()}
          required
        />
        <span className="text-xs font-normal text-app-muted">
          {randomSelection
            ? 'Cantidad fija de usuarios que el sistema asigna a cada colaborador; no se puede modificar.'
            : 'Cantidad de usuarios que cada colaborador debe evaluar.'}
          {' '}
          {maxLimit > 0
            ? `Máximo ${maxLimit}: las personas del grupo seleccionado menos 1.`
            : 'El grupo seleccionado no tiene personas para evaluar.'}
        </span>
      </label>
      </>}

      <div className="flex justify-end">
        <Button className="w-full sm:w-auto" type="submit" disabled={fieldsDisabled || reading || !validLimit || evaluatorsInvalid || !hasChanges}>
          {busy ? (uploadStatus ? 'Subiendo...' : 'Guardando...') : createNew ? 'Crear evaluación programada' : 'Guardar programación'}
        </Button>
      </div>

      {uploadStatus && <p className="text-sm text-app-muted" role="status">{uploadStatus} No cierres esta página.</p>}
      {error && <div role="alert" className={ALERT_ERROR}>{error}</div>}
      {message && <div className={ALERT_OK}>{message}</div>}
      {loading && <p className="text-sm text-app-muted">Cargando programación...</p>}
    </form>
  )
}
