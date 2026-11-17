# Headless Edge screenshot helper (dev tool).
# Usage: .\scripts\screenshot.ps1 -Url http://127.0.0.1:5173/ -Out docs\screenshots\x.png -Size 1440,900
param([string]$Url, [string]$Out, [string]$Size = "1440,900", [int]$WaitMs = 9000)
$edge = @("C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
          "C:\Program Files\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$prof = Join-Path $env:TEMP "ev_edge_shot"
$outFull = [IO.Path]::GetFullPath($Out)
$p = Start-Process -FilePath $edge -PassThru -WindowStyle Hidden -ArgumentList @(
  "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=$prof", "--hide-scrollbars",
  "--timeout=$WaitMs", "--window-size=$Size", "--screenshot=$outFull", $Url)
if (-not $p.WaitForExit($WaitMs + 25000)) { Stop-Process -Id $p.Id -Force }
Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" | Where-Object { $_.CommandLine -like '*ev_edge_shot*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (Test-Path $outFull) { "saved $Out ($((Get-Item $outFull).Length) bytes)" } else { "FAILED $Out" }
