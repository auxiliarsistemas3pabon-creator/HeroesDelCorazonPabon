import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EvaluationPage } from './EvaluationPage'

const { mockApi } = vi.hoisted(() => ({ mockApi: vi.fn() }))
vi.mock('../lib/api', () => ({ api: mockApi, apiFile: vi.fn(), apiUrl: (path) => `/api/v1${path}`, errorMessage: vi.fn() }))
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ user: { id: 7, first_name: 'Yo', last_name: 'Mismo', area: 'Sistemas' } }) }))

const video = { id: 1, title: 'Inducción', kind: 'video', duration_seconds: 90, page_count: 0, url: '/questions/materials/1/file/' }
const slides = { id: 2, title: 'Presentación', kind: 'document', duration_seconds: 0, page_count: 4, url: '/questions/materials/2/file/' }

function setup(materials) {
  mockApi.mockImplementation((path) => {
    if (path === '/questions/evaluations/?participant=1') return Promise.resolve([{
      id: 20, name: 'Autoevaluación con material', kind: 'self', areas: null, rating_type: 'quantitative',
      random_selection: false, remaining: 1, closes_on: null, categories: 1, criteria: 1, materials: materials.length,
    }])
    if (path.startsWith('/questions/evaluations/20/materials/')) return Promise.resolve(materials)
    if (path.startsWith('/questions/form/')) return Promise.resolve([])
    if (path === '/users/collaborators/') return Promise.resolve([])
    if (path.startsWith('/questions/quota/')) return Promise.resolve({ limit: 1, used: 0, personal: [], assigned: null })
    return Promise.resolve([])
  })
}

describe('EvaluationPage con material de apoyo', () => {
  beforeEach(() => { mockApi.mockReset() })

  it('bloquea la autoevaluación hasta terminar de ver el material, en orden', async () => {
    setup([{ ...video, completed: false }, { ...slides, completed: false }])
    render(<EvaluationPage kind="self" />)
    fireEvent.click(await screen.findByRole('button', { name: /Autoevaluación con material/ }))

    expect(await screen.findByText(/0 de 2 terminado/)).toBeInTheDocument()
    expect(screen.getByText(/se habilita cuando termines de ver todo el material/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Enviar' })).not.toBeInTheDocument()
    // El video no aparece en la pantalla: hay un botón «Ver video». La presentación espera a que termine el video.
    expect(document.querySelector('video')).toBeNull()
    expect(screen.getByRole('button', { name: 'Ver presentación' })).toBeDisabled()

    // Se abre en un modal; «Continuar» se habilita solo cuando termina el video.
    fireEvent.click(screen.getByRole('button', { name: 'Ver video' }))
    const dialog = screen.getByRole('dialog')
    expect(dialog.querySelector('video')).toHaveAttribute('src', '/api/v1/questions/materials/1/file/')
    const continuar = screen.getByRole('button', { name: 'Continuar' })
    expect(continuar).toBeDisabled()
    fireEvent.ended(dialog.querySelector('video'))
    expect(continuar).toBeEnabled()
    fireEvent.click(continuar)

    // Registrado como visto: se cierra el modal y se habilita la presentación.
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(mockApi).toHaveBeenCalledWith('/questions/materials/1/complete/', { method: 'POST' })
    expect(screen.getByText(/1 de 2 terminado/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ver presentación' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Enviar' })).not.toBeInTheDocument()
  })

  it('cerrar el modal antes de terminar no marca el video como visto', async () => {
    setup([{ ...video, completed: false }])
    render(<EvaluationPage kind="self" />)
    fireEvent.click(await screen.findByRole('button', { name: /Autoevaluación con material/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Ver video' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(mockApi).not.toHaveBeenCalledWith('/questions/materials/1/complete/', expect.anything())
    expect(screen.getByText(/0 de 1 terminado/)).toBeInTheDocument()
  })

  it('con todo el material visto muestra el formulario', async () => {
    setup([{ ...video, completed: true }, { ...slides, completed: true }])
    render(<EvaluationPage kind="self" />)
    fireEvent.click(await screen.findByRole('button', { name: /Autoevaluación con material/ }))

    expect(await screen.findByText(/Terminaste el material de apoyo/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Enviar' })).toBeInTheDocument()
  })

  it('sin material la evaluación se muestra como siempre', async () => {
    setup([])
    render(<EvaluationPage kind="self" />)
    fireEvent.click(await screen.findByRole('button', { name: /Autoevaluación con material/ }))
    expect(await screen.findByRole('button', { name: 'Enviar' })).toBeInTheDocument()
    expect(mockApi).not.toHaveBeenCalledWith(expect.stringContaining('/materials/'))
  })
})
