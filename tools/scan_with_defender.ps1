# Examina uma pasta ou arquivo com o antivírus do Windows. Não apaga nem põe em quarentena: só informa.
# Antes confere se o antivírus está mesmo enxergando, com o arquivo de teste padrão dos antivírus (EICAR), que é inofensivo.
# Sai com 0 quando está limpo, 1 quando o antivírus acusou algo e 3 quando não foi possível examinar.
param([Parameter(Mandatory)][string]$Path, [switch]$NoUpdate)
$ErrorActionPreference = "Continue"
$target = (Resolve-Path -LiteralPath $Path).ProviderPath
$tool = Get-ChildItem "$env:ProgramData\Microsoft\Windows Defender\Platform\*\MpCmdRun.exe" -ErrorAction SilentlyContinue | Where-Object { $_.Directory.Name -match '^\d+(\.\d+)+' } | Sort-Object { [version](($_.Directory.Name -split '-')[0]) } | Select-Object -Last 1 -ExpandProperty FullName
if (!$tool) { $tool = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" }
if (!(Test-Path -LiteralPath $tool)) { Write-Host "DEFENDER|ausente"; exit 3 }
# As máquinas do GitHub vêm com os discos fora do exame.
foreach ($skip in @((Get-MpPreference).ExclusionPath)) { if ($skip) { Remove-MpPreference -ExclusionPath $skip } }
if (!$NoUpdate) { & $tool -SignatureUpdate | Out-Host }
$accused = "Threat\s*:|found \d+ threat"
$folder = if (Test-Path -LiteralPath $target -PathType Container) { Split-Path $target } else { Split-Path (Split-Path $target) }
$probe = Join-Path $folder "teste-do-antivirus.txt"
# Em partes, para este próprio arquivo não ser acusado.
$sample = 'X5O!P%@AP[4\PZX54(P^)7CC)7}' + '$EICAR-STANDARD-' + 'ANTIVIRUS-TEST-FILE!$H+H*'
[IO.File]::WriteAllText($probe, $sample)
$seen = (& $tool -Scan -ScanType 3 -File $probe -DisableRemediation 2>&1 | Out-String)
Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
if ($seen -notmatch $accused) { Write-Host $seen; Write-Host "DEFENDER|o exame nao esta valendo nesta maquina"; exit 3 }
Write-Host "DEFENDER|exame valendo: o arquivo de teste foi acusado"
$text = (& $tool -Scan -ScanType 3 -File $target -DisableRemediation 2>&1 | Out-String)
$code = $LASTEXITCODE
Write-Host $text
try { $s = Get-MpComputerStatus; Write-Host "DEFENDER|assinaturas|$($s.AntivirusSignatureVersion)|$($s.AntivirusSignatureLastUpdated)" } catch { Write-Host "DEFENDER|estado desconhecido" }
if ($text -match $accused) { Write-Host "DEFENDER|acusou|$target"; exit 1 }
if ($code -eq 0 -and $text -match "found no threats") { Write-Host "DEFENDER|limpo|$target"; exit 0 }
Write-Host "DEFENDER|nao examinou|$code"; exit 3
