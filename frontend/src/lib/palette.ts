/**
 * Палітра для місць, де кольори задаються в JS (графіки Recharts, інлайн-стилі).
 * Значення ink / fog / gold збігаються з tailwind.config.js.
 */
export const C = {
  ink950: "#0B0B0D",
  ink850: "#16161A",
  ink800: "#1C1C21",
  ink700: "#26262C",
  ink600: "#34343B",
  ink500: "#3A3A42",
  ink400: "#5B5B63",
  fog100: "#EDEDEF",
  fog300: "#C4C4CA",
  fog400: "#9A9AA3",
  fog500: "#74747D",
  gold300: "#F1C77E",
  gold400: "#E7B15C",
  blue: "#7DA2D6",
  blueDeep: "#5B7BA8",
  rose: "#CF7F92",
  violet: "#7B5EA7",
  slate: "#7F8C8D",
} as const;

/** Колір з прозорістю: alpha(C.gold400, 0.5) → "rgba(231,177,92,0.5)". */
export function alpha(hex: string, a: number) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}
