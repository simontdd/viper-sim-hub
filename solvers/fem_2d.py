"""
VIPER Sim Hub — 2D Plane Stress Finite Element Solver (gmsh + scikit-fem).

Features:
  - Parametric 2D geometries: Honeycomb lattice & S-Spokes compliant tire coupons
  - Quadratic P2 triangular elements (no shear locking in thin bending walls)
  - Multi-load-case support (solves all load cases on a single assembled stiffness matrix)
  - Vertical + optional horizontal shear traction, lateral bulge & strain telemetry

Units:
  - Length: mm
  - Force: N
  - Stress / Young's modulus: MPa (N/mm^2)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import gmsh
import numpy as np
from skfem import (
    Basis,
    ElementTriP2,
    ElementVector,
    FacetBasis,
    LinearForm,
    MeshTri,
    asm,
    condense,
    solve,
)
from skfem.models.elasticity import linear_elasticity


def _make_polygon_surface(coords: List[Tuple[float, float]]) -> int:
    """Create an OCC plane surface from an ordered list of 2D (x, y) coordinates."""
    pts = [gmsh.model.occ.addPoint(x, y, 0.0) for x, y in coords]
    lines = [gmsh.model.occ.addLine(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    loop = gmsh.model.occ.addCurveLoop(lines)
    return gmsh.model.occ.addPlaneSurface([loop])


def _make_hexagon_surface(cx: float, cy: float, radius: float, orientation: str = "flat") -> int:
    """Create a regular hexagon OCC surface centered at (cx, cy) with circumradius `radius`."""
    angle_offset = 0.0 if orientation == "flat" else math.pi / 6.0
    coords = [
        (
            cx + radius * math.cos(angle_offset + i * (math.pi / 3.0)),
            cy + radius * math.sin(angle_offset + i * (math.pi / 3.0)),
        )
        for i in range(6)
    ]
    return _make_polygon_surface(coords)


def _build_2d_mesh(geom: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """Build 2D coupon geometry (honeycomb or s_spokes) with gmsh OCC and return (p [2,N], t [3,M])."""
    width = float(geom["width_mm"])
    height = float(geom["height_mm"])
    mesh_size = float(geom.get("mesh_size_mm", 0.65))

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("Mesh.CharacteristicLengthMin", mesh_size * 0.45)
    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", mesh_size)
    gmsh.option.setNumber("Mesh.Algorithm", 6)  # Frontal-Delaunay

    try:
        gmsh.model.add("viper_2d_coupon")
        outer_surf = gmsh.model.occ.addRectangle(0.0, 0.0, 0.0, width, height)

        top_skin = float(geom.get("top_skin_mm", 2.25))
        bottom_skin = float(geom.get("bottom_skin_mm", 2.70))
        y_min = bottom_skin
        y_max = height - top_skin
        core_h = y_max - y_min

        # ------------------------------------------------------------------
        # Option A: Hexagonal Honeycomb Lattice
        # ------------------------------------------------------------------
        hc = geom.get("honeycomb")
        if hc:
            if core_h <= 0.5:
                raise ValueError("Invalid skin thicknesses: core height <= 0.5 mm.")

            wall = float(hc.get("wall_mm", 1.0))
            radius = float(hc.get("cell_radius_mm", 8.0))
            orientation = str(hc.get("orientation", "flat"))
            open_sides = bool(hc.get("open_sides", True))
            side_margin = float(hc.get("side_margin_mm", 0.0 if open_sides else wall))

            x_clip_min = -radius * 2.0 if open_sides else side_margin
            x_clip_w = (width + radius * 4.0) if open_sides else (width - 2.0 * side_margin)

            r_in = radius * math.sqrt(3.0) / 2.0
            cx_center = width * 0.5
            cy_center = 0.5 * (y_min + y_max)

            centers = []
            if orientation == "flat":
                dy = 2.0 * r_in + wall
                dx = 1.5 * radius + wall * math.sqrt(3.0) / 2.0
                n_cols = int(math.ceil((width * 0.5 + radius * 2.0) / dx)) + 1
                n_rows = int(math.ceil((core_h * 0.5 + radius * 2.0) / dy)) + 1
                for col in range(-n_cols, n_cols + 1):
                    cx = cx_center + col * dx
                    y_shift = (0.5 * dy) if (col % 2 != 0) else 0.0
                    for row in range(-n_rows, n_rows + 1):
                        cy = cy_center + row * dy + y_shift
                        if (cy + radius > y_min - 0.5) and (cy - radius < y_max + 0.5):
                            if (cx + radius > x_clip_min - 0.5) and (cx - radius < x_clip_min + x_clip_w + 0.5):
                                centers.append((cx, cy))
            else:
                dx = 2.0 * r_in + wall
                dy = 1.5 * radius + wall * math.sqrt(3.0) / 2.0
                n_cols = int(math.ceil((width * 0.5 + radius * 2.0) / dx)) + 1
                n_rows = int(math.ceil((core_h * 0.5 + radius * 2.0) / dy)) + 1
                for row in range(-n_rows, n_rows + 1):
                    cy = cy_center + row * dy
                    x_shift = (0.5 * dx) if (row % 2 != 0) else 0.0
                    for col in range(-n_cols, n_cols + 1):
                        cx = cx_center + col * dx + x_shift
                        if (cy + radius > y_min - 0.5) and (cy - radius < y_max + 0.5):
                            if (cx + radius > x_clip_min - 0.5) and (cx - radius < x_clip_min + x_clip_w + 0.5):
                                centers.append((cx, cy))

            hex_surfs = [(2, _make_hexagon_surface(cx, cy, radius, orientation)) for cx, cy in centers]
            if hex_surfs:
                clip_rect = gmsh.model.occ.addRectangle(x_clip_min, y_min, 0.0, x_clip_w, core_h)
                clipped_voids, _ = gmsh.model.occ.intersect(
                    hex_surfs, [(2, clip_rect)], removeObject=True, removeTool=True
                )
                if clipped_voids:
                    gmsh.model.occ.cut([(2, outer_surf)], clipped_voids, removeObject=True, removeTool=True)

        # ------------------------------------------------------------------
        # Option B: S-Spokes Compliant Tire Lattice
        # ------------------------------------------------------------------
        spokes = geom.get("s_spokes")
        if spokes:
            if core_h <= 0.5:
                raise ValueError("Invalid skin thicknesses: core height <= 0.5 mm.")

            n_spokes = int(spokes.get("count", 4))
            wall = float(spokes.get("wall_mm", 1.35))
            amplitude = float(spokes.get("amplitude_mm", 3.8))
            open_sides = bool(spokes.get("open_sides", True))
            n_pts = int(spokes.get("curve_samples", 14))

            pitch = width / n_spokes
            # Build void cavities between adjacent S-spokes (including extra left/right if open_sides)
            void_surfs = []
            start_k = -1 if open_sides else 0
            end_k = n_spokes + 1 if open_sides else n_spokes

            # Offset each spoke centerline so spokes are symmetric across width
            x_origin = 0.5 * pitch
            for k in range(start_k, end_k):
                x_left_base = x_origin + (k - 1) * pitch
                x_right_base = x_origin + k * pitch

                left_curve = []
                right_curve = []
                for s in range(n_pts + 1):
                    frac = s / n_pts
                    yy = (y_min - 0.5) + frac * (core_h + 1.0)
                    # Sinusoidal S-curve offset
                    u_norm = max(0.0, min(1.0, (yy - y_min) / core_h))
                    wave = amplitude * math.sin(2.0 * math.pi * u_norm)
                    # Slope factor so normal wall thickness stays uniform
                    dwave_dy = amplitude * (2.0 * math.pi / core_h) * math.cos(2.0 * math.pi * u_norm)
                    half_dx = 0.5 * wall * math.hypot(1.0, dwave_dy)

                    xl = x_left_base + wave + half_dx
                    xr = x_right_base + wave - half_dx
                    if xr > xl + 0.4:
                        left_curve.append((xl, yy))
                        right_curve.append((xr, yy))

                if len(left_curve) >= 3:
                    poly = left_curve + list(reversed(right_curve))
                    void_surfs.append((2, _make_polygon_surface(poly)))

            if void_surfs:
                x_clip_min = -10.0 if open_sides else wall
                x_clip_w = (width + 20.0) if open_sides else (width - 2.0 * wall)
                clip_rect = gmsh.model.occ.addRectangle(x_clip_min, y_min, 0.0, x_clip_w, core_h)
                clipped_voids, _ = gmsh.model.occ.intersect(
                    void_surfs, [(2, clip_rect)], removeObject=True, removeTool=True
                )
                if clipped_voids:
                    gmsh.model.occ.cut([(2, outer_surf)], clipped_voids, removeObject=True, removeTool=True)

        gmsh.model.occ.synchronize()
        gmsh.model.mesh.generate(2)

        node_tags, node_coords, _ = gmsh.model.mesh.getNodes()
        elem_types, _, elem_node_tags = gmsh.model.mesh.getElements(dim=2)

        tri_tags = None
        for etype, enodes in zip(elem_types, elem_node_tags):
            if etype == 2:
                tri_tags = np.asarray(enodes, dtype=np.int64).reshape(-1, 3)
                break

        if tri_tags is None or len(tri_tags) == 0:
            raise RuntimeError("gmsh failed to generate 2D triangular elements.")

        coords_all = np.asarray(node_coords, dtype=np.float64).reshape(-1, 3)[:, :2]
        tag_to_row = {int(tag): idx for idx, tag in enumerate(node_tags)}

        used_tags = np.unique(tri_tags)
        compact_map = {int(tag): i for i, tag in enumerate(used_tags)}

        p = np.zeros((2, len(used_tags)), dtype=np.float64)
        for i, tag in enumerate(used_tags):
            xy = coords_all[tag_to_row[int(tag)]]
            p[0, i] = xy[0]
            p[1, i] = xy[1]

        t = np.vectorize(compact_map.get)(tri_tags).T.astype(np.int64)
        return p, t
    finally:
        gmsh.finalize()


def _solve_single_load_case(
    K,
    basis: Basis,
    fbasis_top: FacetBasis,
    dirichlet_dofs: np.ndarray,
    p: np.ndarray,
    width: float,
    height: float,
    depth: float,
    E: float,
    nu: float,
    mu: float,
    sigma_y: float,
    center_x: float,
    lc_cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """Solve one load case on the pre-assembled 2D plane stress stiffness matrix."""
    fx_N = float(lc_cfg.get("fx_N", 0.0))
    fy_N = float(lc_cfg.get("fy_N", -abs(float(lc_cfg.get("force_N", 11.2)))))
    load_mag = math.hypot(fx_N, fy_N)

    traction_x = fx_N / (width * depth)
    traction_y = fy_N / (width * depth)

    @LinearForm
    def top_load(v, w):
        return traction_x * v[0] + traction_y * v[1]

    f = asm(top_load, fbasis_top)
    u = solve(*condense(K, f, D=dirichlet_dofs))

    # Vertex displacements
    ux_nodes = u[basis.nodal_dofs[0]]
    uy_nodes = u[basis.nodal_dofs[1]]
    disp_nodes = np.column_stack([ux_nodes, uy_nodes])
    disp_mag = np.hypot(ux_nodes, uy_nodes)
    max_deflection = float(np.max(disp_mag))
    max_vert_comp = float(np.max(-uy_nodes))
    max_lat_bulge = float(np.max(np.abs(ux_nodes)))

    # Element-averaged Von Mises stress & equivalent strain
    u_grad = basis.interpolate(u).grad
    exx = u_grad[0, 0]
    eyy = u_grad[1, 1]
    gxy = u_grad[0, 1] + u_grad[1, 0]

    c_ps = E / (1.0 - nu * nu)
    sxx = c_ps * (exx + nu * eyy)
    syy = c_ps * (eyy + nu * exx)
    txy = mu * gxy

    vm_qp = np.sqrt(np.maximum(0.0, sxx * sxx - sxx * syy + syy * syy + 3.0 * txy * txy))
    vm_elem = np.mean(vm_qp, axis=1)

    eq_strain_qp = np.sqrt(np.maximum(0.0, (2.0 / 3.0) * (exx * exx + eyy * eyy + 0.5 * gxy * gxy)))
    strain_elem_pct = np.mean(eq_strain_qp, axis=1) * 100.0

    max_vm = float(np.max(vm_elem))
    max_strain_pct = float(np.max(strain_elem_pct))
    safety_factor = float(sigma_y / max_vm) if max_vm > 1e-12 else 999.0
    comp_pct = (max_vert_comp / height) * 100.0

    sf_accent = "emerald" if safety_factor >= 2.0 else ("amber" if safety_factor >= 1.2 else "red")
    def_accent = "amber" if comp_pct < 25.0 else "red"

    kpis = [
        {"label": "Max Deflection", "value": f"{max_deflection:.2f}", "unit": f"mm ({comp_pct:.0f}%)", "accent": def_accent},
        {"label": "Max Von Mises", "value": f"{max_vm:.2f}", "unit": "MPa", "accent": "cyan"},
        {"label": "Safety Factor", "value": f"{safety_factor:.1f}", "unit": "x", "accent": sf_accent},
        {"label": "Peak Strain / Bulge", "value": f"{max_strain_pct:.1f}%", "unit": f"±{max_lat_bulge:.2f} mm", "accent": "amber" if max_strain_pct <= 15.0 else "red"},
    ]

    supports = [
        {"x": round(center_x, 2), "y": 0.0, "type": "fixed_xy"},
        {"x": round(width * 0.15, 2), "y": 0.0, "type": "roller_y"},
        {"x": round(width * 0.85, 2), "y": 0.0, "type": "roller_y"},
    ]
    load_label = lc_cfg.get("arrow_label") or f"F = {load_mag:.1f} N"
    loads = [
        {
            "x": round(width * 0.5, 2),
            "y": round(height, 2),
            "fx": round(fx_N, 2),
            "fy": round(fy_N, 2),
            "label": load_label,
        }
    ]

    return {
        "id": lc_cfg.get("id", "default"),
        "label": lc_cfg.get("label", f"{load_mag:g} N"),
        "subtitle": lc_cfg.get("subtitle", ""),
        "load_N": round(load_mag, 2),
        "kpis": kpis,
        "fields": {
            "displacement": [[round(float(disp_nodes[i, 0]), 5), round(float(disp_nodes[i, 1]), 5)] for i in range(len(disp_nodes))],
            "von_mises_MPa": [round(float(v), 4) for v in vm_elem],
            "strain_pct": [round(float(s), 3) for s in strain_elem_pct],
        },
        "annotations": {
            "supports": supports,
            "loads": loads,
        },
    }


def solve_fem_2d(config: Dict[str, Any], materials: Dict[str, Any]) -> Dict[str, Any]:
    """Run 2D plane stress FEA from a case config dictionary and return result.json payload."""
    mat_key = config["material"]
    if mat_key not in materials:
        raise KeyError(f"Material '{mat_key}' not found in materials.json.")
    mat = materials[mat_key]

    E = float(mat["E_MPa"])
    nu = float(mat["nu"])
    sigma_y = float(mat["sigma_y_MPa"])

    geom = config["geometry"]
    width = float(geom["width_mm"])
    height = float(geom["height_mm"])
    depth = float(geom["depth_mm"])

    # 1. Mesh generation via gmsh
    p, t = _build_2d_mesh(geom)

    # 2. Construct scikit-fem MeshTri
    tol = 1e-4
    mesh = MeshTri(p, t).with_boundaries(
        {
            "bottom": lambda x: x[1] <= tol,
            "top": lambda x: x[1] >= height - tol,
        }
    )

    # 3. Assemble stiffness matrix once with P2 elements
    elem = ElementVector(ElementTriP2())
    basis = Basis(mesh, elem)
    fbasis_top = FacetBasis(mesh, elem, facets="top")

    mu = E / (2.0 * (1.0 + nu))
    lam_ps = (E * nu) / (1.0 - nu * nu)
    K = asm(linear_elasticity(lam_ps, mu), basis)

    # 4. Dirichlet boundary conditions on bottom tread face
    bottom_dofs = basis.get_dofs("bottom")
    uy_bottom = bottom_dofs.nodal["u^2"]
    if "u^2" in bottom_dofs.facet:
        uy_bottom = np.union1d(uy_bottom, bottom_dofs.facet["u^2"])

    bottom_vertex_indices = np.where(p[1, :] <= tol)[0]
    if len(bottom_vertex_indices) == 0:
        raise RuntimeError("No vertices found on bottom boundary (y = 0).")
    center_idx = bottom_vertex_indices[np.argmin(np.abs(p[0, bottom_vertex_indices] - width * 0.5))]
    ux_center = np.array([basis.nodal_dofs[0, center_idx]], dtype=np.int64)
    dirichlet_dofs = np.union1d(uy_bottom, ux_center)
    center_x = float(p[0, center_idx])

    # 5. Solve all configured load cases (or fallback to single `load`)
    lc_configs = config.get("load_cases")
    if not lc_configs:
        lc_configs = [
            {
                "id": "static",
                "label": f"Static ({config['load']['force_N']:g} N)",
                "force_N": config["load"]["force_N"],
            }
        ]

    solved_cases = [
        _solve_single_load_case(
            K, basis, fbasis_top, dirichlet_dofs, p,
            width, height, depth, E, nu, mu, sigma_y, center_x, lc_cfg
        )
        for lc_cfg in lc_configs
    ]
    primary = solved_cases[0]

    nodes_list = [[round(float(p[0, i]), 4), round(float(p[1, i]), 4)] for i in range(p.shape[1])]
    elems_list = [[int(t[0, j]), int(t[1, j]), int(t[2, j])] for j in range(t.shape[1])]

    assumptions = config.get(
        "assumptions",
        [
            "Linear elastic isotropic material model (small-strain approximation; note >15% strain enters hyperelastic regime).",
            f"2D plane stress with uniform extrusion depth t = {depth:g} mm.",
            "Bottom tread fixed in Y; rigid body X-motion constrained at bottom center.",
        ],
    )

    return {
        "meta": {
            "id": config["id"],
            "title": config["title"],
            "subtitle": config.get("subtitle", ""),
            "category": config.get("category", "Tires & Lattice"),
            "year": config.get("year", "2026"),
            "milestone": config.get("milestone", "CDR 2026"),
            "type": "fea_2d",
            "solver": "gmsh + scikit-fem (2D Plane Stress, P2 Triangles)",
            "material": f"{mat['name']} (E = {E:g} MPa, nu = {nu:g})",
            "sigma_y_MPa": sigma_y,
            "load_N": primary["load_N"],
            "assumptions": assumptions,
            "kpis": primary["kpis"],
        },
        "mesh": {
            "nodes": nodes_list,
            "elements": elems_list,
        },
        "fields": primary["fields"],
        "annotations": primary["annotations"],
        "load_cases": solved_cases,
    }
