param([string]$Source, [string[]]$Targets, [int[]]$Numbers)
# Copies the title page (first section) of $Source into each target .docx in place of the empty
# first page left by build_word.ps1, then sets the practical work number on the title.
$ErrorActionPreference = "Stop"
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
    $src = $w.Documents.Open((Resolve-Path $Source).Path, $false, $true, $false)
    $titleRange = $src.Sections(1).Range   # includes the section break that ends the title page
    for ($i = 0; $i -lt $Targets.Count; $i++) {
        $path = (Resolve-Path $Targets[$i]).Path
        $d = $w.Documents.Open($path, $false, $false, $false)
        # build_word.ps1 starts the document with one empty paragraph holding a page break
        $first = $d.Paragraphs(1).Range
        if ($first.Text.Trim([char]12, [char]13, ' ') -eq '') { $first.Delete() | Out-Null }
        $d.Range(0, 0).FormattedText = $titleRange.FormattedText
        $title = $d.Sections(1).Range
        $f = $title.Find
        $f.ClearFormatting(); $f.Replacement.ClearFormatting()
        $null = $f.Execute("РАБОТЕ №5", $false, $false, $false, $false, $false, $true, 0, $false,
                           "РАБОТЕ №$($Numbers[$i])", 2)
        $d.Save()
        $d.Close()
        "inserted title -> $($Targets[$i]) (№$($Numbers[$i]))"
    }
    $src.Close($false)
}
finally { $w.Quit() }
