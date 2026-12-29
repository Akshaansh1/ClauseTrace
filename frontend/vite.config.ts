import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Keep small files separate: the security policy in nginx.conf blocks fonts inside the CSS.
  build: { assetsInlineLimit: 0 },
  server: {
    // During development, do what nginx does in the container: /api/x becomes /x on the API.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
