param([Parameter(Mandatory=$true)][string]$Setup)
# Prova o instalador Beta em um Windows limpo: instala a Beta publicada, conserta um arquivo apagado,
# desinstala e confere que o que é da pessoa ficou.
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'SRStudio'
$app = Join-Path $root 'App\SRStudio5\SR Studio 5.exe'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'SR Studio'
$keys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
function Must([bool]$ok, [string]$what) { if(-not $ok) { throw "FALHOU: $what" }; Write-Host "ok  $what" }
function Run([string[]]$options) {
  $clock = [Diagnostics.Stopwatch]::StartNew()
  $p = Start-Process -FilePath (Resolve-Path $Setup) -ArgumentList $options -PassThru
  if(-not $p.WaitForExit(900000)) { $p.Kill(); throw 'O instalador passou de 15 minutos.' }
  Write-Host ("$options -> codigo " + $p.ExitCode + ' em ' + [int]$clock.Elapsed.TotalSeconds + 's')
  if($p.ExitCode -ne 0) { Get-ChildItem (Join-Path $root 'Logs') -Filter *.log | ForEach-Object { Write-Host "== $($_.Name)"; Get-Content $_.FullName -Tail 40 -Encoding UTF8 } }
  return $p.ExitCode
}
if(Test-Path $root) { throw 'Este computador ja tem o SR Studio; a prova precisa de um Windows limpo.' }

# Sobras do instalador antigo da Estavel, com fotos da pessoa.
$photo = Join-Path $root 'ProductImages\foto.png'
New-Item -ItemType Directory -Force -Path (Split-Path $photo) | Out-Null
Set-Content $photo 'foto da pessoa'
New-Item -Path "$keys\SRStudio" -Force | Out-Null

Must ((Run @('/silencioso')) -eq 0) 'instalou'
$published = (Invoke-RestMethod 'https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main/beta/manifest.json')
$state = Get-Content -Raw (Join-Path $root 'Config\installed.json') | ConvertFrom-Json
Must (Test-Path $app) 'programa no lugar'
Must ($state.version -eq $published.version) "versao publicada ($($state.version))"
Must ((Get-Content -Raw (Join-Path $root 'Config\launcher.json') | ConvertFrom-Json).channel -eq 'beta') 'canal Beta'
$access = Join-Path $root 'Launcher\SR_Studio_Beta.exe'
Must ((Get-FileHash $access).Hash -ieq $published.beta_access.sha256) 'tela de atualizacao publicada'
$shell = New-Object -ComObject WScript.Shell
foreach($link in @((Join-Path $desktop 'SR Studio Beta.lnk'), (Join-Path $menu 'SR Studio Beta.lnk'))) {
  Must ((Test-Path $link) -and $shell.CreateShortcut($link).TargetPath -eq $access) "atalho $link"
}
Must (Test-Path "$keys\SRStudioBeta") 'aparece nos aplicativos instalados'
Must (-not (Test-Path "$keys\SRStudio")) 'entrada antiga, que apagava as fotos, saiu'
Must (-not (Get-Process 'SR Studio 5' -ErrorAction SilentlyContinue)) 'nao abriu o programa sozinho'

Remove-Item $app
Must ((Run @('/silencioso', '/sem-atalho')) -eq 0) 'consertou'
Must (Test-Path $app) 'arquivo apagado voltou'

Must ((Run @('/silencioso', '/desinstalar')) -eq 0) 'desinstalou'
for($i = 0; $i -lt 30 -and (Test-Path (Join-Path $root 'Launcher')); $i++) { Start-Sleep 1 }
Must (-not (Test-Path $app)) 'programa saiu'
Must (-not (Test-Path (Join-Path $root 'Launcher'))) 'pasta do atualizador saiu'
Must (-not (Test-Path (Join-Path $desktop 'SR Studio Beta.lnk'))) 'icone da area de trabalho saiu'
Must (-not (Test-Path $menu)) 'menu iniciar limpo'
Must (-not (Test-Path "$keys\SRStudioBeta")) 'saiu dos aplicativos instalados'
Must ((Get-Content $photo) -eq 'foto da pessoa') 'fotos da pessoa continuam'

# Agora com a janela, como a pessoa usa: Enter instala, e Esc só fecha depois que tudo terminou.
$window = Start-Process -FilePath (Resolve-Path $Setup) -PassThru
Start-Sleep 10
Must ($shell.AppActivate($window.Id)) 'janela aberta'
$shell.SendKeys('{ENTER}')
Start-Sleep 6
$shell.AppActivate($window.Id) | Out-Null
$shell.SendKeys('{ESC}')
Start-Sleep 2
Must (-not $window.HasExited) 'nao fecha no meio da instalacao'
for($i = 0; $i -lt 300 -and -not (Test-Path "$keys\SRStudioBeta"); $i++) { Start-Sleep 2 }
Start-Sleep 4
Must ((Test-Path $app) -and (Test-Path (Join-Path $desktop 'SR Studio Beta.lnk'))) 'instalou pela janela'
Must (-not $window.HasExited) 'ficou na tela Tudo pronto'
$shell.AppActivate($window.Id) | Out-Null
$shell.SendKeys('{ESC}')
Must ($window.WaitForExit(10000)) 'fechou'
