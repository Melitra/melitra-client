import { randomBytes } from "node:crypto";
import { constants, closeSync, openSync, existsSync, lstatSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import { privateHome, installations } from "./access.js";
import { clean, label, status } from "./terminal.js";
import type { DatabaseSync } from "node:sqlite";
export type Turn = { role: "user" | "assistant"; content: string };
export interface Saved {
  id: string;
  primary: string;
  turns: Turn[];
  revision: number;
}
const file = join(homedir(), ".melitra", "history.sqlite3");
async function database<T>(fn: (db: DatabaseSync) => T, create = false) {
  privateHome(create);
  if (create)
    closeSync(
      openSync(
        file,
        constants.O_CREAT | constants.O_RDWR | constants.O_NOFOLLOW,
        0o600,
      ),
    );
  const stat = lstatSync(file);
  if (
    !stat.isFile() ||
    stat.mode & 0o077 ||
    stat.uid !== process.getuid?.() ||
    stat.nlink !== 1
  )
    throw new Error("Use a private, user-owned history file.");
  const { DatabaseSync } = await import("node:sqlite");
  const db = new DatabaseSync(file);
  try {
    db.exec(
      "PRAGMA busy_timeout=2000; PRAGMA secure_delete=ON; CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, amp TEXT, turns TEXT, questions INTEGER, updated TEXT, revision INTEGER)",
    );
    return fn(db);
  } finally {
    db.close();
  }
}
function check(id: string) {
  if (!/^[a-f0-9]{16}$/.test(id))
    throw new Error("Use a saved session ID from melitra history list.");
}
export async function loadSession(id: string): Promise<Saved> {
  check(id);
  return database((db) => {
    const row = db
      .prepare("SELECT amp,turns,revision FROM sessions WHERE id=?")
      .get(id);
    if (!row) throw new Error("Session not found.");
    const turns = JSON.parse(String(row.turns));
    if (
      !Array.isArray(turns) ||
      !turns.length ||
      turns.length % 2 ||
      turns.some(
        (t, i) =>
          t?.role !== (i % 2 ? "assistant" : "user") ||
          typeof t.content !== "string",
      )
    )
      throw new Error("Invalid saved session.");
    return {
      id,
      primary: String(row.amp),
      turns,
      revision: Number(row.revision),
    };
  });
}
export async function saveSession(
  primary: string,
  turns: Turn[],
  previous?: Saved,
): Promise<Saved> {
  if (!turns.length) throw new Error("Ask a question before saving.");
  return database((db) => {
    const id = previous?.id ?? randomBytes(8).toString("hex");
    const data = JSON.stringify(turns),
      timestamp = new Date().toISOString().replace(/\.\d+Z$/, "+00:00");
    if (previous) {
      const result = db
        .prepare(
          "UPDATE sessions SET turns=?,questions=?,updated=?,revision=revision+1 WHERE id=? AND amp=? AND revision=?",
        )
        .run(data, turns.length / 2, timestamp, id, primary, previous.revision);
      if (!result.changes)
        throw new Error(
          "This session changed or was deleted elsewhere. Use /save-as to save a new copy.",
        );
    } else
      db.prepare("INSERT INTO sessions VALUES (?,?,?,?,?,1)").run(
        id,
        primary,
        data,
        turns.length / 2,
        timestamp,
      );
    return {
      id,
      primary,
      turns: turns.slice(),
      revision: (previous?.revision ?? 0) + 1,
    };
  }, true);
}
export async function history(action = "list", id?: string) {
  if (action === "list" && !existsSync(file)) {
    status("No saved sessions. Use /save during melitra session.");
    return;
  }
  const names = new Map(installations().map((i) => [i.id, i.name]));
  if (action === "show" && id) {
    const saved = await loadSession(id);
    for (const turn of saved.turns)
      console.log(
        (turn.role === "user"
          ? "You"
          : label(names.get(saved.primary) ?? saved.primary)) +
          "  " +
          clean(turn.content),
      );
  } else if (action === "delete" && id) {
    check(id);
    await database((db) => {
      if (!db.prepare("DELETE FROM sessions WHERE id=?").run(id).changes)
        throw new Error("Session not found.");
    });
    status("Deleted local session " + id + ".");
  } else if (action === "list" && !id) {
    const rows = await database((db) =>
      db
        .prepare(
          "SELECT id,updated,amp,questions FROM sessions ORDER BY updated DESC,rowid DESC",
        )
        .all(),
    );
    if (!rows.length)
      status("No saved sessions. Use /save during melitra session.");
    for (const r of rows)
      console.log(
        [
          r.id,
          r.updated,
          names.get(String(r.amp)) ?? r.amp,
          r.questions + " Q&A",
        ]
          .map(label)
          .join("  "),
      );
  } else throw new Error("Use history list, show ID or delete ID.");
}
