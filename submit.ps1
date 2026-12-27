# VidP - envoie une vidéo dans le pipeline local et récupère les résultats
# Usage :  .\submit.ps1 .\video.mp4
#          .\submit.ps1 .\video.mp4 -NoWait     (envoie sans attendre le résultat)
param(
    [Parameter(Mandatory = $true)][string]$Video,
    [int]$TimeoutSec = 1800,
    [switch]$NoWait
)
$ErrorActionPreference = "Stop"
$OutputEncoding = [Text.UTF8Encoding]::new($false)      # accents corrects vers kubectl
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$file = Get-Item -LiteralPath $Video -ErrorAction Stop                     # chemin résolu avant de changer de dossier
Set-Location $PSScriptRoot

function Redis([string[]]$redisArgs) { kubectl exec deploy/redis -- redis-cli @redisArgs }

# 1. Identifiant unique de la tâche : nom de la vidéo + date
$base = $file.BaseName -replace '[^A-Za-z0-9_-]', '_'
$id = "$base-" + (Get-Date -Format "yyyyMMdd-HHmmss")
$remote = "/data/input/$id$($file.Extension.ToLower())"

# 2. Copie de la vidéo dans le volume partagé (via le pod LangIdent)
$pod = kubectl get pod -l app=langident --field-selector=status.phase=Running `
        -o jsonpath="{.items[0].metadata.name}"
if (-not $pod) { throw "Aucun pod LangIdent en marche : lancez d'abord .\setup.ps1" }

Write-Host "==> Copie de $($file.Name) dans le cluster..." -ForegroundColor Cyan
kubectl exec $pod -- mkdir -p /data/input
# kubectl cp ne gère pas les chemins Windows avec "D:" : on copie depuis le dossier de la vidéo
Push-Location $file.DirectoryName
try { kubectl cp $file.Name "${pod}:$remote" } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw "La copie de la vidéo a échoué." }

# 3. Ajout de la tâche dans la première file
$job = @{ id = $id; video = $remote; original_name = $file.Name } | ConvertTo-Json -Compress
$job | kubectl exec -i deploy/redis -- redis-cli -x LPUSH langident | Out-Null
Write-Host "==> Tâche $id envoyée" -ForegroundColor Cyan
if ($NoWait) { exit 0 }

# 4. Attente du résultat (file "done") ou d'une erreur (file "errors")
$start = Get-Date
$pattern = "*`"$id`"*"
while ($true) {
    $err = @(Redis @("LRANGE", "errors", "0", "-1")) | Where-Object { $_ -like $pattern } | Select-Object -First 1
    if ($err) { Write-Host ""; Write-Host "ERREUR : $(($err | ConvertFrom-Json).error)" -ForegroundColor Red; exit 1 }

    $done = @(Redis @("LRANGE", "done", "0", "-1")) | Where-Object { $_ -like $pattern } | Select-Object -First 1
    if ($done) { break }

    $elapsed = [int]((Get-Date) - $start).TotalSeconds
    if ($elapsed -gt $TimeoutSec) { throw "Pas de résultat après $TimeoutSec s. Regardez : kubectl logs deploy/langident" }
    $q = "langident=$(Redis @('LLEN','langident'))  subtitle=$(Redis @('LLEN','subtitle'))  downscale=$(Redis @('LLEN','downscale'))"
    Write-Host "`r   en cours... ${elapsed}s  (files en attente : $q)   " -NoNewline
    Start-Sleep -Seconds 3
}
Write-Host ""
Write-Host "==> Terminé en $([int]((Get-Date) - $start).TotalSeconds) s" -ForegroundColor Green

# 5. Récupération des résultats dans results\<id>\
New-Item -ItemType Directory -Force -Path "results" | Out-Null
kubectl cp "${pod}:/data/jobs/$id" "results/$id" | Out-Null
$out = Join-Path "results" $id
# vidéo + .srt du même nom : VLC charge les sous-titres tout seul
Copy-Item -LiteralPath $file.FullName (Join-Path $out "$id$($file.Extension)")
Copy-Item (Join-Path $out "subs.srt") (Join-Path $out "$id.srt")

# vidéo compressée par le pod Downscale (+ .srt du même nom, que VLC charge tout seul ;
# les sous-titres ne sont pas intégrés à la vidéo)
$result = $done | ConvertFrom-Json
kubectl cp "${pod}:$($result.compressed_video)" "results/$id/$id-480p.mp4" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "La récupération de la vidéo compressée a échoué." }
$compressed = Join-Path $out "$id-480p.mp4"
if ((Get-FileHash $compressed -Algorithm SHA256).Hash -ne $result.checksum_sha256) {
    throw "La vidéo compressée récupérée est incomplète (SHA-256 différent)."
}
Copy-Item (Join-Path $out "subs.srt") (Join-Path $out "$id-480p.srt")

Write-Host ""
Write-Host "--- Langue (lang.json) ---" -ForegroundColor Yellow
Get-Content (Join-Path $out "lang.json") -Encoding UTF8
Write-Host ""
Write-Host "--- Début des sous-titres (subs.srt) ---" -ForegroundColor Yellow
Get-Content (Join-Path $out "subs.srt") -Encoding UTF8 -TotalCount 12
Write-Host ""
Write-Host "--- Compression ---" -ForegroundColor Yellow
$c = $result.compression
Write-Host ("{0:N1} Mo -> {1:N1} Mo (ratio {2}, profil {3}, {4:N1} s)" -f `
    ($c.input_bytes / 1MB), ($c.output_bytes / 1MB), $c.compression_ratio, $c.profile_used, ($c.processing_duration_ms / 1000))
Write-Host ""
Write-Host "Tous les fichiers sont dans $out" -ForegroundColor Green
