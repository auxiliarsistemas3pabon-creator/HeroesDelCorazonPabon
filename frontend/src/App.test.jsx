
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, cleanup } from '@testing-library/react'
import App from './App'

// =====================================================
// MOCK DEL CONTEXTO DE AUTENTICACIÓN
// =====================================================

const { mockUseAuth } = vi.hoisted(() => ({
  mockUseAuth: vi.fn(),
}))

vi.mock('./context/AuthContext', () => ({
  AuthProvider: ({ children }) => children,
  useAuth: mockUseAuth,
}))

// =====================================================
// MOCK DE LAS PÁGINAS
// Conservamos Layout.jsx REAL
// =====================================================

vi.mock('./pages/DashboardPage', () => ({
  DashboardPage: () => <div>DashboardPage</div>,
}))

vi.mock('./pages/EvaluationPage', () => ({
  EvaluationPage: () => <div>EvaluationPage</div>,
}))

vi.mock('./pages/EvaluationsListPage', () => ({
  EvaluationsListPage: () => <div>EvaluationsListPage</div>,
}))

vi.mock('./pages/FormCreatePage', () => ({
  FormCreatePage: () => <div>FormCreatePage</div>,
}))

vi.mock('./pages/FormProgramPage', () => ({
  FormProgramPage: () => <div>FormProgramPage</div>,
}))

vi.mock('./pages/LoginPage', () => ({
  LoginPage: () => <div>LoginPage</div>,
}))

vi.mock('./pages/ResultsPage', () => ({
  ResultsPage: () => <div>ResultsPage</div>,
}))

vi.mock('./pages/StaffImportPage', () => ({
  StaffImportPage: () => <div>StaffImportPage</div>,
}))

vi.mock('./pages/UsersAdminPage', () => ({
  UsersAdminPage: () => <div>UsersAdminPage</div>,
}))

// =====================================================
// PRUEBAS DE APP
// =====================================================

describe('App.jsx - Rutas, autenticación y permisos', () => {

  const usuario = {
    first_name: 'Usuario',
    last_name: 'Prueba',
    role: 'collaborator',
    password_change_required: false,
  }

  beforeEach(() => {
    cleanup()

    mockUseAuth.mockReturnValue({
      user: usuario,
      loading: false,
      logout: vi.fn(),
      realtimeStatus: 'disconnected',
      realtimeNotice: '',
    })
  })

  afterEach(() => {
    cleanup()
  })

  // Función para navegar a una ruta
  const renderApp = (path = '/') => {
    // La app vive bajo /admin: los tests escriben la ruta interna y aquí se agrega el prefijo.
    window.history.pushState({}, '', `/admin${path === '/' ? '' : path}`)
    return render(<App />)
  }

  // ===================================================
  // 1. RUTAS PÚBLICAS
  // ===================================================

  it('debe mostrar Login', () => {
    renderApp('/login')

    expect(screen.getByText('LoginPage')).toBeInTheDocument()
  })

  it('debe mostrar Login en la ruta raíz', () => {
    renderApp('/')

    expect(screen.getByText('LoginPage')).toBeInTheDocument()
  })

  // ===================================================
  // 2. AUTENTICACIÓN DEL LAYOUT
  // ===================================================

  it('no debe mostrar contenido mientras carga la sesión', () => {
    mockUseAuth.mockReturnValue({
      user: null,
      loading: true,
    })

    renderApp('/results')

    expect(screen.queryByText('ResultsPage')).not.toBeInTheDocument()
    expect(screen.queryByText('LoginPage')).not.toBeInTheDocument()
  })

  it.each(['/results', '/dashboard', '/users', '/ruta-inexistente'])(
    'sin sesión, /admin%s responde Acceso no autorizado (no lleva al login)',
    (path) => {
      mockUseAuth.mockReturnValue({
        user: null,
        loading: false,
      })

      renderApp(path)

      expect(screen.getByRole('alert')).toHaveTextContent('Acceso no autorizado.')
      expect(screen.queryByText('LoginPage')).not.toBeInTheDocument()
      expect(window.location.pathname).toBe(`/admin${path}`)
    }
  )

  it('si la sesión se pierde estando dentro (Salir, inactividad), vuelve al login', async () => {
    const auth = {
      user: { ...usuario, role: 'boss' },
      loading: false,
      logout: vi.fn(),
      realtimeStatus: 'disconnected',
      realtimeNotice: '',
    }
    mockUseAuth.mockImplementation(() => auth)
    const { rerender } = renderApp('/dashboard')
    expect(await screen.findByText('DashboardPage')).toBeInTheDocument()

    auth.user = null
    rerender(<App />)

    expect(await screen.findByText('LoginPage')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/admin/login')
  })

  // ===================================================
  // 3. DASHBOARD SEGÚN ROL
  // ===================================================

  it.each(['boss', 'superadmin'])(
    'debe mostrar Dashboard para el rol %s',
    async (role) => {
      mockUseAuth.mockReturnValue({
        user: { ...usuario, role },
        loading: false,
        logout: vi.fn(),
        realtimeStatus: 'disconnected',
        realtimeNotice: '',
      })

      renderApp('/dashboard')

      expect(await screen.findByText('DashboardPage')).toBeInTheDocument()
    }
  )

  it('collaborator en /dashboard ve Acceso no autorizado', async () => {
    renderApp('/dashboard')

    expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText('DashboardPage')).not.toBeInTheDocument()
  })

  // ===================================================
  // 4. PROTECCIÓN DE STAFF
  // ===================================================

  it('debe permitir Staff a superadmin', async () => {
    mockUseAuth.mockReturnValue({
      user: { ...usuario, role: 'superadmin' },
      loading: false,
      logout: vi.fn(),
      realtimeStatus: 'disconnected',
      realtimeNotice: '',
    })

    renderApp('/staff')

    expect(await screen.findByText('StaffImportPage')).toBeInTheDocument()
  })

  it.each(['boss', 'collaborator'])(
    'debe impedir acceso a Staff para %s',
    async (role) => {
      mockUseAuth.mockReturnValue({
        user: { ...usuario, role },
        loading: false,
        logout: vi.fn(),
        realtimeStatus: 'disconnected',
        realtimeNotice: '',
      })

      renderApp('/staff')

      expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
      expect(screen.queryByText('StaffImportPage')).not.toBeInTheDocument()
    }
  )

  // ===================================================
  // 5. RUTAS INTERNAS
  // ===================================================

  const asRole = (role) => mockUseAuth.mockReturnValue({
    user: { ...usuario, role },
    loading: false,
    logout: vi.fn(),
    realtimeStatus: 'disconnected',
    realtimeNotice: '',
  })

  it('debe mostrar Evaluar al colaborador', async () => {
    renderApp('/evaluations')

    expect(await screen.findByText('EvaluationPage')).toBeInTheDocument()
  })

  it.each([
    ['/results', 'ResultsPage'],
    ['/evaluations-list', 'EvaluationsListPage'],
    ['/create', 'FormCreatePage'],
    ['/program', 'FormProgramPage'],
  ])('debe mostrar %s al jefe', async (path, page) => {
    asRole('boss')
    renderApp(path)

    expect(await screen.findByText(page)).toBeInTheDocument()
  })

  // ===================================================
  // 5b. URL ESCRITA A MANO SIN PERMISO: ACCESO NO AUTORIZADO (SIN REDIRIGIR)
  // ===================================================

  it.each([
    ['/results', 'ResultsPage'],
    ['/evaluations-list', 'EvaluationsListPage'],
    ['/create', 'FormCreatePage'],
    ['/program', 'FormProgramPage'],
    ['/users', 'UsersAdminPage'],
  ])('el colaborador en %s ve Acceso no autorizado', async (path, page) => {
    renderApp(path)

    expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText(page)).not.toBeInTheDocument()
    expect(window.location.pathname).toBe(`/admin${path}`)
  })

  it('el superadmin en /evaluations ve Acceso no autorizado (no participa en evaluaciones)', async () => {
    asRole('superadmin')
    renderApp('/evaluations')

    expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText('EvaluationPage')).not.toBeInTheDocument()
  })

  it.each(['/evaluations', '/self-evaluation'])('el coordinador (boss) también evalúa: puede abrir %s', async (path) => {
    asRole('boss')
    renderApp(path)

    expect(await screen.findByText('EvaluationPage')).toBeInTheDocument()
    expect(window.location.pathname).toBe(`/admin${path}`)
  })

  it('un rol sin páginas propias ve Acceso no autorizado', async () => {
    asRole('personal')
    renderApp('/create')

    expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText('FormCreatePage')).not.toBeInTheDocument()
  })

  // ===================================================
  // 6. RUTA DESCONOCIDA
  // ===================================================

  it.each(['/index.html', '/ruta-inexistente'])('con sesión, %s responde Acceso no autorizado', async (path) => {
    asRole('boss')
    renderApp(path)

    expect(await screen.findByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText('DashboardPage')).not.toBeInTheDocument()
    expect(window.location.pathname).toBe(`/admin${path}`)
  })

})

describe('App fuera de /admin/', () => {
  it.each(['/', '/login', '/dashboard', '/program', '/users'])('%s responde Acceso no autorizado (la app vive en /admin/)', (path) => {
    window.history.pushState({}, '', path)
    render(<App />)
    expect(screen.getByRole('alert')).toHaveTextContent('Acceso no autorizado.')
    expect(screen.queryByText('LoginPage')).not.toBeInTheDocument()
    cleanup()
  })
})
