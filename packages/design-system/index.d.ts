export type ThemeMode = "light" | "dark" | "highContrast";
export type TextDirection = "ltr" | "rtl";

export interface ColorPalette {
  surface: string;
  surfaceElevated: string;
  textPrimary: string;
  textSecondary: string;
  accentPrimary: string;
  accentOnPrimary: string;
  dangerSurface: string;
  dangerText: string;
  borderSubtle: string;
}

export interface DesignTokens {
  version: string;
  accessibility: {
    wcagLevel: string;
    minTextContrastRatio: number;
    minHighContrastTextRatio: number;
    minUiComponentContrastRatio: number;
    minTouchTargetDp: number;
    supportsDynamicType: boolean;
    supportsReducedMotion: boolean;
  };
  spacing: Record<string, number>;
  typography: Record<string, { fontSize: number; lineHeight: number; fontWeight: string }>;
  modes: Record<ThemeMode, ColorPalette>;
}

export interface ResolvedTheme {
  mode: ThemeMode;
  locale: string;
  direction: TextDirection;
  isRtl: boolean;
  reducedMotion: boolean;
  colors: ColorPalette;
  spacing: Record<string, number>;
  typography: Record<string, { fontSize: number; lineHeight: number; fontWeight: string }>;
  accessibility: DesignTokens["accessibility"];
}

export function loadTokens(): DesignTokens;
export function resolveDirection(bcp47Tag: string): TextDirection;
export function relativeLuminance(hexColor: string): number;
export function contrastRatio(foregroundHex: string, backgroundHex: string): number;
export function buildTheme(
  mode?: ThemeMode,
  bcp47Tag?: string,
  reducedMotion?: boolean
): ResolvedTheme;
