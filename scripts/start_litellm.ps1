# Start the local LiteLLM proxy for Redstring on port 4000. Usage: .\scripts\start_litellm.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$config = Join-Path $root 'litellm.config.yaml'
$envFile = Join-Path $root '.env'

if (-not (Test-Path $config)) { throw "Missing $config" }
if (-not (Test-Path $envFile)) { throw "Missing $envFile. Copy .env.example to .env and fill in the keys." }

# Load .env into this process. Variables already set in the session win.
foreach ($line in Get-Content $envFile) {
    $line = $line.Trim()
    if (-not $line -or $line.StartsWith('#') -or -not $line.Contains('=')) { continue }
    $name, $value = $line.Split('=', 2)
    $name = $name.Trim() -replace '^export\s+', ''
    $value = $value.Trim()
    if ($value.Length -ge 2 -and (($value[0] -eq '"' -and $value[-1] -eq '"') -or ($value[0] -eq "'" -and $value[-1] -eq "'"))) {
        $value = $value.Substring(1, $value.Length - 2)
    }
    if (-not [Environment]::GetEnvironmentVariable($name, 'Process')) {
        [Environment]::SetEnvironmentVariable($name, $value, 'Process')
    }
}

# Every os.environ/NAME the config references (Groq keys, master key) must be set. Names only, never values.
$required = @([regex]::Matches(((Get-Content $config) -replace '#.*$', '') -join "`n",'os\.environ/(\w+)') | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
$missing = @($required | Where-Object { -not [Environment]::GetEnvironmentVariable($_, 'Process') })
if ($missing) { throw "Not set in .env or session: $($missing -join ', ')" }

$litellm = Join-Path $root '.litellm-venv\Scripts\litellm.exe'
if (-not (Test-Path $litellm)) {
    throw "Missing $litellm. Create it yourself: py -3.13 -m venv .litellm-venv; .litellm-venv\Scripts\python -m pip install 'litellm[proxy]==1.112.0'"
}

Write-Host "Starting LiteLLM on http://localhost:4000 (keys loaded: $($required -join ', '))"
Set-Location $root
& $litellm --config litellm.config.yaml --port 4000
