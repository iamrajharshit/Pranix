# Gemma on your PC for the live site (D89, D90)

> **Simpler option (D91):** you don't need your PC at all if Gemma comes from OpenRouter's free tier: set `PRANIX_GEMMA_SOURCE=openrouter` and `OPENROUTER_API_KEY` (see `deploy/render/README.md` step 5). Use this page when you want Gemma on your own machine: it also serves VEDA chat and background re-wording, which OpenRouter never does. Set `PRANIX_GEMMA_SOURCE=local` for it.

While Pranix runs on Render (no room for a model there), your PC serves Gemma 4 E2B as the last AI before library text. Render reaches it over HTTPS through Tailscale Funnel; a random key keeps everyone else out.

```
Render (Pranix) --HTTPS + key--> https://<pc>.<tailnet>.ts.net --Funnel--> 127.0.0.1:8080 llama-server (Gemma E2B)
```

- Only de-identified prompts reach your PC: no name, date, time, place or coordinates (rule 3).
- `llama-server` listens on `127.0.0.1` only, so nothing on your network can reach it directly. Every request without the key gets `401`.
- When the PC is off or asleep, Pranix skips Gemma and shows library text. Nothing breaks.
- Your development setup (Ollama on `localhost:11434`) is separate and stays as it is.

## 1. Get llama.cpp for Windows
From https://github.com/ggml-org/llama.cpp/releases, download the newest:
- `llama-<version>-bin-win-vulkan-x64.zip` if your PC has a graphics card (faster), or
- `llama-<version>-bin-win-cpu-x64.zip` for any PC.

Unzip to a folder such as `D:\llama`. It holds `llama-server.exe`.

## 2. Install Tailscale and enable Funnel (one time)
1. Install from https://tailscale.com/download and sign in. The free Personal plan needs no card.
2. In PowerShell run `tailscale funnel 8080` once. The first time, it prints a link to turn on HTTPS and Funnel for your tailnet; open it and approve. Then press Ctrl+C.

## 3. Start Gemma
Save `start-gemma.ps1` from this folder (for example in `D:\llama`) and run, in PowerShell 7:
```powershell
cd D:\llama
pwsh -ExecutionPolicy Bypass -File .\start-gemma.ps1 -LlamaServer "D:\llama\llama-server.exe" -Funnel
```
The first run:
- makes the API key, stores it in `%USERPROFILE%\.pranix\gemma-api-key.txt` (only you can read it) and puts it on your clipboard. It's never shown on screen;
- prints your public address, for example `https://my-pc.tail1234.ts.net`;
- downloads the model (a few GB) and starts it. Leave the window open.

## 4. Tell Render
Render → your service → **Environment**:

| Setting | Value |
|---|---|
| `PRANIX_GEMMA_SOURCE` | `local` |
| `PRANIX_LOCAL_LLM_URL` | `https://<your address>/v1` |
| `PRANIX_LOCAL_LLM_API_KEY` | Paste from the clipboard (step 3) |

Save; the service restarts. If the clipboard has changed since, copy the key again with `Get-Content "$HOME\.pranix\gemma-api-key.txt" | Set-Clipboard`.

## 5. Check
From your PC, in PowerShell 7:
```powershell
$k = Get-Content "$HOME\.pranix\gemma-api-key.txt"
Invoke-RestMethod "https://<your address>/v1/models" -Headers @{ Authorization = "Bearer $k" }   # lists the model
Invoke-WebRequest "https://<your address>/v1/models" -SkipHttpErrorCheck | Select-Object StatusCode  # 401: no key, refused
```

## Day to day
- **Start:** run step 3's command (without `-Funnel` after the first time; Funnel stays on).
- **Stop:** Ctrl+C. Pranix carries on with library text.
- **Away for days:** `tailscale funnel --bg 8080 off`, so Render's requests are refused at once instead of waiting.
- **New key** (if it ever leaks): run with `-NewKey`, then paste the new one into Render.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `llama-server not found` | Pass the full path with `-LlamaServer` |
| `tailscale funnel failed` | Run `tailscale funnel 8080` by hand; it says what to enable |
| `/v1/models` gives 401 with the key | Render or your test has a different key; copy it again from the key file |
| Model download is slow or stops | Run the command again; it resumes into the cache |
| Cards still show library text | Gemma is only asked after Gemini and Groq hit their limits; that's expected most of the time |
