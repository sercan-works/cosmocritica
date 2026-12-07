// Watch mode: esbuild (JS) + Tailwind CLI (CSS) side by side.
import { spawn } from "node:child_process";
import * as esbuild from "esbuild";
import { options } from "./build-js.mjs";

const ctx = await esbuild.context({ ...options, minify: false });
await ctx.watch();
const css = spawn("npx", ["tailwindcss", "-i", "frontend/css/app.css", "-o", "static/dist/app.css", "--watch"], {
  stdio: "inherit",
});
const adminCss = spawn(
  "npx",
  ["tailwindcss", "-i", "frontend/css/admin.css", "-o", "static/dist/admin.css", "--watch"],
  { stdio: "inherit" },
);
const stop = async () => {
  css.kill();
  adminCss.kill();
  await ctx.dispose();
  process.exit(0);
};
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
