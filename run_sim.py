#!/usr/bin/env python3
"""
VIPER Sim Hub — Unified Simulation CLI & Hub Registry Generator.

Usage:
    python run_sim.py <case_name>
    python run_sim.py --all
    python run_sim.py --manifest-only
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from solvers.beam_1d import solve_beam_1d
from solvers.fem_2d import solve_fem_2d

ROOT_DIR = Path(__file__).resolve().parent
CASES_DIR = ROOT_DIR / "cases"
ARCHIVES_DIR = ROOT_DIR / "archives"
MATERIALS_PATH = ROOT_DIR / "solvers" / "materials.json"
MANIFEST_PATH = CASES_DIR / "manifest.json"


def load_materials() -> Dict[str, Any]:
    with MATERIALS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def discover_case_dirs() -> List[Path]:
    if not CASES_DIR.exists():
        return []
    return sorted(
        d for d in CASES_DIR.iterdir() if d.is_dir() and (d / "config.json").is_file()
    )


def run_case(case_dir: Path, materials: Dict[str, Any]) -> Dict[str, Any]:
    config_path = case_dir / "config.json"
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    case_id = config.get("id", case_dir.name)
    config["id"] = case_id
    solver_type = config["type"]

    t0 = time.perf_counter()
    if solver_type == "fea_2d":
        result = solve_fem_2d(config, materials)
    elif solver_type == "beam_1d":
        result = solve_beam_1d(config, materials)
    else:
        raise ValueError(f"Unknown solver type '{solver_type}' in {config_path}")
    elapsed = time.perf_counter() - t0

    result_path = case_dir / "result.json"
    with result_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    n_nodes = len(result["mesh"]["nodes"])
    n_elems = len(result["mesh"]["elements"])
    n_lc = len(result.get("load_cases", [1]))
    kpis = {k["label"]: f"{k['value']} {k['unit']}" for k in result["meta"]["kpis"]}
    max_def = kpis.get("Max Deflection", "N/A")
    max_vm = kpis.get("Max Von Mises", "N/A")
    sf = kpis.get("Safety Factor") or kpis.get("Min Safety Factor", "N/A")

    print(
        f"[OK] {case_id:<24} | {solver_type:<7} | "
        f"{n_nodes:4d} n, {n_elems:4d} e ({n_lc} LC) | "
        f"u = {max_def:<15} | VM = {max_vm:<10} | SF = {sf:<6} | {elapsed:.2f}s"
    )
    return result


def discover_archives() -> List[Dict[str, Any]]:
    """Auto-discover standalone HTML tools & historical project archives inside archives/."""
    if not ARCHIVES_DIR.exists():
        return []

    meta_file = ARCHIVES_DIR / "metadata.json"
    meta_map: Dict[str, Any] = {}
    if meta_file.is_file():
        with meta_file.open("r", encoding="utf-8") as f:
            meta_map = json.load(f)

    tools = []
    for html_path in sorted(ARCHIVES_DIR.glob("*.html")):
        fname = html_path.name
        m = meta_map.get(fname, {})
        default_title = fname.replace(".html", "").replace("_", " ").title()
        tools.append(
            {
                "id": fname.replace(".html", ""),
                "title": m.get("title", default_title),
                "category": m.get("category", "Archive Tool"),
                "year": str(m.get("year", "2026")),
                "milestone": m.get("milestone", "Archive"),
                "summary": m.get("summary", "Standalone interactive engineering tool."),
                "tags": m.get("tags", ["HTML5", "Interactive"]),
                "path": f"archives/{fname}",
            }
        )
    return tools


def regenerate_manifest() -> None:
    entries = []
    for case_dir in sorted(d for d in CASES_DIR.iterdir() if d.is_dir()):
        result_path = case_dir / "result.json"
        if not result_path.is_file():
            continue
        with result_path.open("r", encoding="utf-8") as f:
            res = json.load(f)
        meta = res["meta"]
        entries.append(
            {
                "id": meta["id"],
                "title": meta["title"],
                "subtitle": meta.get("subtitle", ""),
                "category": meta.get("category", "FEA Study"),
                "year": str(meta.get("year", "2026")),
                "milestone": meta.get("milestone", "CDR 2026"),
                "material": meta.get("material", ""),
                "type": meta["type"],
                "load_case_count": len(res.get("load_cases", [1])),
                "kpis": meta.get("kpis", []),
                "path": f"cases/{case_dir.name}/result.json",
            }
        )

    archives = discover_archives()

    manifest = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cases": entries,
        "archives": archives,
    }
    with MANIFEST_PATH.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(
        f"[MANIFEST] Updated {MANIFEST_PATH.relative_to(ROOT_DIR)} "
        f"({len(entries)} FEA case(s), {len(archives)} archive tool(s))."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="VIPER Sim Hub — FEA Simulation Runner")
    parser.add_argument("case_name", nargs="?", help="Case folder name inside cases/")
    parser.add_argument("--all", action="store_true", help="Run all simulation cases in cases/")
    parser.add_argument("--manifest-only", action="store_true", help="Only regenerate cases/manifest.json")
    args = parser.parse_args()

    if args.manifest_only:
        regenerate_manifest()
        return 0

    if not args.all and not args.case_name:
        parser.print_help()
        return 1

    materials = load_materials()

    if args.all:
        case_dirs = discover_case_dirs()
        if not case_dirs:
            print("No simulation cases found in cases/.")
            return 1
    else:
        target = CASES_DIR / args.case_name
        if not (target / "config.json").is_file():
            print(f"Error: Case '{args.case_name}' not found (missing {target / 'config.json'}).")
            return 1
        case_dirs = [target]

    print("=" * 116)
    print(" VIPER Sim Hub — Running FEA Simulations")
    print("=" * 116)
    for case_dir in case_dirs:
        run_case(case_dir, materials)

    regenerate_manifest()
    print("=" * 116)
    return 0


if __name__ == "__main__":
    sys.exit(main())
