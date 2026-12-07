import { cp, mkdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const { version } = JSON.parse(
  await readFile(
    path.join(root, "node_modules/pdfjs-dist/package.json"),
    "utf8",
  ),
);
for (const folder of ["cmaps", "standard_fonts"]) {
  const target = path.join(root, `dist/assets/pdf-${version}`, folder);
  await mkdir(target, { recursive: true });
  await cp(path.join(root, "node_modules/pdfjs-dist", folder), target, {
    recursive: true,
  });
}
