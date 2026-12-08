/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        tinta: "#16241c",
        hoja: { 50: "#f1f6f2", 100: "#dfeae2", 600: "#2f6b45", 700: "#245638", 800: "#1b412b" },
        arandano: { 600: "#3c3f8f", 700: "#2e3175" },
        verde: { bg: "#e3f4e8", fg: "#17663a", dot: "#22a053" },
        ambar: { bg: "#fdf1d6", fg: "#8a5a00", dot: "#e0a100" },
        rojo: { bg: "#fbe3e1", fg: "#a3241b", dot: "#d63a2f" },
      },
      fontFamily: { sans: ["system-ui", "Segoe UI", "Roboto", "Helvetica", "Arial", "sans-serif"] },
    },
  },
  plugins: [],
};
