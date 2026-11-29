# sync D:\DSH main docs into the session workspace (the GUI file viewer can only open files inside the workspace).
# Windows PowerShell 5.1 reads .ps1 as ANSI unless a BOM exists -> this file is written WITH a UTF-8 BOM.
param([string]$Workspace = "C:\Users\11523\Documents\deepseek-harness\default-workspace")

$docs = @("产品构想与交接.md", "平台架构与使用说明.md", "需求规格书-闯关体验与出题台.md", "README.md")

foreach ($name in $docs) {
  $src = Join-Path "D:\DSH" $name
  if (-not (Test-Path -LiteralPath $src)) { Write-Output ("skip (missing source): " + $src); continue }
  $dst = Join-Path $Workspace $name
  Copy-Item -LiteralPath $src -Destination $dst -Force
  Write-Output ("synced " + $src + "  ->  " + $dst + "  (" + (Get-Item -LiteralPath $dst).Length + " bytes)")
}
