# Installs mide for this user only. Nothing here needs an administrator.
$ErrorActionPreference = "Stop"
if (-not $env:MIDE_SITE) { throw "Copy the whole line from the mide website, including MIDE_SITE" }
$wheel = "$env:MIDE_SITE/mide-@VERSION@-py3-none-any.whl"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "`nGetting uv, the installer mide uses"
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

Write-Host "`nInstalling mide. It can take a few minutes the first time."
# llama.cpp makes GGUF models small and fast. It is ready-made for most computers. Where it isn't, mide works without it.
$common = "tool", "install", "--force", "--refresh-package", "mide", "--reinstall-package", "mide", "--python", "3.12"
uv @common --torch-backend auto --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --no-build-package llama-cpp-python "mide[model,gguf] @ $wheel"
if ($LASTEXITCODE -ne 0) { uv @common --torch-backend auto "mide[model] @ $wheel" }
if ($LASTEXITCODE -ne 0) {
  Write-Host "`nThe full install didn't work here, so trying the small one. It checks models but can't run them."
  uv @common "mide @ $wheel"
  if ($LASTEXITCODE -ne 0) { throw "mide could not be installed" }
}
uv tool update-shell | Out-Null

Write-Host "`nDone. From now on, type  mide  in a new PowerShell window. Starting it now."
if (-not $env:MIDE_NO_START) { & (Join-Path (uv tool dir --bin) "mide.exe") }
