# =============================================================================
# Abre el puerto HTTPS 5173 en el firewall del SERVIDOR (172.16.16.154).
# Requiere administrador: clic derecho en PowerShell -> "Ejecutar como administrador".
#   powershell -ExecutionPolicy Bypass -File .\abrir-firewall.ps1
# Solo se ejecuta una vez. El backend (8001) NO se abre: solo escucha en 127.0.0.1.
# =============================================================================
$ErrorActionPreference = 'Stop'
$name = 'Heroes del Corazon HTTPS 5173'

if (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue) {
    Write-Host "La regla '$name' ya existe." -ForegroundColor Yellow
} else {
    # Solo redes Privadas/Dominio (la red de la clínica está como Privada), nunca Públicas.
    New-NetFirewallRule -DisplayName $name -Direction Inbound -Protocol TCP -LocalPort 5173 `
        -Action Allow -Profile Domain, Private | Out-Null
    Write-Host "Regla '$name' creada." -ForegroundColor Green
}
