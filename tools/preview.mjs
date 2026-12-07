// Local preview of the production frontend, with the Django development API.
import http from "node:http";
import { docsCSP } from "../frontend/scripts/docs-site.mjs";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../frontend/dist",
);
const mime = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".woff2": "font/woff2",
  ".svg": "image/svg+xml",
  ".json": "application/json",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".png": "image/png",
};
const server = http.createServer(async (req, res) => {
  if (
    req.url.startsWith("/api/") ||
    req.url.startsWith("/admin/") ||
    req.url.startsWith("/static/")
  ) {
    const upstream = http.request(
      {
        hostname: "127.0.0.1",
        port: 8000,
        path: req.url,
        method: req.method,
        headers: req.headers,
      },
      (response) => {
        res.writeHead(response.statusCode, response.headers);
        response.pipe(res);
      },
    );
    upstream.on("error", () => {
      res.writeHead(502, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({ detail: "Start the local Django API on port 8000." }),
      );
    });
    req.pipe(upstream);
    return;
  }
  try {
    const requested = new URL(req.url, "http://localhost").pathname;
    if (requested === "/docs") {
      res.writeHead(308, { Location: "/docs/" });
      res.end();
      return;
    }
    const docs = requested.startsWith("/docs/");
    let status = 200;
    let file = path.resolve(root, "." + decodeURIComponent(requested));
    if (!file.startsWith(root + path.sep)) {
      file = path.join(root, "index.html");
    }
    if ((await stat(file).catch(() => null))?.isDirectory())
      file = path.join(file, "index.html");
    if (!(await stat(file).catch(() => null))?.isFile()) {
      file = path.join(root, docs ? "docs/404.html" : "index.html");
      if (docs) status = 404;
    }
    if (docs) res.setHeader("Content-Security-Policy", docsCSP);
    const body = await readFile(file);
    res.writeHead(status, {
      "Content-Type": mime[path.extname(file)] || "application/octet-stream",
      "Cache-Control": "no-store",
    });
    res.end(body);
  } catch {
    res.writeHead(404);
    res.end("Build the frontend first.");
  }
});
server.listen(5173, "127.0.0.1", () =>
  process.stdout.write("ExaTest preview: http://localhost:5173\n"),
);
