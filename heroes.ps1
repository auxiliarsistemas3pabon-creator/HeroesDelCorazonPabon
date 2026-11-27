# =============================================================================
# Atajo de Docker para PowerShell: corre en la misma terminal de VS Code, sin abrir otra ventana.
# Se usa desde la raíz del proyecto:   .\heroes.ps1 <comando>
#
# Sustituye a:   cd backend
#                docker compose exec backend python manage.py shell
# (desde la raíz, el comando a mano falla con "no configuration file provided" porque el
#  docker-compose.yml está dentro de backend; el script entra a esa carpeta solo.)
#
# Los contenedores deben estar encendidos:  .\heroes.ps1 up   (con ps se ve si backend está "Up")
#
#   shell                    shell de Django                 (docker compose exec backend python manage.py shell)
#   bash                     terminal dentro del contenedor, en /app (salir: exit)
#   dbshell                  consola del motor configurado
#   migrate                  aplica las migraciones pendientes
#   makemigrations <app>     crea migraciones                (ej: makemigrations questions)
#   test [app]               corre los tests                 (ej: test questions; sin app: questions y users)
#   manage <comando>         cualquier comando de manage.py  (ej: manage showmigrations)
#   logs                     sigue el log de la API (Ctrl+C para salir, no apaga nada)
#   help                     lista todos los comandos
#
# shell, bash y dbshell son interactivos: se quedan abiertos hasta que escribas exit.
# Si PowerShell bloquea el script: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
# =============================================================================

# Sin bloque param(): PowerShell tomaría "-c" como abreviatura de un parámetro propio del script
# y no se lo pasaría a Django (ej: manage shell -c "..."). Con $args todo llega tal cual.
$Command = if ($args.Count -gt 0) { [string]$args[0] } else { 'help' }
$Rest = if ($args.Count -gt 1) { [string[]]$args[1..($args.Count - 1)] } else { @() }

$ErrorActionPreference = 'Stop'
$Service = 'backend'
$ApiDir = Join-Path $PSScriptRoot 'backend'

# docker compose se ejecuta dentro de backend: ahí están el docker-compose.yml y su .env.
function Compose {
    Push-Location $ApiDir
    try { & docker compose @args } finally { Pop-Location }
}
function Run { Compose exec $Service @args }
function Manage { Run python manage.py @args }

function Show-Help {
    @'
Uso: .\heroes.ps1 <comando> [argumentos]

Contenedores
  up              levanta API, PostgreSQL y correo en segundo plano
  build           levanta reconstruyendo la imagen (después de cambiar requirements)
  down            apaga todo (los datos de la base se conservan)
  restart         reinicia la API
  ps              estado de los contenedores
  logs            sigue el log de la API (Ctrl+C para salir)

Django
  shell           shell de Django (python manage.py shell)
  bash            terminal dentro del contenedor de la API
  dbshell         consola de la base configurada
  migrate         aplica las migraciones pendientes
  makemigrations  crea migraciones   (ej: .\heroes.ps1 makemigrations questions)
  superuser       crea un superusuario
  test            corre los tests    (ej: .\heroes.ps1 test questions users)
  lint            ruff check
  check           python manage.py check
  manage ...      cualquier comando de manage.py (ej: .\heroes.ps1 manage showmigrations)

Intranet (sin Docker, venv local + SQL Server)
  back            backend en HTTPS con daphne: https://localhost:8001 (solo este equipo)
  front           compila y sirve el frontend de producción en HTTPS: https://<IP-del-servidor>:5173
  front-dev       frontend en modo desarrollo (recarga en caliente; mucho más lento en la red)

Arranque automático (intranet)
  servicio        mantiene back y front encendidos: si uno se cae lo vuelve a levantar (logs en logs\)
  autoarranque    registra "servicio" en el Programador de tareas al iniciar Windows y lo arranca ya
                  (abrir PowerShell como administrador una sola vez)
  quitar-autoarranque  elimina esa tarea
  cambiar-ip <IP>      pasa la app a otra IP privada: actualiza backend\.env y el certificado HTTPS
                       (ej: .\heroes.ps1 cambiar-ip 192.168.1.20; luego reiniciar back y front)
'@
}

switch ($Command) {
    'up'               { Compose up -d @Rest }
    'build'            { Compose up -d --build @Rest }
    'down'             { Compose down @Rest }
    'restart'          { Compose restart $Service }
    'ps'               { Compose ps }
    'logs'             { Compose logs -f --tail=100 $Service }
    'shell'            { Manage shell @Rest }
    { $_ -in 'bash', 'sh' } { Run bash }
    'dbshell'          { Manage dbshell }
    'migrate'          { Manage migrate @Rest }
    'makemigrations'   { Manage makemigrations @Rest }
    'superuser'        { Manage createsuperuser }
    'test'             { if ($Rest.Count -eq 0) { $Rest = @('questions', 'users') }; Manage test @Rest }
    'lint'             { Run ruff check . @Rest }
    'check'            { Manage check }
    'manage'           { Manage @Rest }
    'back'             {
        # daphne con TLS usando el certificado de certs/ (certs\generar_certificados.py).
        # Escucha solo en 127.0.0.1: la red entra por Vite (:5173), que reenvía /api, /ws y /django-admin.
        # Barras "/" en las rutas: en el endpoint de Twisted ":" y "\" son caracteres especiales.
        $certs = (Join-Path $PSScriptRoot 'certs') -replace '\\', '/' -replace ':', '\:'
        Push-Location $ApiDir
        try {
            # backlog=1024: con la cola por defecto (50) daphne rechaza conexiones (ECONNREFUSED) cuando muchas
            # personas abren la app a la vez y el proxy abre decenas de conexiones en el mismo instante.
            & .\venv\Scripts\python.exe -m daphne `
                -e "ssl:8001:interface=127.0.0.1:backlog=1024:privateKey=$certs/servidor.key:certKey=$certs/servidor.crt" `
                config.asgi:application
        } finally { Pop-Location }
    }
    # Intranet: build de producción (JS compilado y comprimido) servido por vite preview con el mismo HTTPS y proxy.
    # Después de cambiar código del frontend hay que volver a ejecutar "front" para recompilar.
    'front'            { Push-Location (Join-Path $PSScriptRoot 'frontend'); try { npm run build; if ($LASTEXITCODE -eq 0) { npm run preview } } finally { Pop-Location } }
    'front-dev'        { Push-Location (Join-Path $PSScriptRoot 'frontend'); try { npm run dev } finally { Pop-Location } }
    # Supervisor: revisa cada 15 s y relanza back o front si su proceso terminó (caída, error, reinicio).
    'servicio'         {
        $logs = Join-Path $PSScriptRoot 'logs'
        New-Item -ItemType Directory -Force $logs | Out-Null
        $procs = @{}
        while ($true) {
            foreach ($name in 'back', 'front') {
                $p = $procs[$name]
                if (-not $p -or $p.HasExited) {
                    Add-Content (Join-Path $logs 'servicio.log') "$(Get-Date -Format s) iniciando $name"
                    $procs[$name] = Start-Process powershell.exe -PassThru -WindowStyle Hidden `
                        -WorkingDirectory $PSScriptRoot `
                        -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", $name `
                        -RedirectStandardOutput (Join-Path $logs "$name.log") `
                        -RedirectStandardError (Join-Path $logs "$name.err.log")
                }
            }
            Start-Sleep -Seconds 15
        }
    }
    # Tarea de Windows: corre "servicio" como SYSTEM al encender el equipo, aunque nadie inicie sesión.
    'autoarranque'     {
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $PSScriptRoot `
            -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" servicio"
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName 'HeroesDelCorazon' -Force -Action $action -Settings $settings `
            -Trigger (New-ScheduledTaskTrigger -AtStartup) `
            -Principal (New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest) | Out-Null
        Start-ScheduledTask -TaskName 'HeroesDelCorazon'
        'Tarea HeroesDelCorazon registrada e iniciada. Logs en logs\'
    }
    'quitar-autoarranque' { Unregister-ScheduledTask -TaskName 'HeroesDelCorazon' -Confirm:$false }
    # Mudar la app a la IP privada de la clínica: orígenes permitidos (CORS/CSRF/enlaces) y certificado con esa IP.
    # La CA se conserva, así que los equipos que ya la instalaron (certs\instalar-ca.ps1) siguen confiando.
    'cambiar-ip'       {
        $ip = if ($Rest.Count -gt 0) { $Rest[0] } else { '' }
        $parsed = $null
        if (-not [System.Net.IPAddress]::TryParse($ip, [ref]$parsed) -or $parsed.AddressFamily -ne 'InterNetwork') {
            Write-Error 'Indica una IPv4, ej: .\heroes.ps1 cambiar-ip 192.168.1.20'
            exit 1
        }
        $envFile = Join-Path $ApiDir '.env'
        $origins = "https://${ip}:5173,https://localhost:5173,https://127.0.0.1:5173"
        $values = @{ FRONTEND_BASE_URL = "https://${ip}:5173"; CORS_ALLOWED_ORIGINS = $origins; CSRF_TRUSTED_ORIGINS = $origins }
        $lines = [System.Collections.Generic.List[string]]([IO.File]::ReadAllLines($envFile))
        foreach ($key in $values.Keys) {
            $index = $lines.FindIndex({ param($line) $line -match "^$key=" })
            if ($index -ge 0) { $lines[$index] = "$key=$($values[$key])" } else { $lines.Add("$key=$($values[$key])") }
        }
        [IO.File]::WriteAllLines($envFile, $lines, (New-Object Text.UTF8Encoding $false))
        & (Join-Path $ApiDir 'venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'certs\generar_certificados.py') $ip
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        "Listo: la app queda en https://${ip}:5173/admin/login"
        'Reinicia back y front (o el equipo, si usas autoarranque). Si el firewall es nuevo: certs\abrir-firewall.ps1'
    }
    { $_ -in 'help', '-h', '--help' } { Show-Help }
    default {
        Write-Error "Comando desconocido: $Command"
        Show-Help
        exit 1
    }
}
