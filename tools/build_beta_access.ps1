param(
  [Parameter(Mandatory=$true)][string]$Output,
  [string]$Review = ''
)
# Compila o SR_Studio_Beta.exe (abre o canal Beta e mostra a tela de atualização).
# Com -Review, também desenha as três telas em PNG para conferir o visual.
$ErrorActionPreference = 'Stop'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if(-not (Test-Path $vswhere)) { throw "vswhere nao encontrado: $vswhere" }
$vs = (& $vswhere -latest -products * -requires Microsoft.Component.MSBuild -property installationPath | Select-Object -First 1).Trim()
if(-not $vs) { throw 'Visual Studio/MSBuild nao localizado.' }
$csc = Join-Path $vs 'MSBuild\Current\Bin\Roslyn\csc.exe'
if(-not (Test-Path $csc)) { throw "Roslyn csc nao encontrado: $csc" }
$ref = 'C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8'
if(-not (Test-Path $ref)) { throw 'Reference Assemblies .NET 4.8 nao encontradas.' }
$icon = 'src/srstudio/assets/brand/SR_Studio.ico'
if(Test-Path 'staging/logo_update/source/SR_Studio.ico') { $icon = 'staging/logo_update/source/SR_Studio.ico' }
$dir = Split-Path $Output -Parent
if($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
$cscArgs = @(
  '/nologo', '/target:winexe', '/platform:anycpu', '/optimize+', '/deterministic+', '/langversion:7.3', '/codepage:65001',
  "/win32icon:$icon",
  "/out:$Output",
  '/resource:src/srstudio/assets/fonts/SRAnton-Regular.ttf,SRAnton.ttf',
  "/reference:$ref\mscorlib.dll",
  "/reference:$ref\System.dll",
  "/reference:$ref\System.Core.dll",
  "/reference:$ref\System.Drawing.dll",
  "/reference:$ref\System.Windows.Forms.dll",
  "/reference:$ref\System.Web.Extensions.dll",
  'installer/beta/SRStudioBetaResilient.cs'
)
& $csc @cscArgs
if($LASTEXITCODE -ne 0) { throw "Falha na compilacao: $LASTEXITCODE" }
if(-not (Test-Path $Output)) { throw 'EXE Beta nao foi gerado.' }
$p = Start-Process -FilePath (Resolve-Path $Output) -ArgumentList '/selftest' -Wait -PassThru
if($p.ExitCode -ne 0) { throw "Self-test Beta falhou: $($p.ExitCode)" }
if($Review) {
  New-Item -ItemType Directory -Force -Path $Review | Out-Null
  foreach($state in @('baixando', 'abrindo', 'erro')) {
    $png = Join-Path (Resolve-Path $Review) ("atualizacao-$state.png")
    $r = Start-Process -FilePath (Resolve-Path $Output) -ArgumentList @('--render', $state, "`"$png`"") -Wait -PassThru
    if($r.ExitCode -ne 0 -or -not (Test-Path $png)) { throw "A tela '$state' nao foi desenhada ($($r.ExitCode))." }
  }
}
Write-Host ("SR_Studio_Beta.exe pronto: " + (Get-Item $Output).Length + " bytes")
