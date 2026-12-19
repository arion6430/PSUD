param([string]$Path, [string]$Out)
# Opens a .docx in Word, updates all fields (TOC), exports PDF. The source file is not modified.
$ErrorActionPreference = "Stop"
$full = (Resolve-Path $Path).Path
$w = New-Object -ComObject Word.Application
$w.Visible = $false
try {
    $d = $w.Documents.Open($full, $false, $false)
    $d.Fields.Update() | Out-Null
    foreach ($t in $d.TablesOfContents) { $t.Update() }
    $d.ExportAsFixedFormat($Out, 17)
    $d.Close($false)
}
finally { $w.Quit() }
