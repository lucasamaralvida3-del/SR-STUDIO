param(
    [Parameter(Mandatory=$true)][string]$JobsJson,
    [Parameter(Mandatory=$true)][string]$OutputPdf,
    [Parameter(Mandatory=$true)][string]$Model
)

# Cartaz "Meio a meio": uma folha por trabalho, todas na mesma apresentação e no mesmo PDF.
$ErrorActionPreference = "Stop"
$Letter = "Algerian"

function Get-ShapeByName($slide, [string]$name) {
    for ($i = 1; $i -le $slide.Shapes.Count; $i++) {
        $shape = $slide.Shapes.Item($i)
        if ($shape.Name -eq $name) { return $shape }
    }
    throw "Campo '$name' não encontrado no modelo."
}

function Set-Words($slide, [string]$name, [string]$text) {
    # WordArt: a letra estica até encher a caixa, então o tamanho da caixa não pode mudar.
    $shape = Get-ShapeByName $slide $name
    try { $shape.TextFrame2.AutoSize = 0 } catch {}
    $text = $text -replace "`n", "`r"
    try {
        $shape.TextFrame2.TextRange.Text = $text
    } catch {
        $shape.TextFrame.TextRange.Text = $text
    }
    # A mesma letra do arquivo da loja, em todas as linhas e nas letras com acento.
    try { $shape.TextFrame2.TextRange.Font.Name = $Letter } catch { $shape.TextFrame.TextRange.Font.Name = $Letter }
}

$ppt = $null
$pres = $null
try {
    $jobs = @(Get-Content -LiteralPath $JobsJson -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ })
    if ($jobs.Count -lt 1) { throw "Nenhuma folha para montar." }

    $pptType = [type]::GetTypeFromProgID("PowerPoint.Application")
    if ($null -eq $pptType) { throw "Microsoft PowerPoint não está registrado no Windows." }
    $ppt = [Activator]::CreateInstance($pptType)
    $ppt.Visible = -1

    $pres = $ppt.Presentations.Open($Model, 0, 0, 0)
    # De trás para a frente: cada cópia entra logo depois do modelo, e a ordem final fica certa.
    for ($n = $jobs.Count - 1; $n -ge 0; $n--) {
        [void]$pres.Slides.Item(1).Duplicate()
        $slide = $pres.Slides.Item(2)
        $job = $jobs[$n]
        Set-Words $slide "SR_CIMA_NOME" ([string]$job.cima_nome)
        Set-Words $slide "SR_CIMA_PRECO" ([string]$job.cima_preco)
        Set-Words $slide "SR_CIMA_UNIDADE" ([string]$job.cima_unidade)
        Set-Words $slide "SR_BAIXO_NOME" ([string]$job.baixo_nome)
        Set-Words $slide "SR_BAIXO_PRECO" ([string]$job.baixo_preco)
        Set-Words $slide "SR_BAIXO_UNIDADE" ([string]$job.baixo_unidade)
        Write-Output ("OK|{0}" -f ($n + 1))
    }
    $pres.Slides.Item(1).Delete()
    $pres.SaveAs($OutputPdf, 32, 0)
    if (-not (Test-Path -LiteralPath $OutputPdf)) { throw "O PowerPoint não criou o PDF." }
    Write-Output ("BATCH_DONE|{0}" -f $jobs.Count)
}
finally {
    if ($null -ne $pres) { try { $pres.Saved = -1; $pres.Close() } catch {} }
    if ($null -ne $ppt) { try { $ppt.Quit() } catch {} }
}
