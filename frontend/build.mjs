// Builds the React app into the Python package, so `pip install` brings the screens along.
import * as esbuild from "esbuild";
import { copyFile, cp, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const out = `${here}../src/vetri/static`;
await mkdir(`${out}/assets`, { recursive: true });
await copyFile(`${here}index.html`, `${out}/index.html`);
await cp(`${here}public`, `${out}/assets`, { recursive: true });

const options = {
  entryPoints: { app: `${here}src/main.tsx` },
  outdir: `${out}/assets`,
  bundle: true,
  minify: true,
  target: "es2020",
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
  external: ["/assets/*"],
  legalComments: "none",
  logLevel: "info",
};
if (process.argv.includes("--watch")) await (await esbuild.context(options)).watch();
else await esbuild.build(options);
