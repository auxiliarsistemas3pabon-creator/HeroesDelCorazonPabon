# Despliegue en la intranet de la clínica (HTTPS, sin Docker)

Guía de operación para Sistemas. Describe cómo corre Héroes del Corazón en el servidor de la clínica `172.16.16.154`, con HTTPS propio y SQL Server local. La arquitectura general del código está en el [README](../README.md); el uso diario, en el [manual de usuario](MANUAL_DE_USUARIO.md).

## Resumen

| Pieza | Dónde escucha | Quién entra |
| --- | --- | --- |
| Frontend (Vite, HTTPS) | `https://172.16.16.154:5173` (todas las interfaces) | Equipos de la red de la clínica |
| Backend (Django + daphne, HTTPS) | `https://localhost:8001` (solo `127.0.0.1`) | Solo Vite, en el mismo servidor |
| Base de datos | SQL Server local, puerto 1433, base `heroesdelcorazon` | Solo el backend |

Los navegadores solo hablan con el puerto 5173. Vite sirve la app y reenvía al backend `/api`, `/ws` (WebSocket de tiempo real), `/django-admin` y `/static`. Así el backend nunca queda expuesto a la red y todo viaja cifrado.

```mermaid
flowchart LR
    PC["Equipo de la clínica<br/>(navegador con ca.crt)"] -- "HTTPS :5173" --> V["Vite<br/>certs/servidor.crt"]
    V -- "HTTPS :8001<br/>verifica con ca.crt<br/>X-Forwarded-For = IP real" --> D["daphne + Django<br/>solo 127.0.0.1"]
    D -- "ODBC :1433" --> S[("SQL Server<br/>heroesdelcorazon")]
```

Dirección para los usuarios: **https://172.16.16.154:5173/admin/login**. La app vive bajo `/admin/`; la raíz `/` responde "Acceso no autorizado." a propósito.

## Arrancar y detener

Desde la raíz del proyecto, en dos terminales:

```powershell
.\heroes.ps1 back     # backend HTTPS con daphne (https://localhost:8001)
.\heroes.ps1 front    # compila y sirve el frontend de producción (https://172.16.16.154:5173)
```

`front` compila (`npm run build`) y sirve el build con `vite preview`: unos 100 KB comprimidos al abrir la app, frente a ~10 MB del modo desarrollo (ver `reportes_pruebas_QA/REPORTE_LATENCIA_INTRANET.txt`). `.\heroes.ps1 front-dev` arranca el modo desarrollo, solo para programar.

Ctrl+C detiene cada uno. **Ninguno recarga solo**: después de cambiar código Python o `backend/.env`, reinicia `back`; después de cambiar código del frontend, reinicia `front` para recompilar.

Si un puerto quedó ocupado por un proceso anterior (Vite tiene `strictPort` y falla en lugar de saltar al 5174):

```powershell
Get-NetTCPConnection -LocalPort 5173,8001 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

Comprobación rápida:

```powershell
curl.exe --ssl-no-revoke --cacert certs\ca.crt https://localhost:8001/healthz            # {"status": "ok"}
curl.exe --ssl-no-revoke --cacert certs\ca.crt https://172.16.16.154:5173/admin/login -I  # 200
```

## Certificados

Todo está en `certs/`. Los `.crt` y `.key` están ignorados por git (`certs/.gitignore`).

| Archivo | Para qué | ¿Sale del servidor? |
| --- | --- | --- |
| `ca.crt` | CA "Heroes del Corazon - CA Intranet" (vence en 2036). Se instala en cada equipo. | Sí, a todos los equipos |
| `ca.key` | Llave privada de la CA | **Nunca**: con ella se pueden falsificar certificados en los que confían todos los equipos |
| `servidor.crt` / `servidor.key` | Certificado del servidor para `172.16.16.154`, `localhost` y `127.0.0.1` (vence el 2029-02-25). Lo usan Vite y daphne. | No |
| `generar_certificados.py` | Crea la CA (solo la primera vez) y el certificado del servidor | — |
| `instalar-ca.ps1` | Instala `ca.crt` en un equipo (LocalMachine si es administrador, si no CurrentUser) | Sí, junto con `ca.crt` |
| `abrir-firewall.ps1` | Abre el puerto 5173 en el firewall del servidor (requiere administrador) | No |

### Renovar el certificado o cambiar la IP del servidor

```powershell
backend\venv\Scripts\python.exe certs\generar_certificados.py 172.16.16.154
```

Pon la IP nueva si cambió (se pueden pasar varias IP o nombres). La CA existente se reutiliza, así que **los equipos no tienen que reinstalar nada**. Después:

1. Si cambió la IP, actualiza `backend/.env`: `DJANGO_ALLOWED_HOSTS`, `FRONTEND_BASE_URL`, `CORS_ALLOWED_ORIGINS` y `CSRF_TRUSTED_ORIGINS`.
2. Reinicia `back` y `front`.

### Instalar la CA en los equipos

- Equipo por equipo: copiar `ca.crt` e `instalar-ca.ps1` a una carpeta y ejecutar `powershell -ExecutionPolicy Bypass -File .\instalar-ca.ps1`. Sin administrador queda solo para ese usuario de Windows.
- Con dominio (Active Directory): el administrador puede distribuir `ca.crt` a todos los equipos por GPO, en *Directivas de clave pública → Entidades de certificación raíz de confianza*.

### Firewall

Solo hay que abrir el **5173** (redes Privada y Dominio). Un usuario sin administrador no puede hacerlo:

```powershell
powershell -ExecutionPolicy Bypass -File certs\abrir-firewall.ps1   # PowerShell como administrador
```

El 8001 no se abre: el backend solo escucha en `127.0.0.1`.

## Configuración relevante

`backend/.env` (no se versiona):

| Variable | Valor en la intranet | Por qué |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` | Corre con `DEBUG=True` (ver Limitaciones) |
| `DJANGO_ALLOWED_HOSTS` | `172.16.16.154,localhost,127.0.0.1,…` | Vite reenvía la cabecera `Host` del navegador |
| `FRONTEND_BASE_URL`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | `https://172.16.16.154:5173` (+ `https://localhost:5173`) | Origen exacto del navegador; también valida el WebSocket |
| `AUTH_COOKIE_SECURE` | `True` | Las cookies de sesión solo viajan por HTTPS |
| `SQLSERVER_*` | Base local, ODBC Driver 18 | |

`frontend/.env`: `VITE_API_URL=https://localhost:8001`. Solo lo usa el proxy de Vite; el navegador siempre llama al mismo origen (`/api`, `/ws`).

### IP real de cada equipo

Vite **reemplaza** `X-Forwarded-For` con la IP del equipo que hace la petición (no la añade a la que mande el navegador, para que nadie pueda falsearla). El backend la usa en la auditoría, en los límites de peticiones y en el bloqueo por intentos fallidos de axes (`AXES_IPWARE_META_PRECEDENCE_ORDER` en `config/settings/dev.py`). Es seguro confiar en esa cabecera solo porque el backend no es accesible desde la red.

### Política de contraseñas

`AUTH_PASSWORD_VALIDATORS` (en `config/settings/base.py`) exige mínimo 8 caracteres, rechaza contraseñas comunes y solo numéricas. Se quitó `UserAttributeSimilarityValidator` porque impedía asignar desde "Administrar usuarios" claves parecidas al nombre. La regla "la nueva contraseña no puede ser la contraseña inicial ni la actual" es independiente y sigue en `users/serializers.py`.

## Operación

| Tarea | Cómo |
| --- | --- |
| Desbloquear un usuario bloqueado por intentos fallidos | `backend\venv\Scripts\python.exe backend\manage.py axes_reset_username <documento>` |
| Aplicar migraciones tras actualizar el código | `cd backend; .\venv\Scripts\python.exe manage.py migrate` |
| Ver auditoría | `https://172.16.16.154:5173/django-admin/` con cuenta de superusuario |
| Crear superusuario del panel | `cd backend; .\venv\Scripts\python.exe manage.py createsuperuser` |
| Arranque automático al encender el equipo (una vez, PowerShell como administrador) | `.\heroes.ps1 autoarranque` (logs en `logs\`; quitar con `quitar-autoarranque`) |
| Pasar la app a otra IP privada | `.\heroes.ps1 cambiar-ip <IP>`: actualiza `FRONTEND_BASE_URL`, `CORS_ALLOWED_ORIGINS` y `CSRF_TRUSTED_ORIGINS` en `backend\.env` y regenera el certificado con esa IP (la CA se conserva). Luego reiniciar `back` y `front` |

### Material de apoyo (videos y presentaciones)

Al programar una evaluación individual el jefe puede adjuntar videos y presentaciones (hasta 10 archivos de `MATERIAL_MAX_MB`, 500 MB por defecto). El servidor mide y convierte cada archivo al subirlo (`common/media_convert.py`):

- **Videos:** MP4, M4V, WebM, MOV, AVI, WMV, MKV, FLV, 3GP, MPEG, TS/MTS, VOB, OGV y otros que lea ffmpeg. Si ya es MP4/WebM con H.264/VP8/VP9/AV1 se guarda tal cual; si no (incluido el HEVC de los iPhone) se convierte a MP4 H.264 + AAC. La duración la mide ffprobe.
- **Presentaciones:** PDF, PPT, PPTX, PPTM, PPS, PPSX, POT, POTX, ODP y KEY, convertidas a PDF con LibreOffice. Las páginas las cuenta pypdf.

El archivo original se guarda siempre en su formato (`.pptx`, `.odp`, `.avi`…); la vista para el navegador (PDF de las diapositivas o MP4) va aparte en el campo `preview`. Los jefes descargan el original en `/api/v1/questions/materials/<id>/original/`.

**Fuentes de las presentaciones.** Si falta la fuente del diseño, LibreOffice usa otra más ancha y los textos se montan. Por eso, antes de generar la vista se instalan las fuentes que la presentación trae incrustadas (EOT de PowerPoint sin comprimir, TTF/OTF de Impress) para la cuenta de Windows que corre el backend, sin administrador: solo TrueType/OpenType con estructura válida, máximo 30 por archivo y 20 MB cada una, en `%LOCALAPPDATA%\Microsoft\Windows\Fonts\HdC-*`. Si una presentación no trae sus fuentes incrustadas (en PowerPoint: Archivo → Opciones → Guardar → "Incrustar fuentes en el archivo"), instalar esa fuente en el servidor. Tras instalar fuentes o actualizar LibreOffice, regenerar las vistas ya subidas: `.\venv\Scripts\python.exe manage.py regenerate_material_previews`.

Programas: ffmpeg (`winget install Gyan.FFmpeg`) y LibreOffice (`winget install TheDocumentFoundation.LibreOffice`, como administrador). Sus rutas van en `FFMPEG_BIN`, `FFPROBE_BIN` y `SOFFICE_BIN` de `backend\.env`: la cuenta SYSTEM del arranque automático no ve el PATH del usuario. Sin ffmpeg solo se aceptan MP4/WebM; sin LibreOffice, solo PDF.

Los archivos se guardan en `backend\media\materials\` (`MEDIA_ROOT`), que **no** tiene URL pública: solo se descargan por la API con sesión y si la evaluación le corresponde al usuario. El colaborador debe ver cada video completo (no se puede adelantar ni acelerar) y recorrer todas las páginas del PDF; el backend rechaza las respuestas mientras quede material sin terminar, y rechaza un "terminé" que llegue antes del 90 % de la duración del video o de 2 s por página. Incluir `backend\media\` en las copias de seguridad junto con la base.

## Limitaciones conocidas

- **No es un despliegue formal.** El frontend ya se sirve compilado (`vite preview`), pero el backend corre con `DEBUG=True` y `vite preview` no aplica las cabeceras de seguridad de nginx. La barra de depuración de Django está apagada salvo con `DJANGO_DEBUG_TOOLBAR=True`. Para producción, usar `config.settings.prod`, `npm run build` y un servidor web (ver `frontend/nginx/` y `docker-compose.prod.yml`).
- **Arranque automático opcional.** Sin `.\heroes.ps1 autoarranque`, si el servidor se reinicia hay que volver a lanzar `back` y `front`.
- **Pruebas del backend.** El usuario `heroes_user` de SQL Server no tiene permiso `CREATE DATABASE`, así que `manage.py test` no puede crear la base de pruebas en este servidor. Las pruebas corren en CI (GitHub Actions) o con un usuario con ese permiso.
- **Correo.** `EMAIL_HOST=mailpit` apunta a un servicio de Docker que aquí no corre; los correos fallan. La app no depende de ellos (el restablecimiento de contraseñas lo hace el superadministrador).
- **Tiempo real.** Sin Redis, Channels usa memoria del proceso: funciona con un único proceso de daphne, que es el caso aquí. Los navegadores agrupan los eventos del mismo tipo y los aplican tras una espera aleatoria de 1,5 a 4 s, y se reconectan con retroceso aleatorio, para que cientos de equipos no pidan datos ni se reconecten en el mismo instante.
