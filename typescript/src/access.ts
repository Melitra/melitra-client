import { existsSync } from "node:fs";
import type { ReviewInput } from "./context.js";
import { diagnosticsEnabled } from "./diagnostics.js";
import {
  constants,
  openSync,
  closeSync,
  fstatSync,
  readFileSync,
  readdirSync,
  mkdirSync,
  lstatSync,
  writeFileSync,
  renameSync,
  unlinkSync,
} from "node:fs";
import { version } from "./version.js";
import { homedir } from "node:os";
import { join, dirname } from "node:path";
import { createHash, randomUUID } from "node:crypto";
import { MelitraError, production, send, record, type Data } from "./http.js";
const root = join(homedir(), ".melitra");
const idPattern = /^(?:multi|amp|skill)_[a-f0-9]{32}$/;
const prebuilt = "skill_efbd946edeed8ba0ed79c01f4f7a4823";
export const issuer = production + "/v1/builder/oauth";
export function missing(e: unknown) {
  return (e as NodeJS.ErrnoException)?.code === "ENOENT";
}
function directory(path: string, create: boolean) {
  if (path !== homedir()) {
    directory(dirname(path), create);
    if (create) {
      try {
        mkdirSync(path, { mode: 0o700 });
      } catch (e) {
        if ((e as NodeJS.ErrnoException).code !== "EEXIST") throw e;
      }
    }
  }
  const s = lstatSync(path);
  if (
    !s.isDirectory() ||
    s.uid !== process.getuid?.() ||
    s.mode & (path === homedir() ? 0o022 : 0o077)
  )
    throw new MelitraError("Use a private, user-owned Melitra directory.");
}
function read(path: string) {
  directory(dirname(path), false);
  const fd = openSync(
    path,
    constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK,
  );
  try {
    const s = fstatSync(fd);
    if (
      !s.isFile() ||
      s.uid !== process.getuid?.() ||
      s.mode & 0o077 ||
      s.nlink !== 1 ||
      s.size > 4096
    )
      throw new MelitraError("Invalid private Melitra file.");
    return readFileSync(fd, "utf8").trim();
  } finally {
    closeSync(fd);
  }
}
function optional(path: string) {
  try {
    return read(path);
  } catch (e) {
    if (!missing(e)) throw e;
  }
}
function save(path: string, value: string) {
  directory(dirname(path), true);
  const temp = join(dirname(path), ".credential-" + randomUUID());
  writeFileSync(temp, value, { flag: "wx", mode: 0o600 });
  try {
    renameSync(temp, path);
  } finally {
    try {
      unlinkSync(temp);
    } catch (e) {
      if (!missing(e)) throw e;
    }
  }
}
export function cliHeaders(token?: string, sharedInvoke = false) {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (diagnosticsEnabled()) {
    headers["User-Agent"] = "Melitra-CLI/" + version;
    if (sharedInvoke) {
      const caller = grant();
      if (caller) headers["X-Melitra-Caller-Authorization"] = "Bearer " + caller.token;
    }
  }
  return headers;
}
const grantPath = join(root, "builder-token");
export function hasSavedGrant() {
  return existsSync(grantPath);
}
export function storeGrant(access_token: string, client_id: string) {
  validateGrant({ issuer, access_token, client_id });
  save(grantPath, JSON.stringify({ issuer, access_token, client_id }));
}
function validateGrant(g: Data) {
  if (
    g.issuer !== issuer ||
    typeof g.client_id !== "string" ||
    !/^melitra-desktop-[a-f0-9]{64}$/.test(g.client_id) ||
    typeof g.access_token !== "string" ||
    !/^mbc_[A-Za-z0-9_-]{43}$/.test(g.access_token)
  )
    throw new MelitraError("Invalid Builder sign-in. Run melitra login.");
  return { clientId: g.client_id, token: g.access_token };
}
export function grant() {
  const raw = optional(grantPath);
  if (raw === undefined) return;
  return validateGrant(
    raw.startsWith("mbc_")
      ? {
          issuer,
          access_token: raw,
          client_id:
            "melitra-desktop-" +
            createHash("sha256").update("127.0.0.1:/callback").digest("hex"),
        }
      : record(JSON.parse(raw)),
  );
}
export function clearGrant() {
  unlinkSync(grantPath);
}
export async function builder(path: string, body?: Data, timeout = 420000) {
  const auth = grant();
  if (!auth) throw new MelitraError("Run melitra login to sign in.");
  return (
    await send(
      production + (path.startsWith("/v1/") ? path : "/v1/builder" + path),
      body ? "POST" : "GET",
      cliHeaders(auth.token),
      body,
      timeout,
    )
  ).data;
}
export interface Installation {
  id: string;
  name: string;
  multi_id?: string;
  revision_id?: string;
}
export function installations(): Installation[] {
  let files;
  try {
    directory(join(root, "access"), false);
    files = readdirSync(join(root, "access"), { withFileTypes: true });
  } catch (e) {
    if (missing(e)) return [];
    throw e;
  }
  return files
    .filter((f) => f.isFile() && f.name !== prebuilt && idPattern.test(f.name))
    .map(({ name: id }) => {
      const trial = id.startsWith("skill_");
      const parent = trial
        ? optional(join(root, "multi-ids", id))
        : id.replace(/^amp_/, "multi_");
      if (parent !== undefined && !/^multi_[a-f0-9]{32}$/.test(parent))
        throw new MelitraError("Invalid saved Multi ID.");
      return {
        id,
        name: optional(join(root, "amp-names", id)) || id,
        multi_id: parent,
        revision_id: trial ? id : undefined,
      };
    })
    .sort((a, b) => a.name.localeCompare(b.name));
}
export function select(name?: string) {
  const key = name?.trim().toLowerCase();
  const matches = installations().filter(
    (i) => !key || [i.id, i.multi_id, i.name.toLowerCase()].includes(key),
  );
  if (matches.length > 1)
    throw new MelitraError(
      "Multiple Multis match. Specify the installation ID.",
    );
  return matches[0];
}
function validate(id: string, token: string) {
  const pattern = id.startsWith("skill_")
    ? /^amp_trial_[A-Za-z0-9_-]{43}$/
    : /^amp_(?:live|plugin)_[A-Za-z0-9_-]{43}$/;
  if (!idPattern.test(id) || id === prebuilt || !pattern.test(token))
    throw new MelitraError("Invalid shared Multi ID or credential.");
}
export function install(
  id: string,
  token: string,
  name?: string,
  parent?: string,
) {
  validate(id, token);
  if (
    name !== undefined &&
    (!name.trim() ||
      [...name].length > 100 ||
      /\p{C}|amp_(trial|live|plugin)_/u.test(name) ||
      idPattern.test(name))
  )
    throw new TypeError("Invalid display name.");
  const path = join(root, "access", id);
  const existing = optional(path);
  if (existing && existing !== token)
    throw new MelitraError("Remove the existing access before replacing it.");
  if (parent) saveParent(id, parent);
  save(path, token);
  if (name) save(join(root, "amp-names", id), name.trim());
  return id;
}
export function forget(id: string) {
  if (!idPattern.test(id)) throw new TypeError("Invalid Multi ID.");
  for (const folder of ["access", "multi-ids", "amp-names"]) {
    try {
      directory(join(root, folder), false);
      unlinkSync(join(root, folder, id));
    } catch (e) {
      if (!missing(e)) throw e;
    }
  }
}
export function savedToken(id: string) {
  if (!idPattern.test(id)) throw new TypeError("Invalid Multi ID.");
  const token = read(join(root, "access", id));
  validate(id, token);
  return token;
}
export async function invokeSaved(
  item: Installation,
  token: string,
  prompt: string,
  timeout: number,
  website?: string,
  attachment?: ReviewInput,
) {
  const path = item.revision_id
    ? item.multi_id
      ? "/v1/multis/" + item.multi_id + "/revisions/" + item.id
      : "/v1/builder/trial-amps/" + item.id
    : "/v1/multis/" + item.multi_id;
  return record(
    (
      await send(
        production + path + "/invoke",
        "POST",
        cliHeaders(token, true),
        { prompt, ...(website && { website_url: website }), ...(attachment && { attachment }) },
        timeout,
      )
    ).data,
  );
}
function saveParent(id: string, parent: string) {
  if (!/^skill_[a-f0-9]{32}$/.test(id) || !/^multi_[a-f0-9]{32}$/.test(parent))
    throw new TypeError("Invalid pinned revision.");
  const path = join(root, "multi-ids", id);
  const previous = optional(path);
  if (previous && previous !== parent)
    throw new MelitraError("Conflicting saved Multi ID.");
  save(path, parent);
}
export function privateHome(create = false) {
  directory(root, create);
}
