import { createHash } from "node:crypto";
import { readFile, stat } from "node:fs/promises";
import { basename, extname } from "node:path";
import { builder } from "./access.js";
import { record, type Data } from "./http.js";

async function sourceText(path: string) {
  const info = await stat(path);
  const pdf = extname(path).toLowerCase() === ".pdf";
  if (!info.isFile() || info.size > (pdf ? 25_000_000 : 64_000))
    throw new Error(basename(path) + ": source exceeds the file size limit.");
  const bytes = await readFile(path);
  let text: string;
  if (pdf) {
    const { getDocumentProxy } = await import("unpdf");
    const doc = await getDocumentProxy(new Uint8Array(bytes));
    try {
      const pages: string[] = [];
      let size = 0;
      for (let n = 1; n <= doc.numPages; n++) {
        const page = await doc.getPage(n);
        const content = await page.getTextContent();
        const value = content.items.map(item => "str" in item ? item.str + (item.hasEOL ? "\n" : " ") : "").join("").trim();
        page.cleanup();
        if (!value) continue;
        size += Buffer.byteLength(value) + Number(pages.length > 0);
        if (size > 64_000) throw new Error("Choose fewer pages or use Studio for longer sources.");
        pages.push(value);
      }
      text = pages.join("\n");
    } finally {
      await doc.loadingTask.destroy();
    }
  } else text = new TextDecoder("utf-8", {fatal:true}).decode(bytes);
  if (!text.trim() || text.includes("\0")) throw new Error(basename(path) + ": source has no readable text. Scans need OCR.");
  if (text.startsWith("Melitra source passages v1\n")) throw new Error("Choose a source without a reserved passage header.");
  return text;
}

export async function uploadBuildSources(ws: Data, artifacts: Data[], files: string[], budget: number) {
  if (!Number.isSafeInteger(budget) || budget < 0) throw new Error("Supply a nonnegative credit budget.");
  if (!files.length || files.length > 10) throw new Error("Choose one to ten source files.");
  const inputs = [];
  for (const path of files) inputs.push({title: basename(path), text: await sourceText(path)});
  const base = "/workspaces/" + ws.id + "/artifacts";
  const builds = artifacts.filter(row => row.name === "amp-companion.json");
  if (builds.length > 1) throw new Error("Select the intended build in Studio.");
  const ref = builds[0] ?? record(await builder(base, {name:"amp-companion.json", annotations:[], request_id:"web-companion",
    text: JSON.stringify({schema:"melitra.companion.v1", buildId:ws.id, name:ws.name, flow:"sources-first", stage:"sources",
      status:"waiting", sources:[], answers:[]})}));
  const companion = record(await builder("/artifacts/" + ref.id));
  const plan = record(JSON.parse(String(companion.text)));
  if (plan.archived || plan.status === "working" || !["sources","interview"].includes(String(plan.stage)))
    throw new Error("Return to Sources in Studio before adding files.");
  if (!companion.source_queue_enabled) throw new Error("Background source processing is unavailable.");
  const removed = record(plan.web ?? {}).removedSourceIds ?? [];
  const prefix = "Source " + ref.id + " - ";
  const active = artifacts.filter(row => String(row.name).startsWith(prefix) && !(Array.isArray(removed) && removed.includes(row.id)));
  const selected = new Map<string, {name: string; text: string}>();
  for (const {title,text} of inputs) {
    const name = (prefix + title).slice(0,180);
    const key = createHash("sha256").update(JSON.stringify([name,text,removed])).digest("hex");
    selected.set(key, {name,text});
  }
  const ready = [];
  for (const [key,input] of selected) {
    let previous: Data | undefined;
    for (const item of active.filter(row => row.name === input.name)) {
      if (record(await builder("/artifacts/" + item.id)).text === input.text) { previous = item; break; }
    }
    ready.push({key,input,previous});
  }
  const sources = Array.isArray(plan.sources) ? plan.sources.map(record) : [];
  const occupied = new Set([...active.map(row => row.id), ...sources.map(row => row.artifactId ?? row.title)]);
  if (occupied.size + ready.filter(row => !row.previous).length > 10) throw new Error("This build allows ten sources.");
  const pending = ready.filter(({previous}) => !previous || !sources.some(row => row.artifactId === previous.id && ["read","held_out","reading"].includes(String(row.state))));
  if (pending.length > budget) throw new Error("Set --max-credits to at least " + pending.length + " to process these sources.");
  for (const {key,input,previous} of pending) {
    const row = previous ?? record(await builder(base, {...input,annotations:[],request_id:key}));
    await builder("/artifacts/" + ref.id + "/sources/" + row.id + "/process", {});
  }
  return {workspace_id:ws.id, files:ready.length, queued:pending.length};
}
