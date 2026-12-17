/**
 * Health Intelligence Platform Design System (Blueprint v1.6 I18N-05 / PR-18).
 * Enforces WCAG 2.2 AA contrast math, logical RTL spacing, and zero physical left/right tokens.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const RTL_LANGS = new Set(["ar", "he", "fa", "ur", "iw"]);

export function loadTokens() {
  const raw = fs.readFileSync(path.join(__dirname, "tokens.json"), "utf8");
  return JSON.parse(raw);
}

export function resolveDirection(bcp47Tag) {
  const lang = String(bcp47Tag || "en").split("-")[0].toLowerCase();
  return RTL_LANGS.has(lang) ? "rtl" : "ltr";
}

function linearizeChannel(byteVal) {
  const srgb = byteVal / 255;
  return srgb <= 0.03928 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(hexColor) {
  const normalized = String(hexColor).replace(/^#/, "");
  if (!/^[0-9a-fA-F]{6}$/.test(normalized)) {
    throw new Error(`Invalid hex color: ${hexColor}`);
  }
  const r = parseInt(normalized.slice(0, 2), 16);
  const g = parseInt(normalized.slice(2, 4), 16);
  const b = parseInt(normalized.slice(4, 6), 16);
  return (
    0.2126 * linearizeChannel(r) +
    0.7152 * linearizeChannel(g) +
    0.0722 * linearizeChannel(b)
  );
}

export function contrastRatio(foregroundHex, backgroundHex) {
  const l1 = relativeLuminance(foregroundHex);
  const l2 = relativeLuminance(backgroundHex);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

export function buildTheme(mode = "light", bcp47Tag = "en-IN", reducedMotion = false) {
  const tokens = loadTokens();
  const palette = tokens.modes[mode];
  if (!palette) {
    throw new Error(`Unknown design system mode: ${mode}`);
  }
  const direction = resolveDirection(bcp47Tag);
  return {
    mode,
    locale: bcp47Tag,
    direction,
    isRtl: direction === "rtl",
    reducedMotion: Boolean(reducedMotion),
    colors: palette,
    spacing: tokens.spacing,
    typography: tokens.typography,
    accessibility: tokens.accessibility,
  };
}
