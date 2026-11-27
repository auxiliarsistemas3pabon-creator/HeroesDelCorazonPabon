# =============================================================================
# Instala la CA de la intranet (ca.crt) en un equipo de la clínica.
#
#   - Como administrador: la instala para TODOS los usuarios del equipo (LocalMachine).
#   - Sin administrador:  la instala solo para el usuario actual (CurrentUser);
#                         Windows muestra un aviso de seguridad -> responder "Sí".
#
# Uso: copiar ca.crt y este script a la misma carpeta y ejecutar
#   powershell -ExecutionPolicy Bypass -File .\instalar-ca.ps1
# =============================================================================
$ErrorActionPreference = 'Stop'
$ca = Join-Path $PSScriptRoot 'ca.crt'
if (-not (Test-Path $ca)) { throw "No se encontró $ca (debe estar junto a este script)." }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).
    IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$store = if ($isAdmin) { 'Cert:\LocalMachine\Root' } else { 'Cert:\CurrentUser\Root' }

$cert = Import-Certificate -FilePath $ca -CertStoreLocation $store
Write-Host "CA instalada en $store" -ForegroundColor Green
Write-Host "  $($cert.Subject)  (huella $($cert.Thumbprint))"
if (-not $isAdmin) {
    Write-Host "Solo para el usuario $env:USERNAME. Otro usuario de este equipo debe ejecutarlo también." -ForegroundColor Yellow
}
Write-Host "Cierra y vuelve a abrir el navegador, luego entra a https://172.16.16.154:5173"
