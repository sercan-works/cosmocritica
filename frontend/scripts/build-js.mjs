import { readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const entriesDir = join(root, "frontend", "ts", "entries");

export const options = {
  entryPoints: readdirSync(entriesDir)
    .filter((f) => f.endsWith(".ts"))
    .map((f) => join(entriesDir, f)),
  outdir: join(root, "static", "dist", "js"),
  bundle: true,
  splitting: true,
  format: "esm",
  target: "es2022",
  minify: true,
  sourcemap: "linked",
  legalComments: "linked",
  chunkNames: "chunks/[name]-[hash]",
  logLevel: "info",
};

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  await esbuild.build(options);
}
