param([string]$Path)
# Печатает страницу каждого заголовка 1-2 уровня и общее число страниц (по вёрстке Word).
$w = New-Object -ComObject Word.Application
$w.Visible = $false; $w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open((Resolve-Path $Path).Path, $false, $true, $false)
  $d.Repaginate()
  "pages: " + $d.ComputeStatistics(2)
  foreach ($p in $d.Paragraphs) {
    $lvl = $p.OutlineLevel
    if ($lvl -le 2) { $t = $p.Range.Text.Trim(); if ($t) { "p" + $p.Range.Information(3) + " L" + $lvl + " " + $t.Substring(0, [Math]::Min(60, $t.Length)) } }
  }
  $d.Close($false)
} finally { $w.Quit() }
