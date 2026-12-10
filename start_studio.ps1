<#
.SYNOPSIS
  Start LabelTwin Studio for a demo or a recording: language models (Gemini API and/or local Ollama, both
  optional), the LabelTwin API (FastAPI, port 8765) and the Studio web app (Next.js, port 3000).

.EXAMPLE
  .\start_studio.ps1                     # development mode (hot reload)
  .\start_studio.ps1 -Prod               # production build: faster, smaller, no dev overlay - use this to record
  .\start_studio.ps1 -Prod -Theme light  # open the Studio in the light theme
  .\start_studio.ps1 -NoModel            # skip Ollama (Gemini, if its key is set, or the rules provider answer)
  .\start_studio.ps1 -NoGemini           # do not use the Gemini API even if web\.env holds a key (local / rules only);
                                         # applies to an API started now — a running API keeps its setting

.NOTES
  Synthetic demo data. Services that are already running are reused, not restarted.
  Gemini: put GEMINI_API_KEY=... in web\.env (never commit or zip that file). The API reads it, checks which Gemini
  models answer on the key in the background, and the Studio's model menu lists them with their measured speed.
  Stop everything by closing the minimised windows (or: Get-Process node, python | Stop-Process).
#>
param(
  [switch]$Prod,
  [ValidateSet("dark", "light")][string]$Theme = "dark",
  [switch]$NoBrowser,
  [switch]$NoModel,
  [switch]$NoGemini
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$web = Join-Path $root "web"
# Variables set below are for the processes started here: the console gets its own values back at the end, so a
# -NoGemini run does not switch Gemini off for later runs in the same console.
$savedEnv = @{ LABELTWIN_GEMINI = $env:LABELTWIN_GEMINI; NEXT_DIST_DIR = $env:NEXT_DIST_DIR }
function Restore-Env {
  foreach ($name in $savedEnv.Keys) {
    if ($null -eq $savedEnv[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
    else { Set-Item "Env:$name" $savedEnv[$name] }
  }
}

function Test-Port([int]$Port) {
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("127.0.0.1", $Port); $c.Close(); return $true } catch { return $false }
}
function Wait-Url([string]$Url, [int]$Seconds) {
  $deadline = (Get-Date).AddSeconds($Seconds)
  while ((Get-Date) -lt $deadline) {
    try { Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 10 | Out-Null; return $true } catch { Start-Sleep -Milliseconds 800 }
  }
  return $false
}

Write-Host "LabelTwin Studio - starting (synthetic demo data)" -ForegroundColor Cyan
try {

# 1. Local language model (optional: every language task also runs with the deterministic rules provider)
if (-not $NoModel) {
  if (Test-Port 11434) { Write-Host "  model  Ollama already running" }
  elseif (Get-Command ollama -ErrorAction SilentlyContinue) {
    Start-Process -WindowStyle Minimized ollama -ArgumentList "serve"
    Write-Host "  model  Ollama started (gemma4:12b)"
  }
  else { Write-Host "  model  Ollama not found - language tasks use the rules provider" -ForegroundColor Yellow }
}

# 2. LabelTwin API (reads and writes the demo state in .\out)
if ($NoGemini) { $env:LABELTWIN_GEMINI = "off" }   # applies to an API started now
$apiWasRunning = Test-Port 8765
if ($apiWasRunning) { Write-Host "  api    already running on :8765" }
else {
  Start-Process -WindowStyle Minimized -WorkingDirectory $root python -ArgumentList "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8765"
  if (-not (Wait-Url "http://127.0.0.1:8765/api/health" 120)) { throw "The API did not start. Try: python -m uvicorn api.main:app --port 8765" }
  Write-Host "  api    http://127.0.0.1:8765"
}
try {   # which language models the API offers (the key itself is never printed)
  $st = Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/system/state" -TimeoutSec 20
  $g = $st.gemini
  if ($g -and $g.configured) {
    if ($NoGemini) {
      Write-Host "  model  -NoGemini has no effect: the API was already running with Gemini on — close its window and start again" -ForegroundColor Yellow
    }
    Write-Host "  model  Gemini API key found — $($g.label) (cloud); usable models are checked in the background"
  }
  elseif ($g -and $g.switched_off) {
    $note = if ($apiWasRunning -and -not $NoGemini) { " — the running API was started that way; restart it to use Gemini" } else { "" }
    Write-Host "  model  Gemini switched off (LABELTWIN_GEMINI=off)$note" -ForegroundColor DarkGray
  }
  else { Write-Host "  model  no Gemini API key (optional: GEMINI_API_KEY=... in web\.env)" -ForegroundColor DarkGray }
  Write-Host "  model  default for language tasks: $($st.default_provider)"
}
catch { Write-Host "  model  could not read the model status from the API" -ForegroundColor Yellow }

# 3. Studio web app
if (Test-Port 3000) { Write-Host "  web    already running on :3000" }
else {
  if (-not (Test-Path (Join-Path $web "node_modules"))) {
    Push-Location $web; npm install; $ok = $LASTEXITCODE -eq 0; Pop-Location
    if (-not $ok) { throw "npm install failed" }
  }
  if ($Prod) {
    $env:NEXT_DIST_DIR = ".next-prod"   # keeps the production build apart from the dev server's .next
    Push-Location $web; npm run build; $ok = $LASTEXITCODE -eq 0; Pop-Location
    if (-not $ok) { throw "next build failed" }
    Start-Process -WindowStyle Minimized -WorkingDirectory $web cmd -ArgumentList "/c", "npm run start"
  }
  else {
    Start-Process -WindowStyle Minimized -WorkingDirectory $web cmd -ArgumentList "/c", "npm run dev"
  }
  if (-not (Wait-Url "http://127.0.0.1:3000/cockpit" 240)) { throw "The web app did not start on :3000" }
  Write-Host "  web    http://127.0.0.1:3000"
}

if (-not $NoBrowser) { Start-Process "http://127.0.0.1:3000/?theme=$Theme" }
Write-Host ""
Write-Host "Ready - http://127.0.0.1:3000" -ForegroundColor Green
Write-Host "Before recording: click 'Reset demo' in the top bar (fresh state, changes C1-C3 open)," -ForegroundColor Green
Write-Host "Chrome maximised on the 1920x1200 laptop at 125 % (viewport 1536x820), Windows animation effects ON." -ForegroundColor Green
}
finally { Restore-Env }
