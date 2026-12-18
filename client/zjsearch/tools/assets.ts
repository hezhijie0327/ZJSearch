// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/**
 * Build-time brand assets: copy the ZJDesign favicon suite into the served
 * static folder (searx/static/themes/zjsearch/img/) and publish the JS/CSS
 * bundles with their precompressed siblings.
 */

import { existsSync } from "node:fs";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { brotliCompressSync, gzipSync, constants as zlibConstants } from "node:zlib";

export function plgAssets(PATH: { dist: string; root: string }): import("vite").Plugin {
  return {
    name: "zjsearch-assets",
    apply: "build",

    async closeBundle() {
      const imgDir = path.join(PATH.dist, "img");
      await fs.mkdir(imgDir, { recursive: true });

      // serve the license so the footer link resolves
      await fs.copyFile(path.resolve("LICENSE.txt"), path.join(PATH.dist, "LICENSE.txt"));
      // serve SearXNG's own license next to it (instance info page)
      await fs.copyFile(path.resolve(PATH.root, "LICENSE"), path.join(PATH.dist, "LICENSE-SearXNG.txt"));

      // the brand suite comes from ZJDesign (the family's single favicon
      // source): the search.svg artwork plus its rasterized PNG suite
      // (rasterize-favicons.mjs — transparent 192/512, paper-ground
      // maskable + apple-touch). The served names are the template URLs
      // (templates/zjsearch/base.html + manifest.json).
      const require = createRequire(import.meta.url);
      const favicons = path.join(
        path.dirname(require.resolve("@hezhijie0327/zjdesign/package.json")),
        "dist",
        "favicons",
      );
      const suite = path.join(favicons, "png", "search");
      await fs.copyFile(path.join(favicons, "search.svg"), path.join(imgDir, "favicon.svg"));
      await fs.copyFile(path.join(suite, "icon-512.png"), path.join(imgDir, "favicon.png"));
      await fs.copyFile(path.join(suite, "icon-192.png"), path.join(imgDir, "192.png"));
      await fs.copyFile(path.join(suite, "icon-512.png"), path.join(imgDir, "512.png"));
      await fs.copyFile(path.join(suite, "apple-touch-icon.png"), path.join(imgDir, "apple-touch-icon.png"));
      await fs.copyFile(path.join(suite, "icon-maskable-512.png"), path.join(imgDir, "maskable-512.png"));

      // the app bundle URLs live at the static ROOT (/static/zjsearch.min.js —
      // webapp.custom_url_for only maps filenames that exist there), so
      // publish the bundles next to the themed assets; chunk/ is rebuilt from
      // scratch so hashes removed by this build don't linger.
      // EVERY root-level *.min.js/*.min.css artifact ships, not just the entry
      // pair: vite also emits root-level CSS chunks (zjsearch2/3.min.css —
      // KaTeX & co.) that the preload helpers resolve as siblings of the JS
      // bundles.  A missing one 404s on /search and the awaited CSS dep of
      // main.tsx's `await import(ResultsPage)` never settles — the app then
      // boots into the skeleton forever (homepage SPA navigation still worked,
      // which is why this read as "direct /search?q= URLs hang").
      const rootStatic = path.resolve(PATH.root, "searx/static");
      for (const file of await fs.readdir(PATH.dist)) {
        if (/^zjsearch.*\.min\.(js|css)$/.test(file)) {
          await fs.copyFile(path.join(PATH.dist, file), path.join(rootStatic, file));
        }
      }
      // the CSS chunks' url(...) references (KaTeX woff2/woff/ttf) resolve
      // against the root-level CSS files -> /static/assets/...
      // the root-level CSS files reference their fonts (KaTeX woff2/woff/
      // ttf) under assets/; a clean build (fresh tmp, emptied dist) may not
      // have emitted one — copying a missing directory must not fail the
      // pipeline; the chunk/ rebuild below tolerates the same emptiness
      const distAssets = path.join(PATH.dist, "assets");
      if (existsSync(distAssets)) {
        await fs.cp(distAssets, path.join(rootStatic, "assets"), { recursive: true });
      }
      const rootChunk = path.join(rootStatic, "chunk");
      await fs.rm(rootChunk, { force: true, recursive: true });
      if (existsSync(path.join(PATH.dist, "chunk"))) {
        await fs.cp(path.join(PATH.dist, "chunk"), rootChunk, { recursive: true });
      }
      await gzipPublished(rootStatic);
    },
  };
}

/** WhiteNoise (the static layer in webapp.py) never compresses on the fly:
    it only serves on-disk ``.gz``/``.br`` SIBLINGS of a file, negotiated by
    Accept-Encoding (verified against whitenoise 6.12).  Without this pass
    the JS chunks and the static assets ride every cold page load
    UNCOMPRESSED.  gzip-9 + brotli-9 at build time; the Docker image's own
    find step (`client/zjsearch/Dockerfile`) brotlis at --best and
    overwrites these for its filter set.  Identity clients and every
    already-compressed artifact (woff2) are skipped by the gain guard.  A
    fresh sibling takes effect only after the instance restart -- the same
    rule the bundles already follow (WhiteNoise indexes files once at
    import). */
const GZIPPABLE = /\.(js|css|wasm|data|json|ttf|svg)$/;

async function gzipPublished(rootStatic: string): Promise<void> {
  // ONLY the published roots (top level + chunk/ + assets/): a blind
  // recursive walk spills .gz siblings into themes/ -- the upstream simple
  // theme's COMMITTED static dir included (observed, cleaned).
  let saved = 0;
  const compress = async (file: string): Promise<void> => {
    const raw = await fs.readFile(file);
    if (raw.length < 1024) return;
    const gz = gzipSync(raw, { level: 9 });
    if (gz.length < raw.length * 0.9) {
      await fs.writeFile(`${file}.gz`, gz);
      saved += raw.length - gz.length;
    }
    const br = brotliCompressSync(raw, { params: { [zlibConstants.BROTLI_PARAM_QUALITY]: 9 } });
    if (br.length < raw.length * 0.9) {
      await fs.writeFile(`${file}.br`, br);
      saved += raw.length - br.length;
    }
  };
  for (const entry of await fs.readdir(rootStatic, { withFileTypes: true })) {
    if (entry.isFile() && GZIPPABLE.test(entry.name) && !entry.name.endsWith(".gz")) {
      await compress(path.join(rootStatic, entry.name));
    }
  }
  for (const sub of ["chunk", "assets"]) {
    const subDir = path.join(rootStatic, sub);
    if (!existsSync(subDir)) {
      continue; // a clean build without that emission — nothing to compress
    }
    const walk = async (dir: string): Promise<void> => {
      for (const entry of await fs.readdir(dir, { withFileTypes: true })) {
        const file = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          await walk(file);
        } else if (entry.isFile() && GZIPPABLE.test(entry.name) && !entry.name.endsWith(".gz")) {
          await compress(file);
        }
      }
    };
    await walk(path.join(rootStatic, sub));
  }
  if (saved > 0) {
    console.log(`zjsearch-assets: gzip siblings wrote ${(saved / 1024 / 1024).toFixed(1)}MB off the wire`);
  }
}
