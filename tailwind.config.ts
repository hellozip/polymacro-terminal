import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "Inter", "PingFang SC", "Microsoft YaHei", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "Consolas", "monospace"],
      },
      colors: {
        terminal: {
          bg: "#070b12",
          panel: "#0d131f",
          elevated: "#121a2b",
          border: "#1d293e",
          accent: "#38bdf8",
          amber: "#f59e0b",
          up: "#10b981",
          down: "#f43f5e",
        },
      },
    },
  },
  plugins: [],
};
export default config;
