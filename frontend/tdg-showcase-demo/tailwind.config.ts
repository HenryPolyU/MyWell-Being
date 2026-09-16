import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./data/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}"
  ],
  theme: {
    extend: {
      colors: {
        ink: "#17313f",
        mist: "#f4fbfb",
        foam: "#e9fbfb",
        tide: "#5cc6c9",
        reef: "#278f99",
        kelp: "#416f66",
        coral: "#b77668",
        depth: "#092033",
        midnight: "#071827"
      },
      boxShadow: {
        soft: "0 18px 50px rgba(13, 46, 61, 0.12)",
        glow: "0 24px 80px rgba(68, 177, 190, 0.24)"
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif"
        ]
      }
    }
  },
  plugins: []
};

export default config;
