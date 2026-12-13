/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0B0B0D", 900: "#111114", 850: "#16161A", 800: "#1C1C21", 700: "#26262C", 600: "#34343B" },
        fog: { 100: "#EDEDEF", 300: "#C4C4CA", 400: "#9A9AA3", 500: "#74747D" },
        gold: { 300: "#F1C77E", 400: "#E7B15C", 500: "#D79A3B", 600: "#B47D26" },
      },
      fontFamily: {
        sans: ['"Inter Variable"', "system-ui", "sans-serif"],
        display: ['"Fraunces Variable"', "Georgia", "serif"],
      },
      boxShadow: { card: "0 1px 0 rgba(255,255,255,0.04) inset, 0 12px 32px -12px rgba(0,0,0,0.6)" },
      keyframes: {
        fadeUp: { "0%": { opacity: 0, transform: "translateY(8px)" }, "100%": { opacity: 1, transform: "none" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
      },
      animation: { "fade-up": "fadeUp .45s ease-out both" },
    },
  },
  plugins: [],
};
