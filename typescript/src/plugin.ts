import yauzl from "yauzl";
import { promisify } from "node:util";
import { install } from "./access.js";

export async function installPlugin(path: string, name?: string) {
  const zip = await new Promise<yauzl.ZipFile>((resolve, reject) =>
    yauzl.open(path, { lazyEntries: true, autoClose: false }, (e, z) =>
      e ? reject(e) : resolve(z),
    ),
  );
  try {
    const entries = await new Promise<yauzl.Entry[]>((resolve, reject) => {
      const files: yauzl.Entry[] = [];
      zip
        .on("error", reject)
        .on("end", () => resolve(files))
        .on("entry", (entry: yauzl.Entry) => {
          if (files.length >= 10000) {
            reject(new Error("Too many entries in plugin ZIP."));
            return;
          }
          files.push(entry);
          zip.readEntry();
        });
      zip.readEntry();
    });
    async function read(entry: yauzl.Entry, limit: number) {
      if (entry.uncompressedSize > limit)
        throw new Error("Oversized plugin entry.");
      const stream = await promisify(zip.openReadStream.bind(zip))(entry);
      const chunks: Buffer[] = [];
      let size = 0;
      for await (const chunk of stream) {
        size += chunk.length;
        if (size > limit) throw new Error("Oversized plugin entry.");
        chunks.push(chunk);
      }
      return Buffer.concat(chunks).toString("utf8");
    }
    const tokens = entries.filter((f) =>
      f.fileName.endsWith("/plugin/.plugin-access"),
    );
    if (tokens.length !== 1)
      throw new Error("Expected one shared access file.");
    const dir = tokens[0].fileName.slice(0, -".plugin-access".length);
    const scripts = entries.filter(
      (f) => f.fileName === dir + "scripts/invoke.py",
    );
    if (scripts.length !== 1)
      throw new Error("Missing plugin invocation script.");
    const script = await read(scripts[0], 100000);
    const pinned = script.match(
      /https:\/\/api\.melitra\.com\/v1\/multis\/(multi_[a-f0-9]{32})\/revisions\/(skill_[a-f0-9]{32})\/invoke/,
    );
    const registry = script.match(
      /https:\/\/api\.melitra\.com\/v1\/multis\/(multi_[a-f0-9]{32})\/invoke/,
    );
    const legacy = script.match(
      /https:\/\/api\.melitra\.com\/v1\/builder\/(?:trial-)?amps\/((?:skill|amp)_[a-f0-9]{32})\/invoke/,
    );
    const parent = pinned?.[1] ?? registry?.[1];
    const id = pinned?.[2] ?? parent?.replace(/^multi_/, "amp_") ?? legacy?.[1];
    if (!id || (legacy && legacy[1] !== id))
      throw new Error("Missing or conflicting plugin IDs.");
    const manifest = entries.find(
      (f) => f.fileName === dir + ".codex-plugin/plugin.json",
    );
    if (!name && manifest && manifest.uncompressedSize <= 65536) {
      try {
        const info = JSON.parse(await read(manifest, 65536));
        name = info.interface?.displayName ?? info.name;
      } catch {}
    }
    const token = (await read(tokens[0], 256)).trim();
    // Persist a pinned route before making its grant available to another process.
    return install(id, token, name, pinned?.[1]);
  } finally {
    zip.close();
  }
}
