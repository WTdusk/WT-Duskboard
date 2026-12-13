param([string]$Proxy='')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$dependencyRoot=Join-Path $projectRoot 'third_party\NeuralAmpModelerCore'
$lock=Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'dependencies.lock.json') | ConvertFrom-Json
$gitOptions=@()
if ($Proxy) { $gitOptions=@('-c',"http.proxy=$Proxy",'-c',"https.proxy=$Proxy") }
if (!(Test-Path -LiteralPath $dependencyRoot)) {
    & git @gitOptions clone $lock.NeuralAmpModelerCore.repository $dependencyRoot
    if ($LASTEXITCODE -ne 0) { throw 'NAM clone failed' }
}
& git @gitOptions -C $dependencyRoot checkout --detach $lock.NeuralAmpModelerCore.commit
if ($LASTEXITCODE -ne 0) { throw 'NAM revision checkout failed' }
# Only top-level Eigen is required. Do not recursively fetch unused audio tools.
& git @gitOptions -C $dependencyRoot submodule update --init Dependencies/eigen
if ($LASTEXITCODE -ne 0) { throw 'Eigen initialization failed' }
$eigenRevision=& git -C (Join-Path $dependencyRoot 'Dependencies\eigen') rev-parse HEAD
if ($eigenRevision.Trim() -ne $lock.eigen.commit) { throw 'Eigen revision mismatch' }
