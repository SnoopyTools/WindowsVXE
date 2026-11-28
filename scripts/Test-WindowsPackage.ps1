param([Parameter(Mandatory=$true)][string]$Executable,[Parameter(Mandatory=$true)][string]$Report)
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath $Executable).Path
$reportPath = [IO.Path]::GetFullPath($Report)
Remove-Item -LiteralPath $reportPath -ErrorAction SilentlyContinue
$p = Start-Process -FilePath $exe -ArgumentList @('--self-test', ('"' + $reportPath + '"')) -PassThru
if (!$p.WaitForExit(90000)) { $p.Kill(); throw 'Packaged GUI self-test timed out' }
if ($p.ExitCode -ne 0 -or !(Test-Path -LiteralPath $reportPath)) { throw "Packaged GUI self-test failed: $($p.ExitCode)" }
$result = Get-Content -Raw -LiteralPath $reportPath | ConvertFrom-Json
if ($result.ok -ne $true -or $result.frozen -ne $true -or $result.resources -lt 8) { throw 'Frozen runtime/resource verification failed' }
Get-Content -LiteralPath $reportPath
