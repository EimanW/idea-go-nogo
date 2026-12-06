# Requires the verified kind-idea-validator node and Docker Desktop Linux.
$ErrorActionPreference = 'Stop'
function Docker {
    & docker.exe --context desktop-linux @args
    if ($LASTEXITCODE) { throw "Docker failed: $($args[0])" }
}
$node = 'idea-validator-control-plane'
$registry = 'idea-phase4-registry'
$relay = 'idea-phase4-registry-relay'
$registryImage = 'registry:3@sha256:29172d09b5bc18e830ee72cb587f969766f6305b479daacab52575e1bbc27469'
$pythonImage = 'python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f'
$asset = Join-Path $PSScriptRoot 'registry-relay.py'
if ((Docker inspect $node | ConvertFrom-Json).Config.Labels.'io.x-k8s.kind.cluster' -ne 'idea-validator') {
    throw 'The dedicated kind node was not found'
}
foreach ($name in $registry,$relay) {
    if ((Docker ps -a --filter "name=^/${name}$" --format '{{.Names}}') -eq $name) {
        if ((Docker inspect $name | ConvertFrom-Json).Config.Labels.'idea.phase' -ne '4') {
            throw "Container name collision: $name"
        }
        Docker start $name | Out-Null
    } elseif ($name -eq $registry) {
        Docker run -d --name $registry --label idea.phase=4 --network kind `
            --publish 127.0.0.1:5014:5000 --mount 'type=volume,source=idea-phase4-registry-data,target=/var/lib/registry' `
            --restart unless-stopped $registryImage
    } else {
        Docker run -d --name $relay --label idea.phase=4 --network "container:$node" `
            --cap-drop ALL --security-opt no-new-privileges --user 10001:10001 --read-only `
            --mount "type=bind,source=$asset,target=/loopback-relay.py,readonly" `
            --restart unless-stopped $pythonImage python /loopback-relay.py registry
    }
}
$ready = $false
for ($attempt=0; $attempt -lt 12; $attempt++) {
    try {
        $ready = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 'http://127.0.0.1:5014/v2/').StatusCode -eq 200
    } catch { Start-Sleep -Seconds 2 }
    if ($ready) { break }
}
if (-not $ready) { throw 'Phase 4 registry did not respond on loopback' }
