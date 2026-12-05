# VIPER Sim Hub

Modular Mechanical FEA (Finite Element Analysis) simulation studio & static engineering archive hub for the **VIPER 6-Wheel Rover (EPFL — CDR 2026)** and future association projects.

Built on a strict 3-layer static architecture (`Python Solvers` -> `JSON Contract` -> `Static Web Hub`), deployable directly to **GitHub Pages** with zero build step.

---

## Highlights

* **Central Project Hub & Archive Directory**: Auto-indexes all Python FEA studies (`cases/`) and standalone interactive HTML visualizers (`archives/`) with category, year, and keyword filtering.
* **3 Switchable Themes** (persisted in `localStorage`):
  * **Studio** *(default)* — Neutral engineering dark ("passe-partout")
  * **Light** — Crisp blueprint / paper white for reports & PDFs
  * **VIPER** — Official EPFL VIPER CDR 2026 navy & emerald palette
* **Interactive FEA Studio**:
  * Live switching between pre-solved **real FEA load cases** (Static 1×, Dynamic 2×, 10° Slope Shear, 180 mm Obstacle Climb).
  * Multi-field plotting: **Von Mises Stress (MPa)**, **Displacement Magnitude (mm)**, **Bending Moment (N·m)**, and **Equivalent Strain (%)**.
  * **Pan & Zoom**, **Live Hover Element Probe** (inspect exact local stress, displacement, moment, and safety factor), and **Theme-Aware 3× HD PNG (transparent alpha)** & **Standalone SVG** export.

---

## Architecture

```text
viper-sim-hub/
├── core/
│   ├── theme_viper.css           # 3-theme design system (Studio / Light / VIPER)
│   ├── fea_viewer.js             # Generic interactive SVG FEA viewer (2D meshes + 1D frames)
│   └── exporter.js               # Theme-aware 3x HD PNG (transparent BG) & standalone SVG export
├── solvers/
│   ├── materials.json            # Standardized material library (TPU 98A, PETG, Carbon Ø16, Alu 6061)
│   ├── fem_2d.py                 # 2D Plane Stress P2 FEA solver (gmsh + scikit-fem: Honeycomb & S-Spokes)
│   └── beam_1d.py                # 2D Euler-Bernoulli frame solver (numpy + scipy: multi-material & pin hinges)
├── cases/
│   ├── manifest.json             # Auto-generated unified index of all FEA cases & archive tools
│   ├── 01_tire_coupon_2d/        # TPU 98A Honeycomb coupon (1.0 mm wall, 3 load cases)
│   ├── 02_rocker_arms_1d/        # Rocker-Bogie Design A — Carbon Ø16 mm + real P_bogie hinge + wheel legs
│   ├── 03_rocker_alu_1d/         # Rocker-Bogie Design A — Alu 6061 20×20 mm comparison (7.50 kg setup)
│   └── 04_tire_spokes_2d/        # TPU 98A Curved S-Spokes compliant tire coupon (3 load cases)
├── archives/
│   ├── metadata.json             # Optional tags/descriptions for archived tools
│   └── *.html                    # Auto-discovered standalone HTML tools (CAO 3D Hub, Coupons, Mass Budget)
├── run_sim.py                    # Unified CLI (`--all`, `<case>`, `--manifest-only`)
├── requirements.txt              # numpy, scipy, gmsh, scikit-fem
└── index.html                    # Central Hub + FEA Studio + Embedded Archive Viewer
```

---

## Quick Start

```bash
# 1. Setup virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Run all FEA simulations & update cases/manifest.json
python run_sim.py --all

# 3. Serve locally (or open index.html via VS Code Live Server)
python3 -m http.server 8000
```

Open **http://localhost:8000** in your browser.

---

## Adding New Studies or Archiving Past Tools

* **Add a new FEA case**: Create `cases/<id>/config.json` and run `python run_sim.py <id>`. It appears automatically in the Hub and FEA Studio.
* **Archive a standalone HTML tool / past project**: Drop any `.html` file into `archives/` (optionally add its title/year/summary in `archives/metadata.json`) and run `python run_sim.py --manifest-only`.

---

## Architecture Git Submodule & Déploiement GitHub Pages

Ce dépôt suit l'architecture **Git Submodule** définie dans [git_contexte.md](git_contexte.md) :

* **Source de vérité unique (`main`)** : ce dépôt public héberge le code de simulation (`solvers/`, `core/`, `index.html`, `run_sim.py`), les études publiques (`cases/`) et les visualiseurs archivés (`archives/`).
* **Intégration dans le dépôt Rover de l'association (`RayaneAmdg/XRC_Viper`)** : monté en tant que submodule sous `mechanics/sim-hub/`.
* **Confidentialité (dépôt public)** : `.gitignore` bloque automatiquement `.venv/`, `.env*`, `private/`, `local_cases/`, `gemini_example/` et les fichiers CAO/URDF propriétaires (`*.step`, `*.f3d`, `*.urdf`, etc.). Les configurations privées restent dans le dépôt parent du Rover.

### 1. Premier push vers GitHub & activation GitHub Pages

```bash
git add .
git commit -m "feat: initial VIPER Sim Hub (FEA solvers, central hub, archives)"
git remote add origin https://github.com/simontdd/viper-sim-hub.git
git push -u origin main
```

Le workflow [.github/workflows/pages.yml](.github/workflows/pages.yml) (et `.nojekyll`) déploie automatiquement le site statique sur **GitHub Pages** dès qu'on active **Settings -> Pages -> Source: GitHub Actions** (ou **Deploy from a branch: `main`**).

### 2. Intégrer comme submodule dans le dépôt Rover de l'asso (`RayaneAmdg/XRC_Viper`)

```bash
# Dans le dépôt parent du Rover :
git submodule add https://github.com/simontdd/viper-sim-hub.git mechanics/sim-hub
git commit -m "feat: add mechanical simulation hub as git submodule"
git push
```

### 3. Workflow quotidien (toujours commiter le submodule en premier)

```bash
# 1. Dans mechanics/sim-hub/ (toujours sur main, jamais detached HEAD)
cd mechanics/sim-hub
git checkout main && git pull origin main
# ... modifications + python run_sim.py --all ...
git add . && git commit -m "feat: ..." && git push origin main

# 2. Mettre à jour le pointeur dans le dépôt parent du Rover
cd ../..
git add mechanics/sim-hub
git commit -m "chore: update mechanics/sim-hub submodule pointer"
git push
```

*(Pour les autres membres de l'équipe : `git clone --recursive https://github.com/RayaneAmdg/XRC_Viper.git` ou `git submodule update --init --recursive`.)*
