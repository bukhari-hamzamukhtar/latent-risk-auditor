# docs/srs/update_with_word.ps1 - fills in the table of contents, the lists of figures and tables
# and the page numbers with Word, saves the .docx and writes the PDF next to it. Run after build_srs.py:
#     powershell -ExecutionPolicy Bypass -File docs\srs\update_with_word.ps1
param([string]$Docx = (Join-Path $PSScriptRoot "PID_52_SRS.docx"))
$Pdf = [IO.Path]::ChangeExtension($Docx, ".pdf")
$Log = Join-Path $PSScriptRoot "update_with_word.log"
function L($m) { Add-Content -Path $Log -Value ((Get-Date -Format "HH:mm:ss") + " " + $m) }
Set-Content -Path $Log -Value "start"
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
$w.AutomationSecurity = 3
$w.Options.ConfirmConversions = $false
$w.Options.UpdateLinksAtOpen = $false
$w.Options.CheckGrammarAsYouType = $false
$w.Options.CheckSpellingAsYouType = $false
$w.Options.SaveNormalPrompt = $false
$w.Options.BackgroundSave = $false
try {
    $m = [Type]::Missing
    $doc = $w.Documents.Open($Docx, $false, $false, $false, "", "", $false, "", "", 0, $m, $false, $false, $m, $true)
    L ("opened, paragraphs " + $doc.Paragraphs.Count)
    $doc.Repaginate()
    for ($i = 1; $i -le $doc.TablesOfContents.Count; $i++) { $doc.TablesOfContents.Item($i).Update() }
    for ($i = 1; $i -le $doc.TablesOfFigures.Count; $i++) { $doc.TablesOfFigures.Item($i).Update() }
    L ("toc updated: " + $doc.TablesOfContents.Count + " contents, " + $doc.TablesOfFigures.Count + " figure lists")
    $doc.Fields.Update() | Out-Null
    foreach ($s in $doc.Sections) {
        foreach ($h in $s.Headers) { $h.Range.Fields.Update() | Out-Null }
        foreach ($f in $s.Footers) { $f.Range.Fields.Update() | Out-Null }
    }
    $doc.Repaginate()
    for ($i = 1; $i -le $doc.TablesOfContents.Count; $i++) { $doc.TablesOfContents.Item($i).UpdatePageNumbers() }
    for ($i = 1; $i -le $doc.TablesOfFigures.Count; $i++) { $doc.TablesOfFigures.Item($i).UpdatePageNumbers() }
    L "fields updated"
    $doc.Save()
    L "saved docx"
    $doc.ExportAsFixedFormat($Pdf, 17)
    L ("pdf written, pages " + $doc.ComputeStatistics(2))
    $doc.Close(0)
} catch {
    L ("ERROR " + $_.Exception.Message)
} finally {
    $w.Quit([ref]0)
    L "quit"
}
