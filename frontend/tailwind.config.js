/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-body)", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "var(--font-body)", "sans-serif"],
      },
      colors: {
        bg: "var(--bg)",
        hoja: "var(--hoja)",
        surface: "var(--surface)",
        "surface-alt": "var(--surface-alt)",
        sunken: "var(--sunken)",
        sep: "var(--sep)",
        "sep-strong": "var(--sep-strong)",
        ink: "var(--text)",
        muted: "var(--muted)",
        faint: "var(--faint)",
        brand: {
          DEFAULT: "var(--brand)",
          bright: "var(--brand-bright)",
          hover: "var(--brand-hover)",
          soft: "var(--brand-soft)",
          ink: "var(--brand-ink)",
        },
        coral: "var(--coral)",
        rose: "var(--rose)",
        ok: { DEFAULT: "var(--ok)", soft: "var(--ok-soft)" },
        warn: { DEFAULT: "var(--warn)", soft: "var(--warn-soft)" },
        bad: { DEFAULT: "var(--bad)", soft: "var(--bad-soft)" },
      },
      letterSpacing: { titulo: "-0.022em" },
    },
  },
  plugins: [],
};
