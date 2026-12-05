/**
 * VIPER Sim Hub — Theme-Aware 3x HD PNG & Standalone SVG Exporter.
 */

const THEME_BG_COLORS = {
  studio: "#0B0F17",
  light: "#F8FAFC",
  viper: "#07172F",
};

function getThemeBg(themeName) {
  return THEME_BG_COLORS[themeName] || THEME_BG_COLORS.viper;
}

/**
 * Clone the rendered SVG and prepare it as a standalone XML string.
 * Resets any temporary interactive pan/zoom transform on #viewport-camera so
 * exports always frame the complete diagram cleanly.
 */
function buildStandaloneSvg(svgEl, transparentBg, themeName = "viper") {
  const clone = svgEl.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("xmlns:xlink", "http://www.w3.org/1999/xlink");

  const width = 1040;
  const height = 640;
  clone.setAttribute("viewBox", `0 0 ${width} ${height}`);
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));

  // Reset any interactive pan/zoom transform so exports are cleanly centered
  const scene = clone.querySelector("#layer-scene");
  if (scene) scene.removeAttribute("transform");

  // Clear hover highlight if active
  clone.querySelectorAll("[data-hovered='true']").forEach((n) => {
    n.removeAttribute("data-hovered");
    n.removeAttribute("opacity");
  });

  // Manage background rect
  const existingBg = clone.querySelector("#export-bg-rect");
  if (existingBg) existingBg.remove();

  if (!transparentBg) {
    const bgRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bgRect.setAttribute("id", "export-bg-rect");
    bgRect.setAttribute("x", "0");
    bgRect.setAttribute("y", "0");
    bgRect.setAttribute("width", String(width));
    bgRect.setAttribute("height", String(height));
    bgRect.setAttribute("fill", getThemeBg(themeName));
    clone.insertBefore(bgRect, clone.firstChild);
  }

  const serializer = new XMLSerializer();
  const xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + serializer.serializeToString(clone);
  return { xml, width, height };
}

function triggerDownload(href, filename) {
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

/**
 * Export the current SVG viewport as a standalone .svg file.
 */
export function exportSvg(svgEl, baseName, transparentBg = true, themeName = "viper") {
  const { xml } = buildStandaloneSvg(svgEl, transparentBg, themeName);
  const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const filename = `${baseName}${transparentBg ? "_transparent" : ""}.svg`;
  triggerDownload(url, filename);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}

/**
 * Export the current SVG viewport as a 3x high-resolution PNG.
 */
export function exportPng(svgEl, baseName, transparentBg = true, scale = 3, themeName = "viper") {
  return new Promise((resolve, reject) => {
    const { xml, width, height } = buildStandaloneSvg(svgEl, transparentBg, themeName);
    const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);

    const img = new Image();
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);

        const ctx = canvas.getContext("2d");
        if (!transparentBg) {
          ctx.fillStyle = getThemeBg(themeName);
          ctx.fillRect(0, 0, canvas.width, canvas.height);
        } else {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
        }

        ctx.scale(scale, scale);
        ctx.drawImage(img, 0, 0, width, height);

        const filename = `${baseName}${transparentBg ? "_transparent" : ""}_${scale}x.png`;
        triggerDownload(canvas.toDataURL("image/png"), filename);
        URL.revokeObjectURL(url);
        resolve(filename);
      } catch (err) {
        URL.revokeObjectURL(url);
        reject(err);
      }
    };

    img.onerror = (err) => {
      URL.revokeObjectURL(url);
      reject(new Error("Failed to rasterize SVG to PNG: " + err));
    };

    img.src = url;
  });
}
