import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        arena: {
          ground: "var(--bg-ground)",
          navy: "var(--bg-navy)",
          surface: "var(--surface-warm)",
          ink: "var(--ink-primary)",
          muted: "var(--ink-muted)",
          accent: "var(--accent-amber)",
          danger: "var(--status-danger)",
          success: "var(--status-success)",
          border: "var(--border-subtle)",
        },
      },
      fontFamily: {
        editorial: ["Georgia", "Cambria", "Times New Roman", "serif"],
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
