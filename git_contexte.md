# Contexte Projet : Architecture Git Submodule (Simulation Rover)

Ce fichier définit l'architecture Git et les règles de développement pour la simulation du Rover. Il sert de référence pour les développeurs et les assistants IA (Antigravity / VS Code).

---

## 1. Configuration des Dépôts (À compléter)

* **Dépôt Parent (Projet Rover de l'asso) :**
  * URL : `https://github.com/RayaneAmdg/XRC_Viper.git`
  * Branche principale : `main`
  * Visibilité : `Privé`
* **Dépôt Enfant / Submodule (Simulation perso) :**
  * URL : `https://github.com/simontdd/viper-sim-hub.git`
  * Branche principale : `main`
  * Visibilité : `Public`
  * GitHub Pages : `https://simontdd.github.io/viper-sim-hub/`
* **Chemin du submodule dans le dépôt Rover :** `mechanics/sim-hub/`

---

## 2. Architecture & Règles Strictes (Pour l'IA et le dev)

1. **Source de vérité unique :** Tout le code de la simulation est développé et versionné dans le dépôt personnel (`<REPO_SIMULATION>`). Le dépôt du Rover ne contient qu'un pointeur (hash de commit) vers ce dépôt via `.gitmodules`.
2. **Sécurité & Confidentialité :** Le dépôt de simulation étant **public**, ne jamais y commiter de fichiers propriétaires, secrets, clés API, ou modèles CAO/URDF confidentiels appartenant à l'association. Les configurations spécifiques ou privées doivent rester dans le dépôt parent du Rover.
3. **Ordre des commits (CRITIQUE) :** Toujours commiter et pousser les modifications **à l'intérieur** du dossier submodule en premier, puis commiter la mise à jour du pointeur dans le dépôt parent du Rover. Ne jamais laisser le submodule dans un état *detached HEAD* lors du développement.

---

## 3. Commandes de Workflow

### A. Initialisation (À faire une seule fois dans le repo Rover)
Depuis la racine du dépôt Rover (sur une branche dédiée) :
```bash
git submodule add https://github.com/simontdd/viper-sim-hub.git mechanics/sim-hub
git commit -m "feat: add mechanical simulation hub as git submodule"
git push
```

### B. Développement quotidien (Modifier la simulation et mettre à jour le Rover)

1. **Se placer dans le submodule et s'assurer d'être sur `main` :**
   ```bash
   cd mechanics/sim-hub
   git checkout main
   git pull origin main
   ```
2. **Développer, commiter et pousser sur le repo perso :**
   ```bash
   git add .
   git commit -m "feat: description de la modif"
   git push origin main
   ```
3. **Mettre à jour le pointeur dans le repo du Rover :**
   ```bash
   cd ../..
   git add mechanics/sim-hub
   git commit -m "chore: update mechanics/sim-hub submodule pointer"
   git push
   ```

### C. Récupérer les dernières mises à jour du submodule (sans éditer localement)
Si des modifications ont été poussées directement sur le repo perso depuis un autre endroit :
```bash
git submodule update --remote mechanics/sim-hub
git add mechanics/sim-hub
git commit -m "chore: bump mechanics/sim-hub to latest main"
git push
```

---

## 4. Instructions pour les membres de l'asso (Équipe Rover)

* **Premier clonage du projet Rover :**
  ```bash
  git clone --recursive https://github.com/RayaneAmdg/XRC_Viper.git
  ```
* **Si le projet Rover est déjà cloné (et que le dossier `mechanics/sim-hub/` est vide) :**
  ```bash
  git submodule update --init --recursive
  ```
* **Après un `git pull` sur le repo Rover :**
  ```bash
  git submodule update --recursive
  ```