/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        etcs: {
          bg: "#070B12",
          panel: "#0D1422",
          border: "#1E293B",
        },
      },
    },
  },
  plugins: [],
};