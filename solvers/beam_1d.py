"""
VIPER Sim Hub — 2D Euler-Bernoulli Beam / Frame Finite Element Solver (numpy + scipy).

Features:
  - 3 DOFs per node (u, v, theta) with shared hinge_group support for real internal
    articulations (e.g. continuous bogie pivoting freely on rocker pin P_bogie)
  - Per-member material & cross-section overrides (e.g. Carbon/Alu arms + PETG wheel legs)
  - Multi-load-case solving (Flat Static 1x, Dynamic 2x Impact, Obstacle Climb Fy + Fx)
  - Exports Von Mises stress (MPa), Displacement (mm), and Bending Moment (N·m)

Units:
  - Length: mm
  - Force: N
  - Moment: N*mm (exported as N*m in bending_moment_Nm field)
  - Stress / Young's modulus: MPa (N/mm^2)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.linalg import spsolve


def _section_properties(section: Dict[str, Any]) -> Tuple[float, float, float, str]:
    """Compute cross-section (A [mm^2], I [mm^4], c [mm], description) from config."""
    stype = section["type"]
    if stype == "hollow_circle":
        od = float(section["od_mm"])
        id_ = float(section["id_mm"])
        A = (math.pi / 4.0) * (od**2 - id_**2)
        I = (math.pi / 64.0) * (od**4 - id_**4)
        c = od * 0.5
        desc = f"Hollow tube OD {od:g} / ID {id_:g} mm"
        return A, I, c, desc

    if stype == "square_profile":
        outer = float(section["outer_mm"])
        if "inner_mm" in section:
            inner = float(section["inner_mm"])
        else:
            wall = float(section["wall_mm"])
            inner = outer - 2.0 * wall
        A = outer**2 - inner**2
        I = (outer**4 - inner**4) / 12.0
        c = outer * 0.5
        desc = f"Square profile {outer:g}x{outer:g} mm (t={(outer-inner)/2:g} mm)"
        return A, I, c, desc

    if stype == "solid_rect":
        b = float(section["width_mm"])
        h = float(section["height_mm"])
        A = b * h
        I = (b * h**3) / 12.0
        c = h * 0.5
        desc = f"Solid rectangle {b:g}x{h:g} mm"
        return A, I, c, desc

    raise ValueError(f"Unsupported beam section type: '{stype}'")


def _local_beam_stiffness(E: float, A: float, I: float, L: float) -> np.ndarray:
    """Standard 6x6 2D Euler-Bernoulli beam stiffness matrix in local coordinates."""
    ea_l = E * A / L
    ei_l3 = E * I / (L**3)
    ei_l2 = E * I / (L**2)
    ei_l = E * I / L

    return np.array(
        [
            [ea_l, 0.0, 0.0, -ea_l, 0.0, 0.0],
            [0.0, 12.0 * ei_l3, 6.0 * ei_l2, 0.0, -12.0 * ei_l3, 6.0 * ei_l2],
            [0.0, 6.0 * ei_l2, 4.0 * ei_l, 0.0, -6.0 * ei_l2, 2.0 * ei_l],
            [-ea_l, 0.0, 0.0, ea_l, 0.0, 0.0],
            [0.0, -12.0 * ei_l3, -6.0 * ei_l2, 0.0, 12.0 * ei_l3, -6.0 * ei_l2],
            [0.0, 6.0 * ei_l2, 2.0 * ei_l, 0.0, -6.0 * ei_l2, 4.0 * ei_l],
        ],
        dtype=np.float64,
    )


def _rotation_matrix(c: float, s: float) -> np.ndarray:
    """6x6 coordinate transformation matrix T (local = T @ global)."""
    R = np.array(
        [
            [c, s, 0.0],
            [-s, c, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    T = np.zeros((6, 6), dtype=np.float64)
    T[:3, :3] = R
    T[3:, 3:] = R
    return T


def _solve_beam_load_case(
    K_csc,
    n_dofs: int,
    n_nodes: int,
    coords: np.ndarray,
    key_node_index: Dict[str, int],
    elem_cache: List[Tuple[Any, ...]],
    hinge_annotations: List[Dict[str, Any]],
    node_label_annotations: List[Dict[str, Any]],
    lc_cfg: Dict[str, Any],
    default_supports: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Solve a single load/support configuration on the assembled beam frame."""
    F = np.zeros(n_dofs, dtype=np.float64)
    peak_load = 0.0
    load_annotations = []

    for ld in lc_cfg["loads"]:
        n_idx = key_node_index[ld["node"]]
        fx = float(ld.get("fx_N", 0.0))
        fy = float(ld.get("fy_N", 0.0))
        mz = float(ld.get("mz_Nmm", 0.0))
        F[3 * n_idx] += fx
        F[3 * n_idx + 1] += fy
        F[3 * n_idx + 2] += mz
        mag = math.hypot(fx, fy)
        peak_load = max(peak_load, mag)

        load_annotations.append(
            {
                "x": round(float(coords[n_idx, 0]), 2),
                "y": round(float(coords[n_idx, 1]), 2),
                "fx": round(fx, 2),
                "fy": round(fy, 2),
                "label": ld.get("label", f"{ld['node']}: {mag:g} N"),
            }
        )

    supports_cfg = lc_cfg.get("supports", default_supports)
    fixed_dofs = set()
    support_annotations = []

    for sup in supports_cfg:
        n_idx = key_node_index[sup["node"]]
        stype = sup["type"]
        if stype == "fixed":
            fixed_dofs.update([3 * n_idx, 3 * n_idx + 1, 3 * n_idx + 2])
            ann_type = "fixed_xy"
        elif stype == "pinned":
            fixed_dofs.update([3 * n_idx, 3 * n_idx + 1])
            ann_type = "fixed_xy"
        elif stype == "roller_y":
            fixed_dofs.add(3 * n_idx + 1)
            ann_type = "roller_y"
        elif stype == "roller_x":
            fixed_dofs.add(3 * n_idx)
            ann_type = "roller_x"
        else:
            raise ValueError(f"Unsupported support type: '{stype}'")

        support_annotations.append(
            {
                "x": round(float(coords[n_idx, 0]), 2),
                "y": round(float(coords[n_idx, 1]), 2),
                "type": ann_type,
            }
        )

    free_dofs = np.array([d for d in range(n_dofs) if d not in fixed_dofs], dtype=np.int64)
    K_ff = K_csc[free_dofs, :][:, free_dofs]
    F_f = F[free_dofs]

    u_free = spsolve(K_ff, F_f)
    if np.any(np.isnan(u_free)) or np.any(np.isinf(u_free)):
        raise RuntimeError(f"Beam stiffness matrix is singular for load case '{lc_cfg.get('id', 'default')}'.")

    u_full = np.zeros(n_dofs, dtype=np.float64)
    u_full[free_dofs] = u_free

    disp_nodes = np.zeros((n_nodes, 2), dtype=np.float64)
    for i in range(n_nodes):
        disp_nodes[i, 0] = u_full[3 * i]
        disp_nodes[i, 1] = u_full[3 * i + 1]

    disp_mag = np.hypot(disp_nodes[:, 0], disp_nodes[:, 1])
    max_deflection = float(np.max(disp_mag))

    vm_elements = []
    moment_nm_elements = []
    min_safety_factor = 999.0

    for k_loc, T, dofs, _L, A, I, c_dist, sigma_y_elem in elem_cache:
        u_elem_loc = T @ u_full[dofs]
        f_loc = k_loc @ u_elem_loc
        # f_loc = [N1, V1, M1, N2, V2, M2]
        axial = 0.5 * (abs(f_loc[0]) + abs(f_loc[3]))
        shear = 0.5 * (abs(f_loc[1]) + abs(f_loc[4]))
        moment_max_nmm = max(abs(f_loc[2]), abs(f_loc[5]))

        sigma_normal = (axial / A) + (moment_max_nmm * c_dist) / I
        tau_avg = shear / A
        vm = math.sqrt(sigma_normal**2 + 3.0 * (tau_avg**2))
        vm_elements.append(vm)
        moment_nm_elements.append(moment_max_nmm / 1000.0)

        if vm > 1e-9:
            min_safety_factor = min(min_safety_factor, sigma_y_elem / vm)

    max_vm = float(max(vm_elements)) if vm_elements else 0.0
    max_moment_nm = float(max(moment_nm_elements)) if moment_nm_elements else 0.0
    sf_accent = "emerald" if min_safety_factor >= 2.0 else ("amber" if min_safety_factor >= 1.2 else "red")

    kpis = [
        {"label": "Max Deflection", "value": f"{max_deflection:.3f}", "unit": "mm", "accent": "amber"},
        {"label": "Max Von Mises", "value": f"{max_vm:.2f}", "unit": "MPa", "accent": "cyan"},
        {"label": "Min Safety Factor", "value": f"{min_safety_factor:.1f}", "unit": "x", "accent": sf_accent},
        {"label": "Peak Moment", "value": f"{max_moment_nm:.2f}", "unit": "N·m", "accent": "red"},
    ]

    return {
        "id": lc_cfg.get("id", "default"),
        "label": lc_cfg.get("label", f"{peak_load:g} N"),
        "subtitle": lc_cfg.get("subtitle", ""),
        "load_N": round(peak_load, 2),
        "kpis": kpis,
        "fields": {
            "displacement": [[round(float(disp_nodes[i, 0]), 5), round(float(disp_nodes[i, 1]), 5)] for i in range(n_nodes)],
            "von_mises_MPa": [round(float(v), 4) for v in vm_elements],
            "bending_moment_Nm": [round(float(m), 4) for m in moment_nm_elements],
        },
        "annotations": {
            "supports": support_annotations,
            "loads": load_annotations,
            "hinges": hinge_annotations,
            "node_labels": node_label_annotations,
        },
    }


def solve_beam_1d(config: Dict[str, Any], materials: Dict[str, Any]) -> Dict[str, Any]:
    """Run 2D Euler-Bernoulli frame FEA from a case config dictionary and return result.json payload."""
    default_mat_key = config["material"]
    if default_mat_key not in materials:
        raise KeyError(f"Material '{default_mat_key}' not found in materials.json.")
    default_mat = materials[default_mat_key]

    default_A, default_I, default_c, default_sec_desc = _section_properties(config["section"])
    subdivisions = int(config.get("subdivisions", 12))

    # 1. Build discretized mesh from key structural nodes & members
    key_nodes_cfg: Dict[str, List[float]] = config["nodes"]
    members_cfg: List[Dict[str, Any]] = config["members"]

    nodes_xy: List[List[float]] = []
    key_node_index: Dict[str, int] = {}
    node_label_annotations: List[Dict[str, Any]] = []

    for name, xy in key_nodes_cfg.items():
        key_node_index[name] = len(nodes_xy)
        nodes_xy.append([float(xy[0]), float(xy[1])])
        node_label_annotations.append({"x": float(xy[0]), "y": float(xy[1]), "label": name})

    elements: List[Tuple[int, int]] = []
    elem_dofs: List[List[int]] = []
    elem_props: List[Tuple[float, float, float, float, float]] = []  # (E, A, I, c, sigma_y)
    elem_groups: List[str] = []

    # First reserve 3 DOFs per key node; internal nodes & hinge rotation DOFs allocated dynamically
    next_dof = 3 * len(nodes_xy)
    node_dof_map: Dict[int, List[int]] = {
        idx: [3 * idx, 3 * idx + 1, 3 * idx + 2] for idx in range(len(nodes_xy))
    }
    # Shared hinge rotation DOFs keyed by (node_idx, hinge_group_name)
    hinge_group_dofs: Dict[Tuple[int, str], int] = {}
    hinge_node_set = set()

    for member in members_cfg:
        n_start_idx = key_node_index[member["start"]]
        n_end_idx = key_node_index[member["end"]]

        # Member-specific material/section overrides
        m_mat_key = member.get("material", default_mat_key)
        m_mat = materials[m_mat_key]
        m_E = float(m_mat["E_MPa"])
        m_sigma_y = float(m_mat["sigma_y_MPa"])
        if "section" in member:
            m_A, m_I, m_c, _ = _section_properties(member["section"])
        else:
            m_A, m_I, m_c = default_A, default_I, default_c

        m_group = str(member.get("group", "arm"))
        m_subs = int(member.get("subdivisions", subdivisions))

        p0 = np.array(nodes_xy[n_start_idx], dtype=np.float64)
        p1 = np.array(nodes_xy[n_end_idx], dtype=np.float64)

        seg_nodes = [n_start_idx]
        for k in range(1, m_subs):
            alpha = k / m_subs
            pt = (1.0 - alpha) * p0 + alpha * p1
            new_idx = len(nodes_xy)
            seg_nodes.append(new_idx)
            nodes_xy.append([float(pt[0]), float(pt[1])])
            node_dof_map[new_idx] = [next_dof, next_dof + 1, next_dof + 2]
            next_dof += 3
        seg_nodes.append(n_end_idx)

        # Optional hinge DOFs at start/end
        start_theta_dof = None
        if "hinge_start_group" in member:
            key = (n_start_idx, str(member["hinge_start_group"]))
            if key not in hinge_group_dofs:
                hinge_group_dofs[key] = next_dof
                next_dof += 1
            start_theta_dof = hinge_group_dofs[key]
            hinge_node_set.add(n_start_idx)
        elif bool(member.get("hinge_start", False)):
            start_theta_dof = next_dof
            next_dof += 1
            hinge_node_set.add(n_start_idx)

        end_theta_dof = None
        if "hinge_end_group" in member:
            key = (n_end_idx, str(member["hinge_end_group"]))
            if key not in hinge_group_dofs:
                hinge_group_dofs[key] = next_dof
                next_dof += 1
            end_theta_dof = hinge_group_dofs[key]
            hinge_node_set.add(n_end_idx)
        elif bool(member.get("hinge_end", False)):
            end_theta_dof = next_dof
            next_dof += 1
            hinge_node_set.add(n_end_idx)

        for k in range(m_subs):
            ni = seg_nodes[k]
            nj = seg_nodes[k + 1]
            elements.append((ni, nj))
            elem_props.append((m_E, m_A, m_I, m_c, m_sigma_y))
            elem_groups.append(m_group)

            di = list(node_dof_map[ni])
            dj = list(node_dof_map[nj])
            if k == 0 and start_theta_dof is not None:
                di[2] = start_theta_dof
            if k == m_subs - 1 and end_theta_dof is not None:
                dj[2] = end_theta_dof
            elem_dofs.append(di + dj)

    n_nodes = len(nodes_xy)
    n_dofs = next_dof
    coords = np.array(nodes_xy, dtype=np.float64)

    hinge_annotations = [
        {"x": round(float(coords[idx, 0]), 2), "y": round(float(coords[idx, 1]), 2)}
        for idx in sorted(hinge_node_set)
    ]

    # 2. Assemble global stiffness matrix K once
    K = lil_matrix((n_dofs, n_dofs), dtype=np.float64)
    elem_cache = []

    for (ni, nj), dofs, (m_E, m_A, m_I, m_c, m_sy) in zip(elements, elem_dofs, elem_props):
        dx = coords[nj, 0] - coords[ni, 0]
        dy = coords[nj, 1] - coords[ni, 1]
        L = math.hypot(dx, dy)
        if L <= 1e-9:
            raise ValueError(f"Zero-length beam element between nodes {ni} and {nj}.")
        c = dx / L
        s = dy / L

        k_loc = _local_beam_stiffness(m_E, m_A, m_I, L)
        T = _rotation_matrix(c, s)
        k_glob = T.T @ k_loc @ T

        for a in range(6):
            da = dofs[a]
            for b in range(6):
                K[da, dofs[b]] += k_glob[a, b]

        elem_cache.append((k_loc, T, dofs, L, m_A, m_I, m_c, m_sy))

    K_csc = K.tocsc()

    # 3. Solve all configured load cases (or fallback to root loads/supports)
    default_supports = config.get("supports", [])
    lc_configs = config.get("load_cases")
    if not lc_configs:
        lc_configs = [
            {
                "id": "default",
                "label": "Nominal Load",
                "loads": config["loads"],
                "supports": default_supports,
            }
        ]

    solved_cases = [
        _solve_beam_load_case(
            K_csc, n_dofs, n_nodes, coords, key_node_index, elem_cache,
            hinge_annotations, node_label_annotations, lc_cfg, default_supports
        )
        for lc_cfg in lc_configs
    ]
    primary = solved_cases[0]

    E_def = float(default_mat["E_MPa"])
    nu_def = float(default_mat["nu"])
    sy_def = float(default_mat["sigma_y_MPa"])

    assumptions = config.get(
        "assumptions",
        [
            "2D Euler-Bernoulli beam theory (small deflections, plane sections remain plane).",
            f"Primary arms cross-section: {default_sec_desc} (A = {default_A:.1f} mm^2, I = {default_I:.1f} mm^4).",
            "Combined axial + outer-fiber bending + shear Von Mises equivalent stress.",
        ],
    )

    return {
        "meta": {
            "id": config["id"],
            "title": config["title"],
            "subtitle": config.get("subtitle", ""),
            "category": config.get("category", "Suspension & Frame"),
            "year": config.get("year", "2026"),
            "milestone": config.get("milestone", "CDR 2026"),
            "type": "beam_1d",
            "solver": f"Direct Stiffness 2D Euler-Bernoulli ({subdivisions} sub-elems/bar, numpy + scipy)",
            "material": f"{default_mat['name']} (E = {E_def:g} MPa, nu = {nu_def:g})",
            "sigma_y_MPa": sy_def,
            "load_N": primary["load_N"],
            "assumptions": assumptions,
            "kpis": primary["kpis"],
        },
        "mesh": {
            "nodes": [[round(float(coords[i, 0]), 3), round(float(coords[i, 1]), 3)] for i in range(n_nodes)],
            "elements": [[int(ni), int(nj)] for ni, nj in elements],
            "element_groups": elem_groups,
        },
        "fields": primary["fields"],
        "annotations": primary["annotations"],
        "load_cases": solved_cases,
    }
