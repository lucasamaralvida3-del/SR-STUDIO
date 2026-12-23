param(
  [Parameter(Mandatory=$true)][string]$Output,
  [string]$Review = ''
)
# Compila o Instalador_SR_Studio_Beta.exe, já com o SR_Studio_Beta.exe (tela de atualização) dentro.
# Com -Review, também desenha as telas em PNG para conferir o visual.
$ErrorActionPreference = 'Stop'
if((Split-Path $Output -Leaf) -like 'SR_Studio_Beta*') { throw 'Este nome faria o SR Studio trocar o instalador pela tela de atualizacao.' }
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = (& $vswhere -latest -products * -requires Microsoft.Component.MSBuild -property installationPath | Select-Object -First 1).Trim()
$csc = Join-Path $vs 'MSBuild\Current\Bin\Roslyn\csc.exe'
if(-not (Test-Path $csc)) { throw "Roslyn csc nao encontrado: $csc" }
$ref = 'C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8'
if(-not (Test-Path $ref)) { throw 'Reference Assemblies .NET 4.8 nao encontradas.' }
$dir = Split-Path $Output -Parent
if($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
$access = Join-Path ([IO.Path]::GetTempPath()) 'sr-setup-access\SR_Studio_Beta.exe'
& (Join-Path $PSScriptRoot 'build_beta_access.ps1') -Output $access
$cscArgs = @(
  '/nologo', '/target:winexe', '/platform:anycpu', '/optimize+', '/deterministic+', '/langversion:7.3', '/codepage:65001',
  '/win32icon:staging/logo_update/source/SR_Studio.ico',
  "/out:$Output",
  '/resource:src/srstudio/assets/fonts/SRAnton-Regular.ttf,SRAnton.ttf',
  "/resource:$access,SR_Studio_Beta.exe"
)
foreach($name in @('mscorlib', 'System', 'System.Core', 'System.Drawing', 'System.Windows.Forms', 'System.Web.Extensions')) { $cscArgs += "/reference:$ref\$name.dll" }
& $csc @cscArgs 'installer/beta-setup/SRStudioBetaSetup.cs'
if($LASTEXITCODE -ne 0) { throw "Falha na compilacao: $LASTEXITCODE" }
if($Review) {
  New-Item -ItemType Directory -Force -Path $Review | Out-Null
  foreach($state in @('inicio', 'atualizar', 'procurando', 'baixando', 'instalando', 'pronto', 'erro', 'aberto', 'remover', 'remover-pronto')) {
    $png = Join-Path (Resolve-Path $Review) "instalador-$state.png"
    $r = Start-Process -FilePath (Resolve-Path $Output) -ArgumentList @('--render', $state, "`"$png`"") -Wait -PassThru
    if($r.ExitCode -ne 0 -or -not (Test-Path $png)) { throw "A tela '$state' nao foi desenhada ($($r.ExitCode))." }
  }
}
Write-Host ("Instalador pronto: " + (Get-Item $Output).Length + " bytes")
