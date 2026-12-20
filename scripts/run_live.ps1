param([int]$Port = 8765)
$ErrorActionPreference = 'Stop'
# Starts the local server (app/server.py). The encrypted key lives in private\, run data in var\live\.
$root = Split-Path -Parent $PSScriptRoot
$keyFile = Join-Path $root 'private\gateway-key.xml'
if (-not $env:OPENAI_API_KEY -and (Test-Path -LiteralPath $keyFile)) {
    try {
        $demoCredential = Import-Clixml -LiteralPath $keyFile
        $env:OPENAI_API_KEY = $demoCredential.GetNetworkCredential().Password
    } catch {
        Write-Host 'Could not reuse the saved key (saved by another Windows account or machine).'
    }
}
if (-not $env:OPENAI_API_KEY) {
    # Ask once, hidden, and save it encrypted for this Windows account on this machine only.
    $secret = Read-Host 'Gateway API key (hidden)' -AsSecureString
    $credential = [System.Management.Automation.PSCredential]::new('gateway', $secret)
    $env:OPENAI_API_KEY = $credential.GetNetworkCredential().Password
    if ($env:OPENAI_API_KEY) {
        New-Item -ItemType Directory -Force -Path (Split-Path $keyFile) | Out-Null
        $credential | Export-Clixml -LiteralPath $keyFile
        Write-Host "Saved the key, encrypted, to $keyFile"
    }
}
python (Join-Path $root 'app\server.py') --port $Port
exit $LASTEXITCODE
