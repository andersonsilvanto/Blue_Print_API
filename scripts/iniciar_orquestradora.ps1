$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $projectRoot ".env"
$examplePath = Join-Path $projectRoot ".env.example"
$pythonPath = Join-Path $projectRoot ".venv\Scripts\python.exe"
$gatewayUrl = "http://127.0.0.1:8000"
$uiUrl = "$gatewayUrl/ui"

if (-not (Test-Path -LiteralPath $envPath)) {
    if (-not (Test-Path -LiteralPath $examplePath)) {
        throw ".env.example não foi encontrado em $projectRoot."
    }
    Copy-Item -LiteralPath $examplePath -Destination $envPath
}

$envLines = [System.Collections.Generic.List[string]]::new()
$envLines.AddRange([System.IO.File]::ReadAllLines($envPath))
$keyIndex = -1
$gatewayKey = $null
for ($index = 0; $index -lt $envLines.Count; $index++) {
    if ($envLines[$index] -match '^\s*GATEWAY_API_KEY\s*=(.*)$') {
        $keyIndex = $index
        $gatewayKey = $Matches[1].Trim().Trim('"').Trim("'")
        break
    }
}

if ([string]::IsNullOrWhiteSpace($gatewayKey) -or $gatewayKey -eq "change-me") {
    $randomBytes = New-Object byte[] 32
    $randomGenerator = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    try {
        $randomGenerator.GetBytes($randomBytes)
    }
    finally {
        $randomGenerator.Dispose()
    }
    $gatewayKey = [Convert]::ToBase64String($randomBytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")
    $keyLine = "GATEWAY_API_KEY=$gatewayKey"
    if ($keyIndex -ge 0) {
        $envLines[$keyIndex] = $keyLine
    }
    else {
        $envLines.Add($keyLine)
    }
    $utf8WithoutBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllLines($envPath, $envLines, $utf8WithoutBom)
}

$env:GATEWAY_API_KEY = $gatewayKey
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Python do ambiente virtual não encontrado: $pythonPath"
}

$listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    Start-Process `
        -FilePath $pythonPath `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
        -WorkingDirectory $projectRoot `
        -WindowStyle Hidden
}

$healthy = $false
for ($attempt = 0; $attempt -lt 45; $attempt++) {
    try {
        $response = Invoke-WebRequest `
            -Uri "$gatewayUrl/health" `
            -Headers @{ Authorization = "Bearer $gatewayKey" } `
            -TimeoutSec 2 `
            -UseBasicParsing
        if ($response.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    }
    catch {
        Start-Sleep -Seconds 1
    }
}

if (-not $healthy) {
    throw "O Gateway não respondeu HTTP 200 autenticado em $gatewayUrl/health. Verifique a instância que ocupa a porta 8000."
}

Write-Host "Gateway disponível em $gatewayUrl"
Write-Host "GATEWAY_API_KEY=$gatewayKey"
Write-Host "Abrindo $uiUrl"
Start-Process $uiUrl
