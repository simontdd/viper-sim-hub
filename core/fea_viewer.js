/**
 * VIPER Sim Hub — Interactive Generic SVG FEA Viewer Engine.
 *
 * Supports:
 *  - 2D triangular FEA meshes (`fea_2d`) & 1D Euler-Bernoulli beam frames (`beam_1d`)
 *  - Multiple scalar fields: Von Mises (MPa), Displacement (mm), Bending Moment (N·m), Eq. Strain (%)
 *  - Theme-aware vector typography & annotations (studio / light / viper)
 *  - Real internal pin hinge markers, node labels, and calibrated colorbar
 *  - Interactive element hover probe callback
 */

const SVG_NS = "http://www.w3.org/2000/svg";

const COLOR_STOPS = [
  { t: 0.0,  rgb: [29, 78, 216] },   // Cobalt Blue
  { t: 0.25, rgb: [6, 182, 212] },   // Cyan
  { t: 0.50, rgb: [16, 185, 129] },  // Emerald
  { t: 0.75, rgb: [245, 158, 11] },  // Amber
  { t: 1.0,  rgb: [239, 68, 68] },   // Red
];

const SVG_THEMES = {
  studio: {
    title: "#F8FAFC",
    sub: "#94A3B8",
    accent: "#3B82F6",
    tick: "#CBD5E1",
    axis: "#64748B",
    ghostFill: "rgba(148, 163, 184, 0.10)",
    ghostStroke: "rgba(148, 163, 184, 0.30)",
    wire: "rgba(11, 15, 23, 0.55)",
    supportFill: "rgba(16, 185, 129, 0.20)",
    supportStroke: "#10B981",
    loadColor: "#EF4444",
    loadLabel: "#FCA5A5",
    pinFill: "#0B0F17",
    pinStroke: "#F59E0B",
    nodeBg: "rgba(17, 22, 34, 0.85)",
    nodeBorder: "#334155",
    nodeText: "#E2E8F0",
    cbBorder: "#243044",
  },
  light: {
    title: "#0F172A",
    sub: "#475569",
    accent: "#0284C7",
    tick: "#334155",
    axis: "#64748B",
    ghostFill: "rgba(100, 116, 139, 0.08)",
    ghostStroke: "rgba(100, 116, 139, 0.42)",
    wire: "rgba(15, 23, 42, 0.38)",
    supportFill: "rgba(5, 150, 105, 0.16)",
    supportStroke: "#059669",
    loadColor: "#DC2626",
    loadLabel: "#B91C1C",
    pinFill: "#FFFFFF",
    pinStroke: "#D97706",
    nodeBg: "rgba(255, 255, 255, 0.92)",
    nodeBorder: "#CBD5E1",
    nodeText: "#0F172A",
    cbBorder: "#CBD5E1",
  },
  viper: {
    title: "#FFFFFF",
    sub: "#94A3B8",
    accent: "#00E58B",
    tick: "#E2E8F0",
    axis: "#64748B",
    ghostFill: "rgba(148, 163, 184, 0.10)",
    ghostStroke: "rgba(148, 163, 184, 0.32)",
    wire: "rgba(7, 23, 47, 0.58)",
    supportFill: "rgba(0, 229, 139, 0.20)",
    supportStroke: "#00E58B",
    loadColor: "#EF4444",
    loadLabel: "#FCA5A5",
    pinFill: "#07172F",
    pinStroke: "#F59E0B",
    nodeBg: "rgba(14, 34, 61, 0.90)",
    nodeBorder: "#1E3A5F",
    nodeText: "#E2E8F0",
    cbBorder: "#1E3A5F",
  },
};

const FIELD_META = {
  von_mises_MPa:     { label: "Von Mises Stress",       unit: "MPa" },
  displacement_mm:   { label: "Displacement Magnitude", unit: "mm"  },
  bending_moment_Nm: { label: "Bending Moment",         unit: "N·m" },
  strain_pct:        { label: "Equivalent Strain",      unit: "%"   },
};

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function sampleColor(tNorm) {
  const t = Math.max(0, Math.min(1, tNorm));
  for (let i = 0; i < COLOR_STOPS.length - 1; i++) {
    const s0 = COLOR_STOPS[i];
    const s1 = COLOR_STOPS[i + 1];
    if (t >= s0.t && t <= s1.t) {
      const lt = (t - s0.t) / (s1.t - s0.t);
      const r = Math.round(lerp(s0.rgb[0], s1.rgb[0], lt));
      const g = Math.round(lerp(s0.rgb[1], s1.rgb[1], lt));
      const b = Math.round(lerp(s0.rgb[2], s1.rgb[2], lt));
      return `rgb(${r},${g},${b})`;
    }
  }
  const last = COLOR_STOPS[COLOR_STOPS.length - 1].rgb;
  return `rgb(${last[0]},${last[1]},${last[2]})`;
}

function el(tag, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  if (parent) parent.appendChild(node);
  return node;
}

function formatNum(val) {
  if (Math.abs(val) >= 100) return val.toFixed(1);
  if (Math.abs(val) >= 10) return val.toFixed(2);
  if (Math.abs(val) >= 1) return val.toFixed(2);
  return val.toFixed(3);
}

function niceScaleBarLength(spanMm) {
  const target = spanMm * 0.18;
  const candidates = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500];
  let best = candidates[0];
  for (const c of candidates) {
    if (c <= target * 1.35) best = c;
  }
  return best;
}

/**
 * Render an FEA case + active load case into an SVG element.
 *
 * @param {SVGSVGElement} svgEl
 * @param {object} data         Full result.json
 * @param {object} activeLC     Active load case object (fields, annotations, label, subtitle)
 * @param {object} options      { scale, field, showGhost, showWireframe, showAnnotations, showNodeLabels, theme, onHover }
 */
export function renderFeaResult(svgEl, data, activeLC, options) {
  const W = 1040;
  const H = 640;
  svgEl.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl.innerHTML = "";

  const {
    scale = 1.0,
    field = "von_mises_MPa",
    showGhost = true,
    showWireframe = false,
    showAnnotations = true,
    showNodeLabels = true,
    theme = "studio",
    onHover = null,
  } = options;

  const pal = SVG_THEMES[theme] || SVG_THEMES.studio;
  const nodes = data.mesh.nodes;
  const elements = data.mesh.elements;
  const elemGroups = data.mesh.element_groups || null;
  const fields = activeLC.fields;
  const annotations = activeLC.annotations || data.annotations || {};
  const disp = fields.displacement;
  const vm = fields.von_mises_MPa;
  const momentNm = fields.bending_moment_Nm || null;
  const strainPct = fields.strain_pct || null;
  const is2D = data.meta.type === "fea_2d";
  const sigmaY = data.meta.sigma_y_MPa || null;

  const dispMag = disp.map(([ux, uy]) => Math.hypot(ux, uy));

  // Select scalar field per element
  let activeField = field;
  let elemValues;
  if (field === "displacement_mm") {
    elemValues = elements.map((conn) => {
      let s = 0;
      for (const idx of conn) s += dispMag[idx];
      return s / conn.length;
    });
  } else if (field === "bending_moment_Nm" && momentNm) {
    elemValues = momentNm;
  } else if (field === "strain_pct" && strainPct) {
    elemValues = strainPct;
  } else {
    activeField = "von_mises_MPa";
    elemValues = vm;
  }

  const fMeta = FIELD_META[activeField] || FIELD_META.von_mises_MPa;

  let minVal = Infinity;
  let maxVal = -Infinity;
  for (const v of elemValues) {
    if (v < minVal) minVal = v;
    if (v > maxVal) maxVal = v;
  }
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) {
    minVal = 0;
    maxVal = 1;
  }
  const valSpan = maxVal - minVal > 1e-12 ? maxVal - minVal : 1.0;

  // Deformed coordinates
  const defNodes = nodes.map(([x, y], i) => [
    x + disp[i][0] * scale,
    y + disp[i][1] * scale,
  ]);

  // Combined bounding box
  let xMin = Infinity, xMax = -Infinity, yMin = Infinity, yMax = -Infinity;
  for (let i = 0; i < nodes.length; i++) {
    const [x0, y0] = nodes[i];
    const [x1, y1] = defNodes[i];
    xMin = Math.min(xMin, x0, x1);
    xMax = Math.max(xMax, x0, x1);
    yMin = Math.min(yMin, y0, y1);
    yMax = Math.max(yMax, y0, y1);
  }

  const modelW = Math.max(xMax - xMin, 1e-3);
  const modelH = Math.max(yMax - yMin, 1e-3);

  const padLeft = 78;
  const padRight = 195;
  const padTop = 98;
  const padBottom = 92;
  const plotW = W - padLeft - padRight;
  const plotH = H - padTop - padBottom;

  const pxPerMm = Math.min(plotW / modelW, plotH / modelH);
  const cxModel = 0.5 * (xMin + xMax);
  const cyModel = 0.5 * (yMin + yMax);
  const cxSvg = padLeft + plotW * 0.5;
  const cySvg = padTop + plotH * 0.5;

  const toSvg = (x, y) => [
    cxSvg + (x - cxModel) * pxPerMm,
    cySvg - (y - cyModel) * pxPerMm,
  ];

  // Defs
  const defs = el("defs", {}, svgEl);
  const grad = el("linearGradient", { id: "fea-colorbar-grad", x1: "0", y1: "1", x2: "0", y2: "0" }, defs);
  for (const s of COLOR_STOPS) {
    el("stop", {
      offset: `${(s.t * 100).toFixed(0)}%`,
      "stop-color": `rgb(${s.rgb[0]},${s.rgb[1]},${s.rgb[2]})`,
    }, grad);
  }

  // Camera group (supports pan/zoom on geometry while HUD stays crisp)
  const sceneG = el("g", { id: "layer-scene" }, svgEl);

  // 1. Undeformed Ghost Layer
  if (showGhost) {
    const ghostG = el("g", { id: "layer-ghost" }, sceneG);
    if (is2D) {
      for (const [i0, i1, i2] of elements) {
        const [x0, y0] = toSvg(nodes[i0][0], nodes[i0][1]);
        const [x1, y1] = toSvg(nodes[i1][0], nodes[i1][1]);
        const [x2, y2] = toSvg(nodes[i2][0], nodes[i2][1]);
        el("polygon", {
          points: `${x0.toFixed(1)},${y0.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`,
          fill: pal.ghostFill,
          stroke: pal.ghostStroke,
          "stroke-width": "0.45",
        }, ghostG);
      }
    } else {
      for (const [i0, i1] of elements) {
        const [x0, y0] = toSvg(nodes[i0][0], nodes[i0][1]);
        const [x1, y1] = toSvg(nodes[i1][0], nodes[i1][1]);
        el("line", {
          x1: x0.toFixed(1),
          y1: y0.toFixed(1),
          x2: x1.toFixed(1),
          y2: y1.toFixed(1),
          stroke: pal.ghostStroke,
          "stroke-width": "3.5",
          "stroke-dasharray": "6 5",
          "stroke-linecap": "round",
        }, ghostG);
      }
    }
  }

  // 2. Deformed FEA Mesh Layer (with hover probe data)
  const meshG = el("g", { id: "layer-mesh" }, sceneG);
  const attachHover = (node, eIdx, conn) => {
    if (!onHover) return;
    node.style.cursor = "crosshair";
    node.addEventListener("mouseenter", () => {
      node.setAttribute("data-hovered", "true");
      node.setAttribute("opacity", "0.82");
      let cx = 0, cy = 0, dAvg = 0;
      for (const idx of conn) {
        cx += nodes[idx][0];
        cy += nodes[idx][1];
        dAvg += dispMag[idx];
      }
      cx /= conn.length;
      cy /= conn.length;
      dAvg /= conn.length;
      const vmVal = vm[eIdx];
      onHover({
        elemIndex: eIdx,
        x: cx,
        y: cy,
        vm: vmVal,
        disp: dAvg,
        momentNm: momentNm ? momentNm[eIdx] : null,
        strainPct: strainPct ? strainPct[eIdx] : null,
        sf: sigmaY && vmVal > 1e-6 ? sigmaY / vmVal : null,
      });
    });
    node.addEventListener("mouseleave", () => {
      node.removeAttribute("data-hovered");
      node.removeAttribute("opacity");
      onHover(null);
    });
  };

  if (is2D) {
    for (let eIdx = 0; eIdx < elements.length; eIdx++) {
      const conn = elements[eIdx];
      const [i0, i1, i2] = conn;
      const [x0, y0] = toSvg(defNodes[i0][0], defNodes[i0][1]);
      const [x1, y1] = toSvg(defNodes[i1][0], defNodes[i1][1]);
      const [x2, y2] = toSvg(defNodes[i2][0], defNodes[i2][1]);
      const color = sampleColor((elemValues[eIdx] - minVal) / valSpan);

      const poly = el("polygon", {
        points: `${x0.toFixed(1)},${y0.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`,
        fill: color,
        stroke: showWireframe ? pal.wire : color,
        "stroke-width": showWireframe ? "0.65" : "0.45",
        "stroke-linejoin": "round",
      }, meshG);
      attachHover(poly, eIdx, conn);
    }
  } else {
    for (let eIdx = 0; eIdx < elements.length; eIdx++) {
      const conn = elements[eIdx];
      const [i0, i1] = conn;
      const [x0, y0] = toSvg(defNodes[i0][0], defNodes[i0][1]);
      const [x1, y1] = toSvg(defNodes[i1][0], defNodes[i1][1]);
      const color = sampleColor((elemValues[eIdx] - minVal) / valSpan);
      const grp = elemGroups ? elemGroups[eIdx] : "arm";
      const sw = grp === "servo" ? 13 : grp === "leg" ? 10 : 11;

      const seg = el("line", {
        x1: x0.toFixed(1),
        y1: y0.toFixed(1),
        x2: x1.toFixed(1),
        y2: y1.toFixed(1),
        stroke: color,
        "stroke-width": String(sw),
        "stroke-linecap": "round",
      }, meshG);
      attachHover(seg, eIdx, conn);
    }

    if (showWireframe) {
      for (let i = 0; i < defNodes.length; i++) {
        const [x, y] = toSvg(defNodes[i][0], defNodes[i][1]);
        el("circle", {
          cx: x.toFixed(1),
          cy: y.toFixed(1),
          r: "2.3",
          fill: pal.pinFill,
          stroke: pal.title,
          "stroke-width": "1",
        }, meshG);
      }
    }
  }

  // 3. Annotations: Supports, Internal Hinges, Node Labels, Loads
  if (showAnnotations) {
    const annG = el("g", { id: "layer-annotations" }, sceneG);

    // Supports
    for (const sup of annotations.supports || []) {
      const [sx, sy] = toSvg(sup.x, sup.y);
      const triSize = 10;

      el("polygon", {
        points: `${sx},${sy} ${sx - triSize},${sy + triSize * 1.45} ${sx + triSize},${sy + triSize * 1.45}`,
        fill: pal.supportFill,
        stroke: pal.supportStroke,
        "stroke-width": "1.9",
        "stroke-linejoin": "round",
      }, annG);

      if (sup.type === "roller_y") {
        const ry = sy + triSize * 1.45 + 3.8;
        el("circle", { cx: sx - 5.5, cy: ry, r: 2.8, fill: pal.pinFill, stroke: pal.supportStroke, "stroke-width": "1.5" }, annG);
        el("circle", { cx: sx + 5.5, cy: ry, r: 2.8, fill: pal.pinFill, stroke: pal.supportStroke, "stroke-width": "1.5" }, annG);
        el("line", { x1: sx - 13, y1: ry + 4.2, x2: sx + 13, y2: ry + 4.2, stroke: pal.supportStroke, "stroke-width": "1.9" }, annG);
      } else {
        const gy = sy + triSize * 1.45;
        el("line", { x1: sx - 13, y1: gy, x2: sx + 13, y2: gy, stroke: pal.supportStroke, "stroke-width": "2" }, annG);
        for (let h = -9; h <= 9; h += 4.5) {
          el("line", { x1: sx + h, y1: gy, x2: sx + h - 3.5, y2: gy + 5.5, stroke: pal.supportStroke, "stroke-width": "1.3" }, annG);
        }
      }
    }

    // Internal Pin Hinges (e.g. P_bogie)
    if (showNodeLabels) {
      for (const h of annotations.hinges || []) {
        let bestIdx = 0, bestD = Infinity;
        for (let i = 0; i < nodes.length; i++) {
          const d = Math.hypot(nodes[i][0] - h.x, nodes[i][1] - h.y);
          if (d < bestD) { bestD = d; bestIdx = i; }
        }
        const [hx, hy] = toSvg(defNodes[bestIdx][0], defNodes[bestIdx][1]);
        el("circle", {
          cx: hx.toFixed(1),
          cy: hy.toFixed(1),
          r: "6.5",
          fill: pal.pinFill,
          stroke: pal.pinStroke,
          "stroke-width": "2.6",
        }, annG);
      }

      // Key Node Labels (for beam_1d frames)
      for (const nl of annotations.node_labels || []) {
        let bestIdx = 0, bestD = Infinity;
        for (let i = 0; i < nodes.length; i++) {
          const d = Math.hypot(nodes[i][0] - nl.x, nodes[i][1] - nl.y);
          if (d < bestD) { bestD = d; bestIdx = i; }
        }
        const [nx, ny] = toSvg(defNodes[bestIdx][0], defNodes[bestIdx][1]);
        const isBottom = nl.label.startsWith("W");
        const offY = isBottom ? 28 : -16;
        const offX = nl.label === "M2" ? -28 : (nl.label === "M1" || nl.label === "M3" ? 24 : 0);

        const lx = nx + offX;
        const ly = ny + offY;
        const tw = nl.label.length * 6.5 + 10;

        el("rect", {
          x: (lx - tw / 2).toFixed(1),
          y: (ly - 8.5).toFixed(1),
          width: tw.toFixed(1),
          height: "17",
          rx: "4",
          fill: pal.nodeBg,
          stroke: pal.nodeBorder,
          "stroke-width": "1",
        }, annG);

        const t = el("text", {
          x: lx.toFixed(1),
          y: (ly + 3.5).toFixed(1),
          fill: pal.nodeText,
          "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
          "font-size": "9.8",
          "font-weight": "700",
          "text-anchor": "middle",
        }, annG);
        t.textContent = nl.label;
      }
    }

    // Loads
    for (const ld of annotations.loads || []) {
      let bestIdx = 0, bestD = Infinity;
      for (let i = 0; i < nodes.length; i++) {
        const d = Math.hypot(nodes[i][0] - ld.x, nodes[i][1] - ld.y);
        if (d < bestD) { bestD = d; bestIdx = i; }
      }
      const [tx, ty] = toSvg(defNodes[bestIdx][0], defNodes[bestIdx][1]);

      const fMag = Math.hypot(ld.fx || 0, ld.fy || 0) || 1;
      const ux = (ld.fx || 0) / fMag;
      const uy = -(ld.fy || 0) / fMag;

      const arrowLen = 46;
      const tipX = tx - ux * 7;
      const tipY = ty - uy * 7;
      const tailX = tipX - ux * arrowLen;
      const tailY = tipY - uy * arrowLen;

      el("line", {
        x1: tailX.toFixed(1),
        y1: tailY.toFixed(1),
        x2: tipX.toFixed(1),
        y2: tipY.toFixed(1),
        stroke: pal.loadColor,
        "stroke-width": "3",
        "stroke-linecap": "round",
      }, annG);

      const headLen = 11, headW = 6;
      const perpX = -uy, perpY = ux;
      const b1x = tipX - ux * headLen + perpX * headW;
      const b1y = tipY - uy * headLen + perpY * headW;
      const b2x = tipX - ux * headLen - perpX * headW;
      const b2y = tipY - uy * headLen - perpY * headW;

      el("polygon", {
        points: `${tipX.toFixed(1)},${tipY.toFixed(1)} ${b1x.toFixed(1)},${b1y.toFixed(1)} ${b2x.toFixed(1)},${b2y.toFixed(1)}`,
        fill: pal.loadColor,
      }, annG);

      if (ld.label) {
        const lx = tailX - ux * 16;
        const ly = tailY - uy * 14;
        const txt = el("text", {
          x: lx.toFixed(1),
          y: ly.toFixed(1),
          fill: pal.loadLabel,
          "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
          "font-size": "11.5",
          "font-weight": "700",
          "text-anchor": "middle",
          "dominant-baseline": "middle",
        }, annG);
        txt.textContent = ld.label;
      }
    }
  }

  // 4. Fixed HUD Layer (Header, Scale Bar, Colorbar — stays crisp during pan/zoom)
  const hudG = el("g", { id: "layer-hud" }, svgEl);

  // Accent slash + Title
  el("polygon", {
    points: "26,38 31,38 37,20 32,20",
    fill: pal.accent,
  }, hudG);

  const titleText = el("text", {
    x: 45,
    y: 35,
    fill: pal.title,
    "font-family": "Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
    "font-size": "17.5",
    "font-weight": "800",
  }, hudG);
  titleText.textContent = data.meta.title;

  const subText = el("text", {
    x: 45,
    y: 55,
    fill: pal.sub,
    "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
    "font-size": "11",
    "font-weight": "500",
  }, hudG);
  const lcLabel = activeLC.label ? `${activeLC.label}` : `${data.meta.load_N} N`;
  subText.textContent = `${lcLabel}  ·  ${data.meta.material}  ·  Scale ${scale.toFixed(1)}×`;

  // Scale Bar (bottom-left)
  const barMm = niceScaleBarLength(modelW);
  const barPx = barMm * pxPerMm;
  const sbX = 32;
  const sbY = H - 30;
  el("line", { x1: sbX, y1: sbY, x2: sbX + barPx, y2: sbY, stroke: pal.axis, "stroke-width": "2" }, hudG);
  el("line", { x1: sbX, y1: sbY - 5, x2: sbX, y2: sbY + 5, stroke: pal.axis, "stroke-width": "2" }, hudG);
  el("line", { x1: sbX + barPx, y1: sbY - 5, x2: sbX + barPx, y2: sbY + 5, stroke: pal.axis, "stroke-width": "2" }, hudG);
  const sbLabel = el("text", {
    x: sbX + barPx * 0.5,
    y: sbY - 10,
    fill: pal.sub,
    "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
    "font-size": "11",
    "text-anchor": "middle",
  }, hudG);
  sbLabel.textContent = `${barMm} mm`;

  // Colorbar (right side)
  const cbX = W - 134;
  const cbY = 132;
  const cbW = 18;
  const cbH = 370;

  const cbTitle = el("text", {
    x: cbX + cbW * 0.5,
    y: cbY - 26,
    fill: pal.title,
    "font-family": "Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
    "font-size": "11.5",
    "font-weight": "700",
    "text-anchor": "middle",
  }, hudG);
  cbTitle.textContent = fMeta.label;

  const cbUnit = el("text", {
    x: cbX + cbW * 0.5,
    y: cbY - 10,
    fill: pal.accent,
    "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
    "font-size": "11",
    "font-weight": "700",
    "text-anchor": "middle",
  }, hudG);
  cbUnit.textContent = `[${fMeta.unit}]`;

  el("rect", {
    x: cbX,
    y: cbY,
    width: cbW,
    height: cbH,
    rx: "4",
    fill: "url(#fea-colorbar-grad)",
    stroke: pal.cbBorder,
    "stroke-width": "1.2",
  }, hudG);

  const ticks = 5;
  for (let i = 0; i < ticks; i++) {
    const frac = i / (ticks - 1);
    const ty = cbY + frac * cbH;
    const val = maxVal - frac * (maxVal - minVal);
    el("line", { x1: cbX + cbW, y1: ty.toFixed(1), x2: cbX + cbW + 6, y2: ty.toFixed(1), stroke: pal.axis, "stroke-width": "1.2" }, hudG);
    const tLabel = el("text", {
      x: cbX + cbW + 11,
      y: (ty + 4).toFixed(1),
      fill: pal.tick,
      "font-family": "JetBrains Mono, ui-monospace, Menlo, monospace",
      "font-size": "11.5",
      "font-weight": "600",
    }, hudG);
    tLabel.textContent = formatNum(val);
  }
}
