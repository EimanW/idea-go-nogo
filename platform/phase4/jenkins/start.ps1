# Configure only the dedicated Phase 4 controller and its namespace-scoped kubeconfig.
param([Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string]$Revision)
$ErrorActionPreference = 'Stop'
function Docker {
    & docker.exe --context desktop-linux @args
    if ($LASTEXITCODE) { throw "Docker failed: $($args[0])" }
}
$kubeconfig = Join-Path (Split-Path -Parent (Get-Location)) 'idea-go-nogo/.cache/sulaim/kubeconfig'
function Kube {
    & kubectl --kubeconfig $kubeconfig --context kind-idea-validator -n idea-validator-final @args
    if ($LASTEXITCODE) { throw "kubectl failed: $($args[0])" }
}
function Write-Local($Path,$Content) { [IO.File]::WriteAllText($Path, $Content, [Text.UTF8Encoding]::new($false)) }
$root = (Get-Location).Path
$source = (New-Item -ItemType Directory -Force '.cache/phase4/jenkins-source').FullName
$private = (New-Item -ItemType Directory -Force '.cache/phase4/jenkins-private').FullName
$records = (New-Item -ItemType Directory -Force '.cache/phase4/jenkins-records').FullName
$cache = (Resolve-Path (Join-Path (Split-Path -Parent $root) 'idea-go-nogo/.cache/sulaim/m6/trivy-cache')).Path
$network = 'idea-final-jenkins-internal'
$name = 'idea-final-jenkins'
$init = Join-Path $PSScriptRoot 'init.groovy'
$setupFiles = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$head = git rev-parse HEAD
if ($LASTEXITCODE -or $head -ne $Revision) { throw 'Cannot bundle a different Phase 4 revision' }
$existing = Docker ps -a --filter "name=^/${name}$" --format '{{.Names}}'
if ($existing) { throw 'A Phase 4 controller already exists; preserve its builds and use the existing controller' }
$credentialPath = Join-Path $private 'admin'
if (-not (Test-Path -LiteralPath $credentialPath)) {
    $random = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($random) } finally { $rng.Dispose() }
    Write-Local $credentialPath ([Convert]::ToBase64String($random))
}
git bundle create (Join-Path $source 'source.bundle') HEAD
if ($LASTEXITCODE) { throw 'Could not create the read-only source bundle' }
git bundle verify (Join-Path $source 'source.bundle')
if ($LASTEXITCODE) { throw 'Source bundle verification failed' }
Write-Local (Join-Path $source 'revision') $Revision
Copy-Item -LiteralPath 'platform/phase4/jenkins/Jenkinsfile' -Destination (Join-Path $source 'Jenkinsfile')
$snapshot = Join-Path $source 'candidate.patch'
$env:GIT_INDEX_FILE = Join-Path $source 'candidate-index'
try {
    git read-tree HEAD
    if ($LASTEXITCODE) { throw 'Could not initialize the temporary snapshot index' }
    git add -A
    if ($LASTEXITCODE) { throw 'Could not inventory the candidate snapshot' }
    git diff --cached --binary --full-index "--output=$snapshot" HEAD
    if ($LASTEXITCODE) { throw 'Could not write the candidate patch' }
} finally {
    Remove-Item Env:GIT_INDEX_FILE
}
Write-Local (Join-Path $source 'snapshot') (Get-FileHash -Algorithm SHA256 -LiteralPath $snapshot).Hash.ToLowerInvariant()
Kube apply -f (Join-Path $PSScriptRoot 'rbac.yaml')
$token = Kube create token phase4-jenkins --duration=8h
$ca = Kube config view --raw --minify '-o=jsonpath={.clusters[0].cluster.certificate-authority-data}'
if (-not $ca -or -not $token) { throw 'Phase 4 Kubernetes credential creation failed' }
$localConfig = @{
    apiVersion='v1';kind='Config';'current-context'='kind-idea-validator'
    clusters=@(@{name='kind-idea-validator';cluster=@{
        server='https://idea-validator-control-plane:6443'
        'tls-server-name'='127.0.0.1'
        'certificate-authority-data'=$ca
    }})
    contexts=@(@{name='kind-idea-validator';context=@{
        cluster='kind-idea-validator';user='phase4-jenkins';namespace='idea-validator-final'
    }})
    users=@(@{name='phase4-jenkins';user=@{token=$token}})
}
Write-Local (Join-Path $private 'kubeconfig') ($localConfig | ConvertTo-Json -Depth 10)
if (-not (Docker network ls --filter "name=^${network}$" --format '{{.Name}}')) {
    Docker network create --internal --label idea.phase=4 $network
}
if ((Docker network inspect $network | ConvertFrom-Json).Internal -ne $true) {
    throw 'Jenkins requires its internal-only network'
}
foreach ($container in 'idea-validator-control-plane','idea-phase4-registry') {
    $networks = (Docker inspect $container | ConvertFrom-Json).NetworkSettings.Networks
    if (-not $networks.$network) { Docker network connect $network $container }
}
$socket = 'type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock'
$socketGroup = Docker run --rm --network none --mount "${socket},readonly" --entrypoint stat idea-phase4-jenkins:local -c '%g' /var/run/docker.sock
Docker run -d --name $name --label idea.phase=4 --network $network `
    --group-add $socketGroup --security-opt no-new-privileges `
    --env 'JAVA_OPTS=-Djenkins.install.runSetupWizard=false -Dhudson.model.UpdateCenter.never=true -Xmx768m' `
    --mount $socket --mount 'type=volume,source=idea-final-jenkins-home,target=/var/jenkins_home' `
    --mount "type=bind,source=$source,target=/phase4-source,readonly" `
    --mount "type=bind,source=$private,target=/phase4-credentials,readonly" `
    --mount "type=bind,source=$records,target=/phase4-records" `
    --mount "type=bind,source=$cache,target=/phase4-trivy,readonly" `
    --mount "type=bind,source=$init,target=/usr/share/jenkins/ref/init.groovy.d/phase4.groovy,readonly" `
    --mount "type=bind,source=$setupFiles,target=/phase4-setup,readonly" idea-phase4-jenkins:local
& (Join-Path $PSScriptRoot 'relay.ps1')
