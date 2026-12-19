# Build report.md -> report.docx using only manual %%pagebreak%% markers (no LibreOffice-measured auto splits),
# then keep captions with tables and keep each table chunk on one page. Splits are chosen by measuring in Word
# (word_pages.ps1), because Word paginates differently from LibreOffice.
param([string]$InputPath, [string]$OutputPath)
$ErrorActionPreference = "Stop"
$Root = "D:\Создание отчетов"
$Pandoc = "C:\Users\arion\AppData\Local\Pandoc\pandoc.exe"
$Python = "C:\Users\arion\AppData\Local\Programs\Python\Python311\python.exe"
$Here = $PSScriptRoot
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("pmw_" + [Guid]::NewGuid().ToString("N") + ".docx")
$env:PM_MANIFEST_PATH = Join-Path ([IO.Path]::GetTempPath()) ("pmw_" + [Guid]::NewGuid().ToString("N") + ".txt")
Remove-Item Env:PM_SPLIT_MAP_PATH -ErrorAction SilentlyContinue
& $Pandoc $InputPath "--reference-doc=$Root\template\reference.docx" "--lua-filter=$Root\filters\pm-typography.lua" "--lua-filter=$Root\filters\pm-styles.lua" -o $Tmp
if ($LASTEXITCODE -ne 0) { throw "pandoc failed" }
& $Python "$Root\postprocess.py" $Tmp $OutputPath
if ($LASTEXITCODE -ne 0) { throw "postprocess failed" }
& $Python "$Here\widen.py" $OutputPath | Out-Null
& $Python "$Here\keep_tables.py" $OutputPath | Out-Null
& $Python "$Here\fix_nk.py" $OutputPath | Out-Null
Remove-Item $Tmp, $env:PM_MANIFEST_PATH -ErrorAction SilentlyContinue
Remove-Item Env:PM_MANIFEST_PATH -ErrorAction SilentlyContinue
Write-Host "Built $OutputPath"
