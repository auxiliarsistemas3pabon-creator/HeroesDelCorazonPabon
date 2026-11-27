// Respuesta única a cualquier acceso sin permiso: rutas fuera de /admin/, rutas de /admin/ abiertas sin sesión,
// rutas que el rol no tiene y rutas inexistentes. No dice si la ruta existe ni a dónde ir: no orienta a quien prueba URLs.
// `inline` se usa dentro del Layout (con sesión); sin él ocupa toda la pantalla.
export function Unauthorized({ inline = false }) {
  const message = <p role="alert" className="text-lg font-semibold text-app">Acceso no autorizado.</p>
  if (inline) return <div className="flex min-h-[50vh] items-center justify-center p-6">{message}</div>
  return <main className="flex min-h-dvh items-center justify-center bg-app p-6">{message}</main>
}
