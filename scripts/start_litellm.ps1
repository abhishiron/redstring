# Start the local LiteLLM proxy for Redstring on port 4000. Usage: .\scripts\start_litellm.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$config = Join-Path $root 'litellm.config.yaml'
$envFile = Join-Path $root '.env'

if (-not (Test-Path $config)) { throw "Missing $config" }
if (-not (Test-Path $envFile)) { throw "Missing $envFile. Copy .env.example to .env and fill in the keys." }

. (Join-Path $PSScriptRoot 'load_env.ps1')  # loads .env into this process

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
# uvicorn logs INFO to stderr; under 'Stop', PS 5.1 turns that into a terminating NativeCommandError when output is redirected
$ErrorActionPreference = 'Continue'
& $litellm --config litellm.config.yaml --port 4000
