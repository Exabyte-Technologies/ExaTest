import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
// @ts-expect-error Node-only documentation builder is plain JavaScript.
import { docsPlugin } from "./scripts/docs-site.mjs";
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "EXATEST_");
  return {
    plugins: [react(), docsPlugin()],
    server: {
      watch: { ignored: ["**/.docs-dev/**"] },
      proxy: {
        "/api": env.EXATEST_API_ORIGIN || "http://127.0.0.1:8000",
        "/admin": env.EXATEST_API_ORIGIN || "http://127.0.0.1:8000",
      },
    },
    // iOS SEB uses the system WebKit, including older supported iPhones/iPads.
    build: {
      rollupOptions: {
        input: { app: "index.html", "code-editor": "code-editor.html" },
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
  };
});
