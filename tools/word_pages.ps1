param([string]$Path)
# Reports, for every table in a .docx, the page of its caption and the page of each row as paginated by Word.
$ErrorActionPreference = "Stop"
$full = (Resolve-Path $Path).Path
$w = New-Object -ComObject Word.Application
$w.Visible = $false
try {
    $d = $w.Documents.Open($full, $false, $true)
    $d.Repaginate()
    $i = 0
    foreach ($t in $d.Tables) {
        $i++
        $start = $t.Range.Start
        $cap = $d.Range([Math]::Max(0, $start - 1), [Math]::Max(0, $start - 1)).Paragraphs(1).Range
        $capText = ($cap.Text -replace '\s+', ' ').Trim()
        if ($capText.Length -gt 50) { $capText = $capText.Substring(0, 50) }
        $capPage = $cap.Information(3)
        $pages = @()
        foreach ($r in $t.Rows) { $pages += $r.Range.Information(3); $pages += $r.Range.Characters.Last.Information(3) }
        $first = ($t.Rows(1).Range.Text -replace '[\r\n\a]+', ' | ').Trim()
        if ($first.Length -gt 40) { $first = $first.Substring(0, 40) }
        $groups = ($pages | Group-Object | ForEach-Object { "p$($_.Name):$($_.Count)" }) -join ' '
        $flag = if (($pages | Select-Object -Unique).Count -gt 1 -or $capPage -ne $pages[0]) { "  <-- BREAK" } else { "" }
        "T$i cap=p$capPage rows[$groups] [$capText]$flag"
    }
    $d.Close($false)
}
finally { $w.Quit() }
