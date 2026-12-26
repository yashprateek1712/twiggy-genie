import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        twiggy: {
          50: "#fff7ed",
          100: "#ffedd5",
          500: "#fc8019",
          600: "#e66c09",
          700: "#c25305",
        },
      },
    },
  },
  plugins: [],
};

export default config;
