import esbuild from "esbuild";
import path from "path";

const outDir = process.env.OUT_DIR || path.resolve(".");

await esbuild.build({
  entryPoints: ["src/main.ts"],
  bundle: true,
  external: ["obsidian", "electron", "@codemirror/autocomplete", "@codemirror/collab", "@codemirror/commands", "@codemirror/language", "@codemirror/lint", "@codemirror/search", "@codemirror/state", "@codemirror/view", "@lezer/common", "@lezer/highlight", "@lezer/lr"],
  format: "cjs",
  target: "es2020",
  logLevel: "info",
  sourcemap: false,
  treeShaking: true,
  outfile: path.join(outDir, "main.js"),
});
