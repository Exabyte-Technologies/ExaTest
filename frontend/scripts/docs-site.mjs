import { readFile, writeFile, mkdir, cp, rm, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import MarkdownIt from "markdown-it";
import { transformWithEsbuild } from "vite";
export const root = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
export const initializer = `
var Tawk_API=Tawk_API||{}, Tawk_LoadStart=new Date();
(function(){
var s1=document.createElement("script"),s0=document.getElementsByTagName("script")[0];
s1.async=true;
s1.src='https://embed.tawk.to/6b162467c3a7393d0262ec30/1k977seh5';
s1.charset='UTF-8';
s1.setAttribute('crossorigin','*');
s0.parentNode.insertBefore(s1,s0);
})();
`;
export const docsCSP = `default-src 'self'; script-src 'self' 'sha256-${createHash("sha256").update(initializer).digest("base64")}' https://*.tawk.to https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://*.tawk.to https://fonts.googleapis.com https://cdn.jsdelivr.net; font-src 'self' https://*.tawk.to https://fonts.gstatic.com; img-src 'self' data: blob: https://*.tawk.to https://tawk.link https://*.tawk.link https://cdn.jsdelivr.net https://s3.amazonaws.com; connect-src 'self' https://*.tawk.to wss://*.tawk.to; frame-src https://*.tawk.to; frame-ancestors 'self'; form-action 'self' https://*.tawk.to; base-uri 'self'`;
export const escape = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const slugify = (s) =>
  s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-") || "section";
export async function buildDocs(
  target = path.join(root, "frontend/dist/docs"),
  { headersFile = path.join(path.dirname(target), "docs-headers.caddy") } = {},
) {
  const manifest = JSON.parse(
    await readFile(path.join(root, "docs/navigation.json"), "utf8"),
  );
  const pages = manifest.sections.flatMap((section) =>
    section.pages.map((page) => ({ ...page, section: section.title })),
  );
  const url = (p) => "/docs/" + (p.slug ? p.slug + "/" : "");
  const sources = new Map(
    pages.map((p) => [path.resolve(root, "docs", p.source), url(p)]),
  );
  for (const [source, slug] of Object.entries(manifest.sourceAliases || {}))
    sources.set(path.resolve(root, "docs", source), "/docs/" + slug + "/");
  const md = new MarkdownIt({
    html: false,
    linkify: false,
    typographer: false,
  });
  const originalLink =
    md.renderer.rules.link_open ||
    ((tokens, i, opts, env, self) => self.renderToken(tokens, i, opts));
  const internalLink = (href, source) => {
    if (/^(https?:|mailto:|#|\/)/i.test(href)) return href;
    const [file, hash] = href.split("#");
    const destination = path.resolve(
      path.dirname(source),
      decodeURIComponent(file),
    );
    if (sources.has(destination))
      return sources.get(destination) + (hash ? "#" + hash : "");
    if (destination.startsWith(path.join(root, "docs/assets") + path.sep))
      return (
        "/docs/assets/" +
        path
          .relative(path.join(root, "docs/assets"), destination)
          .split(path.sep)
          .join("/") +
        (hash ? "#" + hash : "")
      );
    return href;
  };
  md.renderer.rules.link_open = (tokens, i, opts, env, self) => {
    const href = tokens[i].attrGet("href") || "";
    tokens[i].attrSet("href", internalLink(href, env.source));
    if (/^https?:/.test(href)) {
      tokens[i].attrSet("target", "_blank");
      tokens[i].attrSet("rel", "noreferrer");
    }
    return originalLink(tokens, i, opts, env, self);
  };
  md.renderer.rules.heading_open = (tokens, i, opts, env, self) => {
    const title =
      tokens[i + 1].children
        ?.filter((t) => t.type === "text" || t.type === "code_inline")
        .map((t) => t.content)
        .join("") || tokens[i + 1].content;
    const base = slugify(title),
      count = env.ids.get(base) || 0;
    env.ids.set(base, count + 1);
    const id = base + (count ? "-" + count : "");
    tokens[i].attrSet("id", id);
    const level = Number(tokens[i].tag.slice(1));
    if (level > 1 && level < 4) env.headings.push({ id, title, level });
    return self.renderToken(tokens, i, opts);
  };
  md.renderer.rules.image = (tokens, i, opts, env) => {
    const token = tokens[i],
      src = internalLink(token.attrGet("src") || "", env.source);
    const alt = token.content,
      caption = token.attrGet("title") || alt;
    return `<figure class="doc-figure"><a href="${escape(src)}" target="_blank" rel="noreferrer" aria-label="Open full-size image: ${escape(alt)}"><img src="${escape(src)}" alt="${escape(alt)}" loading="lazy" decoding="async"></a><figcaption>${escape(caption)}</figcaption></figure>`;
  };
  md.renderer.rules.paragraph_open = (tokens, i, opts, env, self) =>
    tokens[i + 1]?.children?.length === 1 &&
    tokens[i + 1].children[0].type === "image"
      ? ""
      : self.renderToken(tokens, i, opts);
  md.renderer.rules.paragraph_close = (tokens, i, opts, env, self) =>
    tokens[i - 1]?.children?.length === 1 &&
    tokens[i - 1].children[0].type === "image"
      ? ""
      : self.renderToken(tokens, i, opts);
  await rm(target, { recursive: true, force: true });
  await mkdir(path.join(target, "assets"), { recursive: true });
  await cp(path.join(root, "docs/assets"), path.join(target, "assets"), {
    recursive: true,
  });
  await cp(
    path.join(root, "frontend/docs-ui/docs.css"),
    path.join(target, "assets/docs.css"),
  );
  const client = await transformWithEsbuild(
    await readFile(path.join(root, "frontend/docs-ui/docs.js"), "utf8"),
    "docs.js",
    { target: "es2018" },
  );
  await writeFile(path.join(target, "assets/docs.js"), client.code);
  await cp(
    path.join(root, "frontend/src/tokens.css"),
    path.join(target, "assets/tokens.css"),
  );
  for (const f of [
    "general-sans-400.woff2",
    "general-sans-500.woff2",
    "general-sans-600.woff2",
  ])
    await cp(
      path.join(root, "frontend/src/assets", f),
      path.join(target, "assets", f),
    );
  const search = [];
  function render(page, content, headings, index, status = false) {
    const nav = manifest.sections
      .map(
        (section) =>
          `<details ${section.title === page.section || section.title === "Start here" ? "open" : ""}><summary>${escape(section.title)}</summary><ul>${section.pages.map((p) => `<li><a ${p.slug === page.slug ? 'aria-current="page"' : ""} href="${url(p)}">${escape(p.title)}</a></li>`).join("")}</ul></details>`,
      )
      .join("");
    const prev = pages[index - 1],
      next = pages[index + 1];
    return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="${escape(page.description || page.title + " guide for ExaTest")}"><title>${escape(page.slug ? page.title + " | ExaTest documentation" : "ExaTest documentation")}</title><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon.ico" sizes="any"><link rel="stylesheet" href="/docs/assets/docs.css"></head><body><a class="skip" href="#content">Skip to content</a><header class="docs-header"><a class="docs-brand" href="/" target="_top"><img src="/favicon.svg" alt="" aria-hidden="true" width="30" height="30">ExaTest</a><a href="/docs/">Documentation</a><button type="button" id="search-open" aria-label="Search documentation" disabled><span class="search-long">Search documentation</span><span class="search-short">Search</span><kbd>/</kbd></button><a href="/login" target="_top">Teacher sign in</a></header><div class="docs-layout"><nav class="docs-sidebar" aria-label="Documentation sections"><details class="mobile-nav" open><summary>Browse documentation</summary>${nav}</details></nav><main id="content" tabindex="-1"><nav class="breadcrumbs" aria-label="Breadcrumb"><a href="/docs/">Docs</a><span>/</span><span>${escape(page.section)}</span></nav>${headings.length ? `<details class="inline-toc"><summary>On this page</summary><ul>${headings.map((h) => `<li class="depth-${h.level}"><a href="#${h.id}">${escape(h.title)}</a></li>`).join("")}</ul></details>` : ""}<article>${content}</article>${status ? "" : `<nav class="page-neighbors" aria-label="Adjacent documentation pages">${prev ? `<a href="${url(prev)}"><small>Previous</small>${escape(prev.title)}</a>` : "<span></span>"}${next ? `<a href="${url(next)}"><small>Next</small>${escape(next.title)}</a>` : ""}</nav>`}<footer class="docs-footer"><p>ExaTest documentation. Examples use fictional records.</p><a href="/docs/technical/contributing/">Source and license</a><button type="button" id="print-page">Print this page</button><p>Support chat on documentation pages is provided by Tawk.to. It is separate from the in-exam proctor chat.</p></footer></main><aside class="docs-toc" aria-label="On this page"><strong>On this page</strong><ul>${headings.map((h) => `<li class="depth-${h.level}"><a href="#${h.id}">${escape(h.title)}</a></li>`).join("")}</ul></aside></div><div id="search-dialog" class="search-overlay" role="dialog" aria-modal="true" aria-labelledby="search-heading" hidden><section><header><h2 id="search-heading">Search documentation</h2><button type="button" id="search-close" aria-label="Close search">Close</button></header><label for="search-input">Search guides and reference</label><input id="search-input" type="search" autocomplete="off" placeholder="Try recovery, grading or SEB"><p id="search-status" role="status"></p><ul id="search-results"></ul></section></div><noscript><p class="no-script">Use the section navigation to read every guide. Search and support chat require JavaScript.</p></noscript><script src="/docs/assets/docs.js" defer></script><!--Start of Tawk.to Script-->
<script type="text/javascript">${initializer}</script>
<!--End of Tawk.to Script-->
</body></html>`;
  }
  for (const [i, page] of pages.entries()) {
    const source = path.resolve(root, "docs", page.source),
      raw = await readFile(source, "utf8");
    const env = { source, headings: [], ids: new Map() };
    const content = md.render(raw, env),
      dir = path.join(target, page.slug);
    await mkdir(dir, { recursive: true });
    await writeFile(
      path.join(dir, "index.html"),
      render(page, content, env.headings, i),
    );
    const plain = raw
      .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
      .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
      .replace(/[#*`>|]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    search.push({
      title: page.title,
      section: page.section,
      url: url(page),
      text: plain,
      headings: env.headings,
    });
  }
  await writeFile(
    path.join(target, "search-index.json"),
    JSON.stringify(search),
  );
  await writeFile(
    path.join(target, "404.html"),
    render(
      { title: "Page not found", section: "Documentation", slug: "404" },
      '<h1>Page not found</h1><p>This guide may have moved. Use the documentation navigation or search.</p><p><a href="/docs/">Open the documentation home</a></p>',
      [],
      0,
      true,
    ),
  );
  if (headersFile)
    await writeFile(
      headersFile,
      `header Content-Security-Policy "${docsCSP}"\n`,
    );
  return { pages, search, target };
}
export function docsPlugin() {
  return {
    name: "exatest-static-docs",
    async configureServer(server) {
      // Each Vite server owns its output, including overlapping config restarts.
      const target = path.join(
        root,
        "frontend/.docs-dev",
        `${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`,
      );
      let ready = buildDocs(target, { headersFile: null }),
        rebuilding;
      server.watcher.add([
        path.join(root, "docs"),
        path.join(root, "frontend/docs-ui"),
      ]);
      const rebuild = (file) => {
        if (
          file.startsWith(path.join(root, "docs")) ||
          file.startsWith(path.join(root, "frontend/docs-ui"))
        ) {
          clearTimeout(rebuilding);
          rebuilding = setTimeout(() => {
            ready = ready
              .catch(() => {})
              .then(() => buildDocs(target, { headersFile: null }));
            ready.catch((err) => server.config.logger.error(err.message));
          }, 150);
        }
      };
      server.watcher
        .on("change", rebuild)
        .on("add", rebuild)
        .on("unlink", rebuild);
      server.middlewares.use(async (req, res, next) => {
        let pathname;
        try {
          pathname = decodeURIComponent(
            new URL(req.url, "http://localhost").pathname,
          );
        } catch {
          res.statusCode = 400;
          res.end("Invalid URL");
          return;
        }
        if (pathname !== "/docs" && !pathname.startsWith("/docs/"))
          return next();
        if (pathname === "/docs") {
          res.statusCode = 308;
          res.setHeader("Location", "/docs/");
          res.end();
          return;
        }
        try {
          await ready;
          const relative = pathname.slice("/docs/".length),
            file = path.resolve(target, relative || "index.html");
          if (!file.startsWith(target + path.sep)) {
            res.statusCode = 404;
            res.end("Not found");
            return;
          }
          let actual = file,
            info = await stat(actual).catch(() => null);
          if (info?.isDirectory()) {
            if (!pathname.endsWith("/")) {
              res.statusCode = 308;
              res.setHeader("Location", pathname + "/");
              res.end();
              return;
            }
            actual = path.join(file, "index.html");
            info = await stat(actual).catch(() => null);
          }
          if (!info?.isFile()) {
            res.statusCode = 404;
            actual = path.join(target, "404.html");
          }
          const types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css",
            ".js": "text/javascript",
            ".json": "application/json",
            ".svg": "image/svg+xml",
            ".webp": "image/webp",
            ".woff2": "font/woff2",
          };
          res.setHeader(
            "Content-Type",
            types[path.extname(actual)] || "application/octet-stream",
          );
          res.setHeader("Content-Security-Policy", docsCSP);
          res.setHeader("Cache-Control", "no-store");
          res.end(await readFile(actual));
        } catch (err) {
          res.statusCode = 500;
          res.end("Documentation build failed. Check the development server.");
          server.config.logger.error(err.message);
        }
      });
    },
  };
}
if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  const result = await buildDocs();
  process.stdout.write(`Built ${result.pages.length} documentation pages.\n`);
}
