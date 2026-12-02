# Phase 1 temperature-0 reruns on direct Groq (one account): closed-book, then vector-2000, 50 per type on dev.
# On a Groq 429 it sleeps the "try again in" time (2-30 min) and reruns, resuming from the disk cache.
# Any other error is printed and the script stops. Ends on ALL DONE or Ctrl+C.
# Usage (own window): powershell -ExecutionPolicy Bypass -File "D:\DS_ML projects\Redstring\scripts\run_phase1_t0.ps1"
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'load_env.ps1')
Set-Location $root
$log = Join-Path $root '.redstring\phase1_t0_runs.log'
$out = Join-Path $root '.redstring\phase1_t0_last_try_$PID.txt'  # per process: two windows never share it
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONPATH = Join-Path $root 'src'  # imports this checkout's redstring even without the editable install

# Same interpreter as the earlier runs (Python 3.13 via the py launcher), not whatever 'python' is first on PATH.
$py = (& py -3.13 -c "import sys; print(sys.executable)").Trim()
& $py -c "import redstring" 2>$null
if ($LASTEXITCODE -ne 0) { throw "redstring does not import with $py" }
Write-Host "Python: $py"
$k = $env:GROQ_API_KEY
Write-Host "GROQ_API_KEY from .env: ...$($k.Substring($k.Length - 4))"

function Write-Log($text) { Add-Content -Path $log -Value $text -Encoding utf8; Write-Host $text }

function Get-WaitSeconds($text) {
    $m = [regex]::Match($text, 'try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?')
    $s = 0
    if ($m.Success) { $s = 3600 * [int]('0' + $m.Groups[1].Value) + 60 * [int]('0' + $m.Groups[2].Value) + [double]('0' + $m.Groups[3].Value) }
    [int][Math]::Min(1800, [Math]::Max(120, [Math]::Ceiling($s)))
}

function Invoke-Mode($mode) {
    for ($try = 1; ; $try++) {
        Write-Log "== $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')) try ${try}: --modes $mode"
        # cmd /c: native stderr lands in the file as plain text, not PowerShell error records
        cmd /c "`"$py`" -m redstring.evaluate --provider groq --per-type 50 --modes $mode > `"$out`" 2>&1"
        $code = $LASTEXITCODE
        $text = Get-Content $out -Raw -Encoding utf8
        if ($null -eq $text) { $text = '' }
        Add-Content -Path $log -Value $text.TrimEnd() -Encoding utf8
        ($text -split "`n" | Where-Object { $_ -match 'closed_book: |vector: ' } | Select-Object -Last 1) | Write-Host
        if ($code -eq 0) { return }
        if ($text -notmatch 'Error code: 429') {
            Write-Host $text
            throw "Stopped: $mode exited $code without a Groq 429. Full output in $log"
        }
        $wait = Get-WaitSeconds $text
        Write-Log "   429 rate limit; sleeping $wait s"
        Start-Sleep -Seconds $wait
    }
}

Invoke-Mode 'closed_book'
Invoke-Mode 'vector'
Write-Log "== ALL DONE $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))"
