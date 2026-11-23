// Render a transparent atlas with the caller's installed PixelFX checkout.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [recipePath, output] = process.argv.slice(2);
const recipe = JSON.parse(readFileSync(recipePath, "utf8"));
const root = process.env.PIXELFX_ROOT;
const { loadEffect, renderFrames, spriteSheet } = await import(
  pathToFileURL(join(root, "tools/lib/fxlib.mjs")).href
);
const source = recipe.effect;
let fx;
if (source.module) {
  const mod = await import(pathToFileURL(resolve(dirname(recipePath), source.module)).href);
  fx = { id: source.id, meta: mod.meta, mod };
} else {
  fx = await loadEffect(source.id);
}
if (fx.meta.loop) throw new Error("Choose a one-shot PixelFX effect.");
const rendered = renderFrames(fx, { actor: false, bg: "none", options: source.options ?? {} });
const sheet = spriteSheet(fx, rendered, "effect");
sheet.json.meta.pixelfx.options = { ...fx.meta.options, ...source.options };
writeFileSync(join(output, "effect.png"), sheet.png);
writeFileSync(join(output, "effect.json"), JSON.stringify(sheet.json, null, 2) + "\n");
