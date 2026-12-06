$ErrorActionPreference = 'Stop'
function Docker {
    & docker.exe --context desktop-linux @args
    if ($LASTEXITCODE) { throw "Docker failed: $($args[0])" }
}
$name = 'idea-final-jenkins-relay'
$network = 'idea-final-jenkins-internal'
$asset = Join-Path (Split-Path -Parent $PSScriptRoot) 'registry-relay.py'
$pythonImage = 'python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f'
if (-not (Docker ps -a --filter "name=^/${name}$" --format '{{.Names}}')) {
    Docker run -d --name $name --label idea.phase=4 --network bridge --publish 127.0.0.1:18085:8080 `
        --cap-drop ALL --security-opt no-new-privileges --user 10001:10001 --read-only `
        --mount "type=bind,source=$asset,target=/loopback-relay.py,readonly" `
        --restart unless-stopped $pythonImage python /loopback-relay.py final-jenkins
}
$proxy = Docker inspect $name | ConvertFrom-Json
if ($proxy.Config.Labels.'idea.phase' -ne '4') {
    throw 'Container name collision with the Phase 4 Jenkins relay'
}
if (-not $proxy.NetworkSettings.Networks.$network) {
    Docker network connect $network $name
}
if (-not $proxy.State.Running) {
    Docker start $name | Out-Null
}
