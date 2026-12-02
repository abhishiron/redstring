# Phase 1 temperature-0 reruns on direct Groq (one account): closed-book, then vector-2000, 50 per type on dev.
# On Groq's daily limit the evaluator exits non-zero; this waits 30 min and reruns, resuming from the disk cache.
# Usage (own window, from the repo root): powershell -ExecutionPolicy Bypass -File scripts\run_phase1_t0.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'load_env.ps1')
Set-Location $root
$log = Join-Path $root '.redstring\phase1_t0_runs.log'
$env:PYTHONIOENCODING = 'utf-8'

function Invoke-Mode($mode) {
    for ($try = 1; $try -le 200; $try++) {
        $stamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
        Add-Content -Path $log -Value "== $stamp try ${try}: --modes $mode" -Encoding utf8
        Write-Host "== $stamp try ${try}: $mode"
        # cmd /c: native stderr goes to the log as plain text, not PowerShell error records
        cmd /c "python -m redstring.evaluate --provider groq --per-type 50 --modes $mode >> `"$log`" 2>&1"
        if ($LASTEXITCODE -eq 0) { return }
        Write-Host "   exit $LASTEXITCODE (daily limit?), retrying in 30 min. See $log"
        Start-Sleep -Seconds 1800
    }
    throw "Gave up on $mode after 200 tries"
}

Invoke-Mode 'closed_book'
Invoke-Mode 'vector'
Add-Content -Path $log -Value "== ALL DONE $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))" -Encoding utf8
Write-Host 'ALL DONE'
