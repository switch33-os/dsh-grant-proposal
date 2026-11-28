# -*- coding: utf-8 -*-
<#
把本仓库安装为 DeepSeek Harness 的本地插件（bundle）。

- 复制仓库到 <profile>/plugins/dsh-grant-proposal
- 在 node_modules 下建立同名 junction
- 在 profile 的 package.json 登记依赖与 bundle（修改前备份）

用法：
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -Profile web
#>
param(
    [string]$Profile = "desktop"
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $PSScriptRoot          # 仓库根目录
$name = 'dsh-grant-proposal'
$profileDir = Join-Path $env:USERPROFILE ".dsh\profiles\$Profile"

if (-not (Test-Path $profileDir)) {
    throw "找不到 DSH profile: $profileDir（先启动一次 DeepSeek Harness）"
}

$pluginsDir = Join-Path $profileDir 'plugins'
$target = Join-Path $pluginsDir $name
Write-Host "== 目标: $target" -ForegroundColor Cyan
New-Item -ItemType Directory -Path $pluginsDir -Force | Out-Null

# 1) 复制（排除开发产物）
if (Test-Path $target) { Remove-Item -Recurse -Force $target }
robocopy $here $target /E /NFL /NDL /NJH /NJS `
    /XD '.git' 'node_modules' '__pycache__' '.evalrun' '.gp' 'out' '.venv' `
    /XF '*.pyc' '*.log' /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy 失败: $LASTEXITCODE" }

# 2) node_modules junction
$nodeModules = Join-Path $profileDir 'node_modules'
$link = Join-Path $nodeModules $name
if (Test-Path $link) { Remove-Item -Force $link -Recurse -ErrorAction SilentlyContinue }
if (Test-Path $nodeModules) {
    cmd /c mklink /J "$link" "$target" | Out-Null
    Write-Host "== 已建立链接: $link" -ForegroundColor Cyan
} else {
    Write-Host "!! node_modules 不存在，跳过链接（可能需要先在 profile 里 pnpm install）" -ForegroundColor Yellow
}

# 3) 登记到 profile package.json
$pkgPath = Join-Path $profileDir 'package.json'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item $pkgPath "$pkgPath.bak-$ts"
$pkg = Get-Content -LiteralPath $pkgPath -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $pkg.dependencies.PSObject.Properties[$name]) {
    $pkg.dependencies | Add-Member -NotePropertyName $name -NotePropertyValue "file:./plugins/$name"
}
if ($pkg.dsh.profile.bundles -notcontains $name) {
    $pkg.dsh.profile.bundles += $name
}
$json = $pkg | ConvertTo-Json -Depth 20
[System.IO.File]::WriteAllText($pkgPath, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "== 已登记到 package.json（备份: package.json.bak-$ts）" -ForegroundColor Cyan

Write-Host ""
Write-Host "安装完成。重启 DeepSeek Harness 后，新会话技能目录里会出现 grant-proposal。" -ForegroundColor Green
Write-Host "不重启也可直接用: cd `"$target\assets\grant-proposal`"; python gp.py schema list" -ForegroundColor Green
