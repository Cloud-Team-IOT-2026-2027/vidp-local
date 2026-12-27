# VidP - installe le bloc local : cluster k3d + Redis + LangIdent + Subtitle + Downscale
# Usage :  .\setup.ps1              (crée ou met à jour tout)
#          .\setup.ps1 -SkipBuild   (ne reconstruit pas les images)
param(
    [string]$Cluster = "vidp",
    [switch]$SkipBuild
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Run([string]$what, [scriptblock]$cmd) {
    Write-Host "==> $what" -ForegroundColor Cyan
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "Échec : $what" }
}

# 1. Outils nécessaires
foreach ($tool in "docker", "k3d", "kubectl") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool est introuvable. Installez-le (voir README.md) puis rouvrez PowerShell."
    }
}
cmd /c "docker info >nul 2>&1"
if ($LASTEXITCODE -ne 0) { throw "Docker ne répond pas : lancez Docker Desktop et réessayez." }

# 2. Cluster Kubernetes (k3s dans Docker)
$clusters = k3d cluster list -o json | ConvertFrom-Json
if (-not ($clusters | Where-Object { $_.name -eq $Cluster })) {
    Run "Création du cluster $Cluster" { k3d cluster create $Cluster --wait }
} else {
    Write-Host "==> Le cluster $Cluster existe déjà" -ForegroundColor Cyan
    cmd /c "k3d cluster start $Cluster >nul 2>&1"
}
Run "Sélection du cluster" { kubectl config use-context "k3d-$Cluster" }

# 3. Images des pods (construites localement puis copiées dans le cluster,
#    pas besoin de Docker Hub pour l'instant)
$sources = [ordered]@{           # pod -> dossier contenant son Dockerfile
    langident = "./langident"
    subtitle  = "./subtitle"
    downscale = "./podCompressVideo/services/edge-compress"
}
$pods = @($sources.Keys)
if (-not $SkipBuild) {
    foreach ($p in $pods) {
        Run "Construction de l'image vidp-${p}:1.0" { docker build -t "vidp-${p}:1.0" $sources[$p] }
    }
    $images = $pods | ForEach-Object { "vidp-${_}:1.0" }
    Run "Import des images dans le cluster" { k3d image import @images -c $Cluster }
}

# 4. Déploiement
Run "Application des manifests" { kubectl apply -f k8s/ }
foreach ($p in $pods) {
    # redémarre le pod pour qu'il prenne la nouvelle image
    Run "Redémarrage de $p" { kubectl rollout restart "deployment/$p" }
}
foreach ($d in @("redis") + $pods) {
    Run "Attente de $d" { kubectl rollout status "deployment/$d" --timeout=600s }
}

Write-Host ""
kubectl get pods
Write-Host ""
Write-Host "Prêt ! Envoyez une vidéo avec :  .\submit.ps1 .\video.mp4" -ForegroundColor Green
