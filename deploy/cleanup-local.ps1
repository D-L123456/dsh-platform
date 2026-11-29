#Requires -Version 5.1
<#
  DSH 本地磁盘清理
  ------------------------------------------------------------
  只删构建残留与废弃资源，不动源码 / 教材数据 / 课程包。

  用法（在本目录双击 cleanup-local.bat 也可以）：
    .\cleanup-local.ps1                 交互式，每个阶段问你一次
    .\cleanup-local.ps1 -Yes            全部自动确认（不含阶段3）
    .\cleanup-local.ps1 -Stage3 -Yes    连废弃的 3D 资源一起删
    .\cleanup-local.ps1 -DryRun         只统计，一个文件都不删
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Stage3,
    [switch]$Yes
)

$ErrorActionPreference = 'Continue'
$ProgressPreference    = 'SilentlyContinue'
$Root = 'D:\DSH'

# ---------------------------------------------------------------- 工具函数

function Format-Size {
    param([int64]$Bytes)
    if ($Bytes -ge 1GB) { return ('{0:N2} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1MB) { return ('{0:N1} MB' -f ($Bytes / 1MB)) }
    if ($Bytes -ge 1KB) { return ('{0:N0} KB' -f ($Bytes / 1KB)) }
    return ('{0} B' -f $Bytes)
}

function Get-DirSize {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return [int64](-1) }
    try {
        $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
                Measure-Object -Property Length -Sum).Sum
        if ($null -eq $sum) { return [int64]0 }
        return [int64]$sum
    } catch { return [int64](-1) }
}

function Confirm-Step {
    param([string]$Message)
    if ($DryRun) { return $true }
    if ($Yes)    { return $true }
    $ans = Read-Host "  $Message [Y/n]"
    if ([string]::IsNullOrWhiteSpace($ans)) { return $true }
    return ($ans.Trim() -match '^(y|yes|Y|是|好|删|好滴)$')
}

function Remove-DirSafe {
    <# 返回 @{ Ok; Freed; Note } #>
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return @{ Ok = $false; Freed = [int64]0; Note = '不存在' }
    }

    $size = Get-DirSize $Path
    if ($size -lt 0) { $size = [int64]0 }

    if ($DryRun) {
        return @{ Ok = $true; Freed = $size; Note = 'dry-run 未删' }
    }

    # 第一选择：PowerShell 原生删除
    try {
        Remove-Item -LiteralPath $Path -Recurse -Force -Confirm:$false -ErrorAction Stop
    } catch {
        # 第二选择：cmd 的 rd，对只读/深层嵌套更宽容
        $null = & cmd.exe /c "rd /s /q ""$Path""" 2>$null
    }

    $gone = -not (Test-Path -LiteralPath $Path)
    if ($gone) {
        return @{ Ok = $true; Freed = $size; Note = '已删除' }
    }
    $left = Get-DirSize $Path
    return @{ Ok = $false; Freed = [int64]0; Note = ("仍占用 " + (Format-Size $left)) }
}

function Invoke-Stage {
    <# 统一执行一个阶段：列清单 → 确认 → 逐个删 → 汇总 #>
    param(
        [string]$Title,
        [string]$Desc,
        [string[]]$Targets,
        [string]$Warn = ''
    )

    $existing = @()
    $total = [int64]0
    $rows = @()
    foreach ($t in $Targets) {
        $sz = Get-DirSize $t
        if ($sz -ge 0) {
            $existing += $t
            $total += $sz
            $label = $t
            if ($label.StartsWith($Root, [System.StringComparison]::OrdinalIgnoreCase)) {
                $label = $label.Substring($Root.Length).TrimStart('\')
            }
            $rows += [pscustomobject]@{ Name = $label; Size = $sz; Path = $t }
        }
    }

    Write-Host ""
    Write-Host ("=" * 66) -ForegroundColor DarkGray
    Write-Host ("  $Title") -ForegroundColor Cyan
    Write-Host ("  $Desc") -ForegroundColor Gray
    if ($Warn) { Write-Host ("  ! $Warn") -ForegroundColor Yellow }
    Write-Host ("=" * 66) -ForegroundColor DarkGray

    if ($existing.Count -eq 0) {
        Write-Host "  没有需要处理的项目，跳过。" -ForegroundColor DarkGray
        return [int64]0
    }

    Write-Host ("  共 {0} 项，合计 {1}" -f $existing.Count, (Format-Size $total)) -ForegroundColor White
    if ($rows.Count -le 12) {
        foreach ($r in $rows) {
            Write-Host ("    {0,-34} {1,10}" -f $r.Name, (Format-Size $r.Size)) -ForegroundColor DarkGray
        }
    } else {
        foreach ($r in ($rows | Sort-Object Size -Descending | Select-Object -First 3)) {
            Write-Host ("    {0,-34} {1,10}" -f $r.Name, (Format-Size $r.Size)) -ForegroundColor DarkGray
        }
        Write-Host ("    ... 其余 {0} 项" -f ($rows.Count - 3)) -ForegroundColor DarkGray
    }
    Write-Host ""

    if (-not (Confirm-Step "确认处理这 $($existing.Count) 项？")) {
        Write-Host "  已跳过本阶段。" -ForegroundColor Yellow
        return [int64]0
    }

    $freed = [int64]0
    $okCount = 0
    $failCount = 0
    $i = 0
    foreach ($t in $existing) {
        $i++
        $tag = $t
        if ($tag.StartsWith($Root, [System.StringComparison]::OrdinalIgnoreCase)) {
            $tag = $tag.Substring($Root.Length).TrimStart('\')
        }
        $r = Remove-DirSafe $t
        if ($r.Ok) {
            $freed += $r.Freed
            $okCount++
            if ($DryRun -or $existing.Count -le 12 -or ($i % 5 -eq 0) -or $i -eq $existing.Count) {
                Write-Host ("    [{0,2}/{1}] {2,-34} {3}" -f $i, $existing.Count, $tag, $r.Note) -ForegroundColor DarkGreen
            }
        } else {
            $failCount++
            Write-Host ("    [{0,2}/{1}] {2,-34} {3}" -f $i, $existing.Count, $tag, $r.Note) -ForegroundColor Yellow
        }
    }

    Write-Host ""
    if ($DryRun) {
        Write-Host ("  可释放 {0}（dry-run，未实际删除）" -f (Format-Size $freed)) -ForegroundColor Cyan
    } else {
        Write-Host ("  释放 {0}  成功 {1} / 失败 {2}" -f (Format-Size $freed), $okCount, $failCount) -ForegroundColor Green
    }
    return $freed
}

# ---------------------------------------------------------------- 开始

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$freeBefore = (Get-PSDrive D).Free
$totalSizeBefore = (Get-ChildItem -LiteralPath $Root -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum

Write-Host ""
Write-Host "  DSH 本地磁盘清理" -ForegroundColor Cyan
Write-Host "  ------------------------------------------------------------" -ForegroundColor DarkGray
Write-Host ("  D 盘可用 : {0}" -f (Format-Size $freeBefore))
if ($totalSizeBefore) { Write-Host ("  项目体积 : {0}" -f (Format-Size ([int64]$totalSizeBefore))) }
Write-Host ("  模式     : {0}" -f $(if ($DryRun) { 'DryRun 只统计不删除' } elseif ($Yes) { '全部确认' } else { '交互确认' })) -ForegroundColor $(if ($DryRun) { 'Cyan' } else { 'Gray' })
if (-not $isAdmin) {
    Write-Host "  提示：当前非管理员。若个别文件被占用，关掉 npm run dev / vite 后重跑。" -ForegroundColor DarkGray
}

# ---------------- 阶段 1：临时构建目录
$tmpPattern = '^\.?(tmp|bcheck|build-check|dist-check|dist-fs-check|dist-action)'
$stage1Targets = @(Get-ChildItem -LiteralPath (Join-Path $Root 'frontend') -Directory -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match $tmpPattern } |
            Sort-Object Name |
            ForEach-Object { $_.FullName })

$f1 = Invoke-Stage `
    -Title '阶段 1 / 3  临时构建目录' `
    -Desc  '历次 vite build --outDir 校验留下的副本，删完 npm run dev 照常启动' `
    -Targets $stage1Targets

# ---------------- 阶段 2：其它构建产物与日志
$stage2Targets = @(
    (Join-Path $Root 'frontend\tests\pages\dist')
    (Join-Path $Root 'frontend\dist')
    (Join-Path $Root 'frontend\dist-docker-check')
    (Join-Path $Root '.shots')
    (Join-Path $Root '_backup')
    (Join-Path $Root 'logs')
)
$f2 = Invoke-Stage `
    -Title '阶段 2 / 3  构建产物与日志' `
    -Desc  'dist 是旧构建（部署用 dist-release，不受影响）；.shots 是探针截图；_backup 是已确认的四门课备份' `
    -Targets $stage2Targets

# ---------------- 阶段 3：废弃 3D 资源（可选）
$f3 = [int64]0
$stage3Targets = @(
    (Join-Path $Root 'frontend\public\gx')
    (Join-Path $Root 'frontend\public\textures')
    (Join-Path $Root 'competition')
)
$stage3Alive = @($stage3Targets | Where-Object { Test-Path -LiteralPath $_ })

if ($stage3Alive.Count -gt 0) {
    if (-not $Stage3 -and -not $DryRun -and -not $Yes) {
        Write-Host ""
        Write-Host ("=" * 66) -ForegroundColor DarkGray
        Write-Host "  阶段 3 / 3  废弃的 3D 资源（可选，约 171 MB）" -ForegroundColor Cyan
        Write-Host "  public\gx 82MB、public\textures 7MB、competition 83MB" -ForegroundColor Gray
        Write-Host "  删掉后 /gx/galaxy.html 等旧 3D 演示页打不开，Vue 端已无入口。" -ForegroundColor Gray
        Write-Host "  这几个文件 git 都跟踪着，随时 git checkout 可恢复。" -ForegroundColor Gray
        Write-Host ("=" * 66) -ForegroundColor DarkGray
        if (-not (Confirm-Step '要删这 3 项吗？（n = 跳过）')) {
            Write-Host "  已跳过阶段 3。" -ForegroundColor Yellow
            $stage3Alive = @()
        }
    }
    if ($stage3Alive.Count -gt 0) {
        if ($Yes -and -not $Stage3) {
            Write-Host ""
            Write-Host "  阶段 3 需要显式加 -Stage3 才会删，本次跳过。" -ForegroundColor Yellow
        } else {
            $f3 = Invoke-Stage `
                -Title '阶段 3 / 3  废弃的 3D 资源' `
                -Desc  '旧的 galaxy / avatar_demo 页面用的模型与贴图，Vue 端零引用' `
                -Targets $stage3Targets `
                -Warn  '删掉后旧 3D 演示页打不开，git checkout 可恢复'
        }
    }
}

# ---------------- 汇总
$freeAfter = (Get-PSDrive D).Free
$totalFreed = $f1 + $f2 + $f3

Write-Host ""
Write-Host ("=" * 66) -ForegroundColor DarkGray
Write-Host "  完成" -ForegroundColor Green
Write-Host ("=" * 66) -ForegroundColor DarkGray
Write-Host ("  脚本统计释放 : {0}" -f (Format-Size $totalFreed))
Write-Host ("  D 盘可用     : {0}  ->  {1}" -f (Format-Size $freeBefore), (Format-Size $freeAfter))
Write-Host ""
Write-Host "  保留未动：" -ForegroundColor Gray
Write-Host "    frontend\node_modules   开发依赖" -ForegroundColor DarkGray
Write-Host "    backend\data            教材与向量库" -ForegroundColor DarkGray
Write-Host "    packs                   四门课课程包" -ForegroundColor DarkGray
Write-Host "    frontend\dist-release   部署用的前端产物 6.6MB" -ForegroundColor DarkGray
Write-Host ""
if (-not $DryRun) {
    Write-Host "  验证一下开发环境还能起来：" -ForegroundColor Gray
    Write-Host "    cd D:\DSH\frontend ; npm run dev" -ForegroundColor DarkGray
}
Write-Host ""

exit 0
