# 🎧 Scanner de mots-clés audio → Excel

Outil qui **transcrit automatiquement des fichiers audio**, repère chaque fois
qu'un **mot-clé** est prononcé, **retranscrit le contexte autour de la
mention** (par défaut **10 s avant** et **45 s après**), et exporte le tout
dans un **fichier Excel** avec une ligne par extrait.

Chaque fichier est traité comme une **« task »** dans une file reprenable : si
le traitement est interrompu, il repart là où il s'était arrêté. Les
transcriptions sont mises en cache, donc changer les mots-clés et relancer est
quasi instantané (pas besoin de tout ré-écouter).

> ### 🖥️ 100 % local, sur ta carte graphique — aucun token API
> La transcription utilise **Whisper** (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper))
> qui tourne **entièrement sur ta machine**, sur ton **GPU NVIDIA**. Rien n'est
> envoyé dans le cloud, **aucun appel API, aucun token consommé**. Whisper *est*
> le modèle d'IA local qui fait le travail.

**Deux modes de source audio :**
- **`local`** (par défaut) — tu as déjà tes fichiers audio (MP3, M4A, WAV…) :
  pointe l'outil sur ton dossier, chaque fichier devient une task.
- **`rss`** — l'outil télécharge les enregistrements depuis un flux RSS audio.

---

## 📊 Ce que produit l'outil

Un fichier `extraits.xlsx` avec, pour chaque mention :

| Fichier | Date | **Minute de la mention** | Mot(s)-clé(s) | **Extrait retranscrit (-10s/+45s)** | Début | Fin | # | Fichier audio |
|---------|------|--------------------------|---------------|-------------------------------------|-------|-----|---|---------------|
| Enreg. 42 – … | 2025-01-01 | 01:02 | mon chum | « … Mon chum est vraiment quelqu'un de difficile… » | 00:52 | 01:47 | 42 | 042_….mp3 |

Le **nom du fichier** et la **minute de la mention** figurent en colonnes, plus
l'extrait retranscrit et les repères de temps exacts.

---

## ⚠️ Note pour un usage probatoire

- Whisper est très bon mais **pas parfait** : pour une pièce à conviction,
  **réécoute chaque extrait** et corrige la transcription si besoin. Les colonnes
  « Début / Fin » te donnent le repère temporel exact dans le fichier audio pour
  retrouver et vérifier chaque passage.
- En mode `local`, tes fichiers d'origine ne sont **ni copiés ni modifiés** :
  l'outil les lit sur place. Ils restent tes sources primaires vérifiables.
  (En mode `rss`, l'audio téléchargé est conservé dans `data/audio/`.)

---

## 🚀 Installation

### 1. Python + dépendances

```bash
pip install -r requirements.txt
```

### 2. ffmpeg (obligatoire — Whisper en a besoin pour lire l'audio)

- **macOS** : `brew install ffmpeg`
- **Windows** : `winget install ffmpeg` (ou <https://ffmpeg.org/download.html>)
- **Linux (Debian/Ubuntu)** : `sudo apt install ffmpeg`

Vérifie : `ffmpeg -version`

### 3. GPU NVIDIA (recommandé — c'est ce qui fait tout le travail)

`faster-whisper` utilise ton GPU via CUDA. Il te faut :

- un **pilote NVIDIA** à jour ;
- les bibliothèques **CUDA 12** + **cuDNN 9** :

  ```bash
  pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
  ```

Vérifie que ta carte est vue : `nvidia-smi`.

> 💡 La première transcription télécharge le modèle Whisper (~3 Go pour
> `large-v3`, ~1,5 Go pour `medium`). Sans GPU ou avec peu de VRAM, mets
> `device: cpu` / `compute_type: int8` (plus lent) ou un modèle plus petit
> (`medium`, `small`) dans `config.yaml`.

---

## ⚡ Démarrage rapide (script tout-en-un)

Un script vérifie l'environnement (Python, ffmpeg, GPU), installe les
dépendances dans un `.venv`, puis lance le traitement :

- **Linux / macOS** :
  ```bash
  ./run.sh --episodes 1-2   # test sur 2 fichiers d'abord
  ./run.sh                  # puis tout
  ```
- **Windows** :
  ```bat
  run.bat --episodes 1-2
  run.bat
  ```

(Avant : dépose tes fichiers audio dans `audios/` et tes mots-clés dans
`keywords.txt`.)

Pendant le traitement, chaque fichier affiche son temps, la **moyenne par
fichier** et une **estimation du temps restant** :

```
[3/120] 042 - enregistrement
    → transcription en cours (peut être long)…
    ✓ 2 extrait(s) — 2m18s · moyenne 2m22s/ép · reste ~4h37m (117 ép.)
```

---

## ▶️ Utilisation détaillée

Tout se pilote via `config.yaml` + `keywords.txt`, et 4 commandes.

### Étape 0 — mets tes fichiers audio dans le dossier source

Par défaut, l'outil scanne le dossier **`audios/`** (réglable via
`source.audio_dir` dans `config.yaml`). Dépose-y tes fichiers audio (les
sous-dossiers sont explorés). Le **nom de chaque fichier** devient son
identifiant dans l'Excel — nomme-les clairement.

### Lister les fichiers détectés (tasks)

```bash
python -m audio_scanner list
```

### Lancer le traitement complet (tous les fichiers)

```bash
python -m audio_scanner scan
```

### Traiter seulement certains fichiers

```bash
python -m audio_scanner scan --episodes 1,2,5-9
```

Idéal pour tester sur 1-2 fichiers avant de tout lancer.

### Changer les mots-clés et re-scanner SANS re-transcrire (rapide)

Ajoute/retire des mots dans `keywords.txt`, puis :

```bash
python -m audio_scanner rescan-keywords
```

Cela rejoue seulement la détection sur les transcriptions déjà en cache et
régénère l'Excel en quelques secondes.

### Régénérer seulement l'Excel

```bash
python -m audio_scanner report
```

---

## ⚙️ Configurer les mots-clés

Tu as **un fichier dédié** pour ça : **`keywords.txt`**. Colle-y tous tes mots
ou expressions, **un par ligne**. Les lignes vides et celles commençant par
`#` sont ignorées.

```text
# keywords.txt
mon chum
chum
mon ex
mon conjoint
```

La recherche **ignore la casse et les accents** et gère les expressions de
plusieurs mots. Tu peux aussi (optionnel) ajouter des mots directement dans la
section `keywords:` de `config.yaml` — les deux listes sont fusionnées et
dédoublonnées automatiquement.

La fenêtre d'extraction se règle dans `config.yaml` :

```yaml
window:
  seconds_before: 10   # 10 s avant la mention
  seconds_after: 45    # 45 s après
```

## 🇨🇦 Audio en français québécois

L'outil est réglé pour le **français québécois** :

- Le modèle par défaut est **`large-v3`** (l'accent québécois est plus dur à
  transcrire ; c'est le plus fiable).
- Un **`initial_prompt`** dans `config.yaml` oriente Whisper vers le
  vocabulaire québécois (« chum », « blonde », « tanné », « pantoute »…), ce
  qui réduit les erreurs de transcription. Tu peux l'enrichir avec des mots
  fréquents dans tes enregistrements.

## 🔗 Outils similaires

Le plus proche est [**Dropseeker**](https://github.com/cfinke/Dropseeker) :
il transcrit de l'audio et extrait des **clips audio** N secondes avant/après
un mot-clé. Différence ici : on produit un **Excel retranscrit** (colonnes
fichier + minute + extrait texte) et l'outil est **réglé pour le québécois**.
Les briques de transcription sous-jacentes ([faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[WhisperX](https://github.com/m-bain/whisperx),
[whisper-timestamped](https://github.com/linto-ai/whisper-timestamped)) ne font
pas la partie scan/rapport.

---

## 🔎 Mode RSS (optionnel) — flux audio distant

> Utile seulement si tu passes `source.type: "rss"` dans `config.yaml`. Pour
> des fichiers déjà présents sur ton disque, reste en mode `local` (défaut) et
> ignore cette section.

Renseigne soit une **URL de flux RSS** dans `feed.rss_url`, soit un
identifiant de l'annuaire iTunes dans `feed.apple_id` (l'outil retrouve alors
l'URL du flux automatiquement).

---

## 🗂️ Organisation des fichiers de travail

```
audios/              # (mode local) TES fichiers audio — lus sur place, jamais modifiés
data/
├── audio/           # (mode rss) fichiers téléchargés
├── transcripts/     # transcriptions en cache (JSON, mots horodatés)
└── state.json       # état de la file de tasks (reprise après interruption)
extraits.xlsx        # le rapport final
```

## 🧩 Comment ça marche (pipeline)

```
Source (dossier local  ou  flux RSS) ──► liste de fichiers (tasks)
   │
   └─ pour chaque fichier :
        1. récupération de l'audio     (local = sur place ; rss = téléchargé)
        2. transcription Whisper GPU + horodatage   (data/transcripts/, cache)
        3. détection des mots-clés
        4. extraction du contexte -10s / +45s
   ──► agrégation ──► Excel
```

## 🧪 Tests

```bash
python tests/test_matcher.py
```
