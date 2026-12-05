# VIPER Sim Hub — Cahier des charges & Spécifications Techniques

## 1. Objectif du projet

Créer **`viper-sim-hub`**, une plateforme locale (VS Code) et déployable sur **GitHub Pages** (100 % statique côté web) permettant de :
1. **Exécuter de vraies simulations mécaniques (MEF / FEA)** en Python sur les pièces du rover 6 roues **VIPER (EPFL — CDR 2026)**.
2. **Visualiser et exporter** les résultats (déformée réelle, carte de contraintes de Von Mises, KPIs, hypothèses) dans une interface web fixe au thème sombre VIPER, prête pour des slides (PNG HD 3x fond transparent & SVG).
3. **Ajouter de nouveaux cas d'étude sans jamais toucher au code web** : il suffit d'ajouter un dossier dans `cases/` et de relancer le script Python.

---

## 2. Architecture en 3 couches découplées

```text
[ 1. CALCUL (Python) ]  --->  [ 2. CONTRAT (JSON) ]  --->  [ 3. VISU (Web / GitHub Pages) ]
gmsh + scikit-fem             cases/<id>/result.json        index.html + core/fea_viewer.js
numpy / scipy                 cases/manifest.json           Thème VIPER, colorbar, export PNG/SVG
```

### Arborescence cible

```text
viper-sim-hub/
├── REQUIREMENTS.md               # Ce fichier de spécifications
├── README.md                     # Guide d'utilisation & déploiement GitHub Pages
├── requirements.txt              # numpy, scipy, gmsh, scikit-fem
├── run_sim.py                    # CLI unique : `python run_sim.py <case>` ou `--all`
├── index.html                    # Hub Web VIPER (point d'entrée GitHub Pages)
├── core/
│   ├── theme_viper.css           # Charte sombre VIPER (variables CSS, layout, cartes)
│   ├── exporter.js               # Export PNG HD (3x, alpha transparent) & SVG autonome
│   └── fea_viewer.js             # Moteur SVG générique (maillage 2D + poutres 1D)
├── solvers/
│   ├── materials.json            # Bibliothèque matériaux standardisée
│   ├── fem_2d.py                 # Solveur MEF 2D (contraintes planes, gmsh + scikit-fem)
│   └── beam_1d.py                # Solveur MEF Poutres 1D/2D (Euler-Bernoulli, numpy/scipy)
└── cases/
    ├── manifest.json             # Auto-généré par run_sim.py (liste des cas pour index.html)
    ├── 01_tire_coupon_2d/
    │   ├── config.json           # Pavé test TPU 98A (37x20 mm, prof. 60 mm, Honeycomb)
    │   └── result.json           # Généré par run_sim.py
    └── 02_rocker_arms_1d/
        ├── config.json           # Bras rocker-bogie (Carbone Ø16 mm vs Alu 20x20 mm)
        └── result.json           # Généré par run_sim.py
```

---

## 3. Bibliothèque matériaux (`solvers/materials.json`)

Définir au minimum les matériaux suivants (unités cohérentes en **mm**, **N**, **MPa** = N/mm²) :

| Clé | Nom affiché | Module de Young `E` (MPa) | Poisson `nu` | Limite élastique `sigma_y` (MPa) | Densité `rho` (g/cm³) | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `tpu_98a` | TPU 98A (FDM) | `26.0` | `0.45` | `8.5` | `1.21` | Hypothèse linéaire valable pour déformations < 15 % |
| `petg` | PETG (FDM) | `2100.0` | `0.38` | `45.0` | `1.27` | Jantes, jonctions, brides imprimées 3D |
| `carbon_tube_16` | Carbon Fiber Tube (OD 16 / ID 14 mm) | `70000.0` | `0.30` | `600.0` | `1.55` | Module longitudinal équivalent (tissé 3K) |
| `alu_6061_20x20` | Aluminum 6061-T6 (20x20 profile) | `69000.0` | `0.33` | `276.0` | `2.70` | Profilé structurel standard |

---

## 4. Contrat de données JSON (strict)

### 4.1 `cases/manifest.json`
Généré automatiquement par `run_sim.py` afin que `index.html` puisse lister les études sur GitHub Pages (sans backend) :

```json
{
  "generated_at": "2026-12-05T00:00:00Z",
  "cases": [
    {
      "id": "01_tire_coupon_2d",
      "title": "TPU 98A Test Coupon — Honeycomb (11.2 N)",
      "type": "fea_2d",
      "path": "cases/01_tire_coupon_2d/result.json"
    }
  ]
}
```

### 4.2 `cases/<id>/result.json`
Format unique consommé par `core/fea_viewer.js`. Toutes les longueurs sont en **mm**, forces en **N**, contraintes en **MPa**.

```json
{
  "meta": {
    "id": "01_tire_coupon_2d",
    "title": "TPU 98A Test Coupon — Honeycomb",
    "subtitle": "Carbon Setup (6.87 kg) · Static 1x Load",
    "type": "fea_2d",
    "solver": "gmsh + scikit-fem (2D Plane Stress, P1/P2 Triangles)",
    "material": "TPU 98A (E = 26 MPa, nu = 0.45)",
    "load_N": 11.2,
    "assumptions": [
      "Linear elastic isotropic material model (small-strain approximation).",
      "2D plane stress with uniform extrusion depth t = 60 mm.",
      "Bottom face fixed in Y; rigid body X-motion constrained at center."
    ],
    "kpis": [
      { "label": "Max Deflection", "value": "2.41", "unit": "mm", "accent": "amber" },
      { "label": "Max Von Mises", "value": "1.85", "unit": "MPa", "accent": "cyan" },
      { "label": "Safety Factor", "value": "4.6", "unit": "x", "accent": "emerald" },
      { "label": "Applied Load", "value": "11.2", "unit": "N", "accent": "red" }
    ]
  },
  "mesh": {
    "nodes": [[0.0, 0.0], [1.0, 0.0]],
    "elements": [[0, 1, 2]]
  },
  "fields": {
    "displacement": [[0.0, 0.0], [0.02, -0.15]],
    "von_mises_MPa": [0.12]
  },
  "annotations": {
    "supports": [{ "x": 18.5, "y": 0.0, "type": "fixed_xy" }],
    "loads": [{ "x": 18.5, "y": 20.0, "fx": 0.0, "fy": -11.2, "label": "F = 11.2 N" }]
  }
}
```

*(Note : pour `type: "beam_1d"`, `mesh.elements` contient des segments `[n0, n1]` au lieu de triangles `[n0, n1, n2]`.)*

---

## 5. Spécifications des solveurs Python

### 5.1 `solvers/fem_2d.py` (MEF 2D Contraintes Planes)
* **Mailleur :** `gmsh` (API Python, mode strictement headless sans fenêtre graphique).
* **Solveur :** `scikit-fem` (élasticité linéaire 2D en contraintes planes, éléments triangulaires).
* **Fonctionnalités :**
  * Génère la géométrie 2D depuis `config.json` (rectangle `L x H` avec peau supérieure `2.25 mm`, peau inférieure `2.70 mm`, et soustraction booléenne `occ.cut` d'alvéoles hexagonales Honeycomb en gardant les côtés gauche/droit ouverts ou fins selon `config.json`).
  * Applique les conditions limites : encastrement vertical sur le bord inférieur (`uy = 0`, et `ux = 0` sur un nœud central pour éviter le mouvement de corps rigide).
  * Applique la charge verticale répartie (`load_N / thickness_mm`) sur le bord supérieur.
  * Résout le système linéaire, extrait `displacement` par nœud et `von_mises_MPa` par élément.
  * Calcule les KPIs (`max_deflection_mm`, `max_von_mises_MPa`, `safety_factor = sigma_y / max_von_mises`).

### 5.2 `solvers/beam_1d.py` (MEF Poutres 2D Euler-Bernoulli)
* **Solveur :** matrice de rigidité directe 2D (3 DDL par nœud : `u, v, theta`) codée proprement en `numpy` + `scipy.sparse.linalg`.
* **Fonctionnalités :**
  * Prend les nœuds, segments, sections (`A`, `I`, `c` calculés depuis tube creux `OD/ID` ou profilé carré) et conditions aux limites depuis `config.json`.
  * Discrétise automatiquement chaque barre en sous-éléments (ex. 12 segments/barre) pour afficher une déformée courbe lisse et la distribution de contrainte de flexion le long des barres.
  * Calcule la flèche maximale (mm), la contrainte maximale de flexion (MPa) et le facteur de sécurité.

### 5.3 `run_sim.py` (Point d'entrée CLI)
* `python run_sim.py <case_name>` : lit `cases/<case_name>/config.json`, appelle le bon solveur (`fem_2d.py` ou `beam_1d.py`), écrit `cases/<case_name>/result.json`, puis régénère `cases/manifest.json`.
* `python run_sim.py --all` : exécute tous les dossiers présents dans `cases/`.
* Affiche un résumé clair dans le terminal (temps de calcul, nombre de nœuds/éléments, flèche max, contrainte max).

---

## 6. Cas d'étude initiaux à livrer

1. **`cases/01_tire_coupon_2d/`**
   * Pavé de test TPU 98A (`37 x 20 mm`, profondeur d'extrusion `60 mm`), grille d'alvéoles Honeycomb (paroi `~1.0 mm`, peau supérieure `2.25 mm`, bande de roulement `2.70 mm`).
   * Charge statique par roue du setup Carbone (6.87 kg) : **`11.2 N`** (optionnellement un 2e cas ou variante dynamique `22.5 N`).
2. **`cases/02_rocker_arms_1d/`**
   * Géométrie du rocker-bogie Design A (empattement 600 mm) :
     * `S3 = (-320, 231)`, `P_main = (0, 260)` (appui/pivot), `P_bogie = (160, 231)` (articulation interne), `S1 = (280, 231)`, `M2 = (40, 152)`.
   * Tube carbone `OD 16 mm / ID 14 mm` sous réaction roue verticale `11.2 N` (ou `22.5 N` dynamique sur roue avant `S1`).

---

## 7. Spécifications de l'interface Web (`index.html` + `core/`)

* **Zéro build step / Zéro framework lourd** : HTML5, CSS3 et JavaScript natif (ES Modules), directement compatible avec **VS Code Live Server** et **GitHub Pages**.
* **Charte graphique VIPER (CDR 2026) :**
  * Fond principal : `#07172F`
  * Cartes / panneaux : `#0E223D` avec bordures `#1E3A5F`
  * Accents : Émeraude `#10B981`, Cyan `#06B6D4`, Ambre `#F59E0B`, Rouge `#EF4444` (forces/sécurité).
  * Textes techniques et labels des graphiques en **anglais** (cohérence avec les slides CDR).
* **Layout & Contrôles :**
  * **Barre haute :** badge VIPER, sélecteur de cas (alimenté par `cases/manifest.json`), case `Transparent BG` (cochée par défaut), boutons `Export PNG (3x)` et `Export SVG`.
  * **Panneau latéral gauche :**
    * Curseur `Deformation Scale` (`0x` à `5x`, défaut `1.0x` pour les déplacements réels).
    * Sélecteur de champ colorimétrique : `Von Mises Stress (MPa)` / `Displacement Magnitude (mm)`.
    * Toggles : `Undeformed Ghost`, `Show Mesh Wireframe`, `Loads & Supports`.
    * **Cartes KPI** auto-générées depuis `meta.kpis`.
    * **Encadré `Solver & Assumptions`** affichant `meta.solver`, `meta.material` et `meta.assumptions`.
  * **Zone centrale SVG :** rendu vectoriel propre avec légende colorimétrique (colorbar calibrée `min` -> `max` avec unités), incluse dans les exports PNG 3x et SVG.

---

## 8. Critères de validation avant livraison

1. Créer un environnement virtuel `.venv` et installer `requirements.txt`.
2. Exécuter `python run_sim.py --all` sans erreur.
3. Vérifier la cohérence physique des `result.json` générés :
   * Coupon TPU 98A sous `11.2 N` : flèche de l'ordre du millimètre (`~1 à 4 mm`) et contrainte Von Mises cohérente (`< sigma_y`).
   * Bras rocker-bogie carbone sous `11.2 N` / `22.5 N` : flèche sous-millimétrique (`< 1 mm`) et large facteur de sécurité.
4. Vérifier que `index.html` charge correctement `cases/manifest.json` via un serveur HTTP local (`python -m http.server` ou VS Code Live Server) et que les exports **PNG 3x transparent** et **SVG** fonctionnent.