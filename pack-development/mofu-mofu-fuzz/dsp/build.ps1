param([string]$Output = 'build/mofu-dsp-repair')
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'MuffDSP.cpp'
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    $vs = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    $vcTool = Get-ChildItem (Join-Path $vs 'VC/Tools/MSVC') -Directory | Sort-Object Name | Select-Object -Last 1
    $sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10'
    $sdkVersion = (Get-ChildItem (Join-Path $sdk 'Include') -Directory | Sort-Object Name | Select-Object -Last 1).Name
    $env:INCLUDE = "$($vcTool.FullName)/include;$sdk/Include/$sdkVersion/ucrt;$sdk/Include/$sdkVersion/um;$sdk/Include/$sdkVersion/shared"
    $env:LIB = "$($vcTool.FullName)/lib/x64;$sdk/Lib/$sdkVersion/ucrt/x64;$sdk/Lib/$sdkVersion/um/x64"
    $compiler = Join-Path $vcTool.FullName 'bin/Hostx64/x64/cl.exe'
} else { $compiler = 'cl.exe' }
$build = (New-Item -ItemType Directory -Force $Output).FullName
$env:TMP = $env:TEMP = $build
& $compiler /nologo /std:c++17 /O2 /MT /W4 /LD $source "/Fo$build/MuffDSP.obj" "/Fe$build/MuffDSP.dll" /link /INCREMENTAL:NO
if ($LASTEXITCODE -ne 0) { throw 'DSP compilation failed' }
