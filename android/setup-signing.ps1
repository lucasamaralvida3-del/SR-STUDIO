# Run locally on your Windows PC. Never commit the key or password.
$ErrorActionPreference = 'Stop'
$repo = 'lucasamaralvida3-del/SR-STUDIO'
$branch = 'release/android-mobile-2-premium'
$alias = 'sr-mobile'
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Instale o GitHub CLI (https://cli.github.com/) e execute novamente.' }
$keytool = Get-Command keytool -ErrorAction SilentlyContinue
if (-not $keytool -and $env:JAVA_HOME) {
    $p = Join-Path $env:JAVA_HOME 'bin\keytool.exe'
    if (Test-Path $p) { $keytool = Get-Item $p }
}
if (-not $keytool) { throw 'Instale o JDK 17 e configure JAVA_HOME antes de continuar.' }
$keytoolPath = if ($keytool.Source) { $keytool.Source } else { $keytool.FullName }
& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) { & gh auth login --hostname github.com --web; if ($LASTEXITCODE -ne 0) { throw 'Login GitHub necessário.' } }
$dir = Join-Path $env:LOCALAPPDATA 'SRStudio\Signing'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$key = Join-Path $dir 'sr-mobile.p12'
Write-Host "Chave privada local: $key"
$secure = Read-Host 'Digite uma senha forte para a chave (guarde-a em local seguro)' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
if ($password.Length -lt 12) { throw 'Use uma senha de pelo menos 12 caracteres.' }
function Set-RepoSecret([string]$name,[string]$value) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = (Get-Command gh).Source
    $info.Arguments = "secret set $name --repo $repo"
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $true
    $process = [System.Diagnostics.Process]::Start($info)
    try {
        $process.StandardInput.Write($value)
        $process.StandardInput.Close()
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "Falha ao configurar $name." }
    } finally { $process.Dispose() }
}
try {
    $env:SR_LOCAL_KEY_PASSWORD = $password
    if (-not (Test-Path -LiteralPath $key)) {
        & $keytoolPath -genkeypair -keystore $key -storetype PKCS12 -alias $alias -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=SR Studio Mobile, O=SR Studio, C=BR' -storepass:env SR_LOCAL_KEY_PASSWORD -keypass:env SR_LOCAL_KEY_PASSWORD
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar a chave.' }
    }
    & $keytoolPath -list -keystore $key -alias $alias -storepass:env SR_LOCAL_KEY_PASSWORD
    if ($LASTEXITCODE -ne 0) { throw 'A chave existente não pôde ser validada. Não substitua a chave.' }
    Set-RepoSecret 'SR_ANDROID_KEYSTORE_BASE64' ([Convert]::ToBase64String([IO.File]::ReadAllBytes($key)))
    Set-RepoSecret 'SR_ANDROID_STORE_PASSWORD' $password
    Set-RepoSecret 'SR_ANDROID_KEY_ALIAS' $alias
    Set-RepoSecret 'SR_ANDROID_KEY_PASSWORD' $password
    Write-Host 'Secrets configurados. Solicitando publicação...'
    $marker = 'android/publish-request.txt'
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([DateTime]::UtcNow.ToString('o')))
    $endpoint = "repos/$repo/contents/$marker"
    $body = @{message='[publish-mobile-beta] Publicar Mobile com assinatura permanente';branch=$branch;content=$encoded}
    $existing = & gh api ("${endpoint}?ref=$branch") --jq '.sha' 2>$null
    if ($LASTEXITCODE -eq 0 -and $existing) { $body.sha = $existing }
    $body | ConvertTo-Json -Compress | & gh api -X PUT $endpoint --input - --jq '.commit.sha'
    if ($LASTEXITCODE -ne 0) { throw 'Secrets configurados, mas o acionamento da publicação falhou.' }
    Write-Host 'Publicação solicitada. Faça um backup seguro da chave .p12 e da senha, fora do repositório.'
} finally {
    Remove-Item Env:SR_LOCAL_KEY_PASSWORD -ErrorAction SilentlyContinue
    $password = $null
    $secure.Dispose()
}
