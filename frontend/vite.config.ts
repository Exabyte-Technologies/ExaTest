import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/admin": "http://127.0.0.1:8000",
    },
  },
  // iOS SEB uses the system WebKit, including older supported iPhones/iPads.
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "react-vendor": ["react", "react-dom", "react-router-dom"],
          "qr-engine": ["@zxing/browser", "@zxing/library"],
          "essay-engine": [
            "prosemirror-model",
            "prosemirror-state",
            "prosemirror-view",
            "prosemirror-commands",
            "prosemirror-history",
            "prosemirror-keymap",
            "prosemirror-schema-list",
          ],
        },
      },
    },
    sourcemap: false,
    target: ["es2018", "safari12"],
    cssTarget: "safari12",
  },
});
