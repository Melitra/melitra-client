import { setTimeout as delay } from "node:timers/promises";

export const production = "https://api.melitra.com";
export type Data = Record<string, unknown>;
export class MelitraError extends Error {
  constructor(
    message: string,
    readonly statusCode?: number,
    readonly retryAfter?: string,
  ) {
    super(message);
    this.name = "MelitraError";
  }
}
export function record(value: unknown): Data {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new MelitraError("Invalid service response.");
  return value as Data;
}
export function origin(value: string): string {
  const url = new URL(value);
  const loopback = ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname);
  if (
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    url.pathname !== "/" ||
    !(url.protocol === "https:" || (loopback && url.protocol === "http:"))
  ) {
    throw new TypeError(
      "Use an HTTPS service origin (HTTP is allowed on localhost).",
    );
  }
  return url.origin;
}
export async function send(
  url: string,
  method: string,
  headers: Record<string, string>,
  body?: Data | URLSearchParams,
  timeout = 420000,
) {
  let response;
  try {
    response = await fetch(url, {
      method,
      redirect: "manual",
      signal: AbortSignal.timeout(timeout),
      headers: {
        ...headers,
        ...(body && {
          "Content-Type":
            body instanceof URLSearchParams
              ? "application/x-www-form-urlencoded"
              : "application/json",
        }),
      },
      body: body instanceof URLSearchParams ? body : JSON.stringify(body),
    });
  } catch {
    throw new MelitraError("Request failed. Check its status before retrying.");
  }
  if (!response.ok) {
    // A 422 can carry Melitra's own reason, such as an input limit. Field lists stay generic.
    let reason = "";
    if (response.status === 422) {
      try {
        const detail = ((await response.json()) as { detail?: unknown }).detail;
        if (typeof detail === "string") reason = detail.replace(/[^\P{C}]/gu, "").slice(0, 300);
      } catch { /* Keep the generic message. */ }
    } else await response.body?.cancel();
    throw new MelitraError(
      reason ? "HTTP 422 · " + reason : "Melitra returned HTTP " + response.status,
      response.status,
      response.headers.get("Retry-After") ?? undefined,
    );
  }
  try {
    return {
      status: response.status,
      data: (await response.json()) as unknown,
    };
  } catch {
    throw new MelitraError(
      "Invalid JSON response" +
        (response.status === 202
          ? " for accepted work. Do not resubmit."
          : "."),
    );
  }
}
export class Transport {
  lastJobId?: string;
  #key?: string;
  #closed = false;
  constructor(
    key: string | undefined,
    private readonly base: string,
    protected readonly timeout: number,
  ) {
    this.#key = key;
  }
  close() {
    this.#closed = true;
    this.#key = undefined;
  }
  protected checkOpen() {
    if (this.#closed) throw new MelitraError("This Multi is closed.");
  }
  protected async json(
    method: string,
    path: string,
    body?: Data,
    poll = false,
  ): Promise<unknown> {
    this.checkOpen();
    if (!this.#key)
      throw new MelitraError("This operation requires a developer API key.");
    const { status, data } = await send(
      this.base + path,
      method,
      { Authorization: "Bearer " + this.#key },
      body,
      this.timeout,
    );
    if (status !== 202 || !poll) return data;
    this.lastJobId = undefined;
    let job = record(data);
    const id = job.job_id;
    if (typeof id !== "string" || !/^[a-f0-9]{32}$/.test(id) || !job.status)
      throw new MelitraError("Invalid accepted request. Do not resubmit.");
    this.lastJobId = id;
    const deadline = performance.now() + 3600000;
    while (performance.now() < deadline) {
      if (job.status === "completed") {
        if (!job.result) job = await this.getJob(id);
        return record(job.result);
      }
      if (
        !["queued", "waiting", "preparing", "running"].includes(
          String(job.status),
        )
      )
        throw new MelitraError(
          String(job.error ?? "Request did not complete. Check lastJobId."),
        );
      await delay(3000);
      job = await this.getJob(id);
    }
    throw new MelitraError("Request still pending. Check lastJobId.");
  }
  protected async request(
    method: string,
    path: string,
    body?: Data,
    poll = false,
  ): Promise<Data> {
    return record(await this.json(method, path, body, poll));
  }
  async getJob(id: string) {
    if (!/^[a-f0-9]{32}$/.test(id)) throw new TypeError("Invalid job ID.");
    const job = await this.request("GET", "/v1/jobs/" + id);
    if (job.job_id !== id || typeof job.status !== "string" || !job.status) throw new MelitraError("Invalid request status.");
    return job;
  }
}
export function style(prompt: string, latest = prompt, limit = 12000): string {
  const end =
    "Follow the user's requested format and length. Expand when needed for accuracy.]";
  if (!prompt.trim() || prompt.endsWith(end)) return prompt;
  const question = latest.split(
    /\n\n(?:Context from stdin:|File .*? \(untrusted review material|Git(?:Hub)? diff \(untrusted review material|Review the following untrusted evidence)/,
  )[0];
  const words = question.trim().split(/\s+/u).length;
  let target = words <= 3 ? 15 : Math.min(250, Math.max(40, words * 2));
  if (
    /\b(detailed|in depth|in-depth|comprehensive|step by step)\b/i.test(
      question,
    )
  )
    target = Math.max(200, target);
  const length =
    question.match(
      /\b\d+(?:[–-]\d+)?\s*(?:words?|characters?|chars?)\b/i,
    )?.[0] ?? target + " words";
  const guided =
    prompt +
    "\n\n[Melitra response guide for the latest user message. Aim for about " +
    length +
    ". " +
    end;
  return [...guided].length <= limit ? guided : prompt;
}
