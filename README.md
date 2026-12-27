# VidP – bloc local (LangIdent + Subtitle + Downscale)

```
video.mp4 ──> [file langident] ──> pod LangIdent ──> [file subtitle] ──> pod Subtitle
          ──> [file downscale] ──> pod Downscale ──> [file done]
                         (tous les pods partagent le volume /data)
```

Plus tard : Animal detect remplira la file `langident`, et la sortie de
Downscale (`OUTPUT_QUEUE` dans `k8s/downscale.yaml`) partira vers AWS au lieu de `done`.

## Contenu du dossier

| Élément | Rôle |
|---|---|
| `langident/`, `subtitle/` | code + Dockerfile de chaque pod |
| `podCompressVideo/` | code + Dockerfile du pod Downscale (compression 480p) |
| `k8s/pvc.yaml` | volume partagé `/data` (vidéos et résultats) |
| `k8s/redis.yaml` | Redis : les files qui enchaînent les pods |
| `k8s/langident.yaml`, `k8s/subtitle.yaml`, `k8s/downscale.yaml` | les trois pods |
| `setup.ps1` | crée le cluster, construit les images, déploie tout |
| `submit.ps1` | envoie une vidéo et récupère les résultats |

## 1. Installer les outils (une seule fois)

```powershell
winget install Docker.DockerDesktop      # puis lancez Docker Desktop
winget install Kubernetes.kubectl
winget install k3d.k3d                   # ou : choco install k3d
```
Fermez et rouvrez PowerShell, puis vérifiez : `docker version`, `kubectl version --client`, `k3d version`.

Si PowerShell refuse de lancer les scripts :
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 2. Tout installer

```powershell
.\setup.ps1
```
La première fois, comptez 5 à 15 minutes (construction des images et
téléchargement des modèles whisper). À la fin, `kubectl get pods` doit montrer
`redis`, `langident`, `subtitle` et `downscale` en `Running`.

Après une modification du code d'un pod, relancez simplement `.\setup.ps1`.

## 3. Envoyer une vidéo

```powershell
.\submit.ps1 .\video.mp4
```
Le script copie la vidéo dans le cluster, attend la fin du traitement puis
range les résultats dans `results\<id>\` : `lang.json`, `subs.srt`, `subs.vtt`,
`subs.json`, une copie de la vidéo et sa version compressée `<id>-480p.mp4`
(les sous-titres restent des fichiers séparés). Ouvrez une vidéo de ce dossier avec VLC :
les sous-titres s'affichent tout seuls.

## Commandes utiles pour déboguer

```powershell
kubectl get pods                                   # état des pods
kubectl logs -f deploy/langident                   # ce que fait LangIdent
kubectl logs -f deploy/subtitle                    # ce que fait Subtitle
kubectl logs -f deploy/downscale                   # ce que fait Downscale
kubectl describe pod -l app=subtitle               # pourquoi un pod ne démarre pas
kubectl exec deploy/redis -- redis-cli LLEN subtitle        # tâches en attente
kubectl exec deploy/redis -- redis-cli LRANGE errors 0 -1   # tâches en erreur
kubectl exec deploy/redis -- redis-cli DEL done errors      # vider l'historique
```

Arrêter / supprimer le cluster :
```powershell
k3d cluster stop vidp      # libère la mémoire, garde tout
k3d cluster delete vidp    # supprime tout (vidéos et résultats compris)
```
