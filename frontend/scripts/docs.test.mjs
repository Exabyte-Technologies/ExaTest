import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { createHash } from "node:crypto";
import { buildDocs, initializer, docsCSP, root } from "./docs-site.mjs";

test("builds all registered guides as standalone searchable pages with docs-only support", async () => {
  const temp = await mkdtemp(path.join(os.tmpdir(), "exatest-docs-test-"));
  try {
    const target = path.join(temp, "docs");
    const { pages, search } = await buildDocs(target);
    assert.ok(pages.length >= 35);
    const index = JSON.parse(
      await readFile(path.join(target, "search-index.json"), "utf8"),
    );
    assert.equal(index.length, pages.length);
    for (const p of pages) {
      const html = await readFile(
        path.join(target, p.slug, "index.html"),
        "utf8",
      );
      assert.ok(html.includes('<main id="content"'));
      assert.equal(
        (html.match(/<!--Start of Tawk.to Script-->/g) || []).length,
        1,
      );
      assert.ok(html.endsWith("<!--End of Tawk.to Script-->\n</body></html>"));
      assert.ok(
        html.includes(
          '<script type="text/javascript">' + initializer + "</script>",
        ),
      );
    }
    assert.ok(
      search.some((p) => p.section === "Technical" && p.title.includes("API")),
    );
    assert.ok(search.some((p) => p.text.includes("save_later")));
    const page = await readFile(
      path.join(target, "start/teacher-quick-start/index.html"),
      "utf8",
    );
    assert.ok(page.includes("/docs/teachers/questions/"));
    assert.ok(page.includes('aria-current="page"'));
    const app = await readFile(path.join(root, "frontend/index.html"), "utf8");
    assert.ok(!app.includes("Tawk_API"));
    assert.ok(!app.includes("embed.tawk.to"));
  } finally {
    await rm(temp, { recursive: true, force: true });
  }
});
test("CSP authorizes exactly the supplied inline support initializer and same-origin framing", () => {
  const hash = createHash("sha256").update(initializer).digest("base64");
  assert.ok(docsCSP.includes(`'sha256-${hash}'`));
  assert.ok(docsCSP.includes("frame-ancestors 'self'"));
  assert.ok(!docsCSP.includes("script-src 'unsafe-inline'"));
  assert.ok(!docsCSP.includes("unsafe-eval"));
});
