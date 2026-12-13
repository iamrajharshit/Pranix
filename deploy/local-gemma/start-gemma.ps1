# SPDX-License-Identifier: AGPL-3.0-only
# Run Gemma 4 E2B on your own PC as Pranix's last AI before library text, for the Render server (D89, D90).
#
# What it does:
#   1. Makes a random API key once (kept in a file only you can read), and copies it to the clipboard
#      so you can paste it into Render as PRANIX_LOCAL_LLM_API_KEY. It is never printed.
#   2. Optionally publishes port 8080 on your Tailscale Funnel address (https://<pc>.<tailnet>.ts.net).
#   3. Starts llama.cpp's llama-server with Gemma, listening on 127.0.0.1 only, refusing any request
#      without the key. Same model and flags as the Oracle server (deploy/oracle/compose.yaml).
#
# Run (PowerShell 7):
#   pwsh -ExecutionPolicy Bypass -File .\start-gemma.ps1 -LlamaServer "D:\llama\llama-server.exe" -Funnel
# Stop: Ctrl+C. Pranix keeps working while it's off: cards fall back to library text.
# README: deploy/local-gemma/README.md

param(
    [string]$LlamaServer = "llama-server",          # name on PATH, or the full path to llama-server.exe
    [string]$Model = "ggml-org/gemma-4-E2B-it-GGUF:Q4_K_M",   # D90: E2B only
    [int]$Port = 8080,
    [string]$KeyFile = (Join-Path $HOME ".pranix\gemma-api-key.txt"),
    [switch]$Funnel,                                 # also publish the port with Tailscale Funnel
    [switch]$NewKey                                  # make a fresh key (then update it in Render too)
)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false

function Say([string]$text) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $text) }

if (-not (Get-Command $LlamaServer -ErrorAction SilentlyContinue)) {
    throw "llama-server not found ('$LlamaServer'). Download llama.cpp for Windows (README step 1) and pass -LlamaServer <path>."
}

# ---------- the key: made once, readable only by you, never printed ----------
if ($NewKey -or -not (Test-Path $KeyFile)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $KeyFile) | Out-Null
    $bytes = [byte[]]::new(32)
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    $key = -join ($bytes | ForEach-Object { $_.ToString("x2") })
    Set-Content -Path $KeyFile -Value $key -NoNewline -Encoding ascii
    if ($IsWindows) {
        # Remove inherited access; leave only the current user
        & icacls $KeyFile /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
    } else {
        chmod 600 $KeyFile
    }
    Say "Made a new API key in $KeyFile"
    try {
        $key | Set-Clipboard
        Say "The key is on your clipboard: paste it into Render as PRANIX_LOCAL_LLM_API_KEY (README step 4)."
    } catch {
        Say "Copy the key from $KeyFile into Render as PRANIX_LOCAL_LLM_API_KEY (README step 4)."
    }
    Remove-Variable key
} else {
    Say "Using the existing key in $KeyFile (run with -NewKey to replace it)."
}

# ---------- public HTTPS address through Tailscale Funnel ----------
if ($Funnel) {
    if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) {
        throw "tailscale not found. Install Tailscale and sign in first (README step 2)."
    }
    & tailscale funnel --bg $Port 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "tailscale funnel failed. Run 'tailscale funnel $Port' once by hand; it explains what to enable." }
    $dns = ((& tailscale status --json) | ConvertFrom-Json).Self.DNSName.TrimEnd(".")
    Say "Funnel is on: https://$dns  ->  127.0.0.1:$Port"
    Say "In Render set PRANIX_LOCAL_LLM_URL = https://$dns/v1"
}

# ---------- the model server ----------
Say "Starting Gemma ($Model) on 127.0.0.1:$Port. The first start downloads the model (a few GB)."
& $LlamaServer -hf $Model --host 127.0.0.1 --port $Port --ctx-size 4096 --parallel 1 --jinja --api-key-file $KeyFile
