param([ValidateSet('Release','Debug')][string]$Configuration='Release')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$cmakeCommand=Get-Command cmake -ErrorAction SilentlyContinue
if ($cmakeCommand) { $cmakePath=$cmakeCommand.Source } else {
    $vswherePath='C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
    $installPath=if (Test-Path -LiteralPath $vswherePath) { & $vswherePath -latest -products * -property installationPath } else { $null }
    if ($installPath) {
        $cmakePath=Join-Path $installPath 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
    } else {
        $cmakePath=@(
            'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe',
            'C:\Program Files\Microsoft Visual Studio\2022\Professional\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe',
            'C:\Program Files\Microsoft Visual Studio\2022\Enterprise\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe',
            'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
        ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
}
if (!(Test-Path -LiteralPath $cmakePath)) { throw 'CMake was not found. Install Visual Studio C++ and CMake tools.' }
& $cmakePath -S $projectRoot -B (Join-Path $projectRoot 'build') -A x64
if ($LASTEXITCODE -ne 0) { throw 'Configuration failed' }
& $cmakePath --build (Join-Path $projectRoot 'build') --config $Configuration --parallel 6 --target PedalLibraryCheck PedalProbe PedalRateCheck PedalLab_VST3 PedalLab_Standalone PedalHostCheck
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
