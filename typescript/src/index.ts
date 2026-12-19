import { createHash } from "node:crypto";
import { Authoring } from "./authoring.js";
import {
  select,
  savedToken,
  invokeSaved,
  type Installation,
} from "./access.js";
import { MelitraError, origin, production, style, type Data } from "./http.js";
import { Report } from "./report.js";
export { MelitraError, Report };
export type { ReviewItem } from "./report.js";
export type * from "./studio-types.js";
export { run } from "./commands.js";
export interface MultiOptions {
  apiKey?: string;
  baseURL?: string;
  timeout?: number;
  variant?: "multi" | "amp" | "vanilla";
}
export interface Response {
  text: string;
  requestId?: string;
  model?: string;
  configurationVersion?: string;
  conversationId?: string;
  releaseId?: string;
  multiId?: string;
  revisionId?: string;
}
export class Multi extends Authoring {
  #saved?: Installation;
  #principal?: string;
  #messages: { role: string; content: string }[] = [];
  #conversation?: string;
  #busy = false;
  #vanilla: boolean;
  constructor(
    protected readonly name: string,
    options: MultiOptions = {},
  ) {
    if (typeof name !== "string" || !name.trim() || [...name].length > 100)
      throw new TypeError("Provide a Multi name or ID.");
    const key = options.apiKey ?? process.env.MELITRA_API_KEY;
    const saved = options.apiKey === undefined ? select(name) : undefined;
    if (
      saved &&
      (options.baseURL !== undefined || options.variant === "vanilla")
    )
      throw new TypeError(
        "Pass apiKey explicitly for a custom origin or vanilla mode.",
      );
    if (!saved && (!key || /\s/.test(key)))
      throw new MelitraError(
        "Install shared access or supply a developer API key.",
      );
    const timeout = options.timeout ?? 420000;
    if (!Number.isSafeInteger(timeout) || timeout < 1 || timeout > 2147483647)
      throw new TypeError("Invalid timeout in milliseconds.");
    if (!["multi", "amp", "vanilla"].includes(options.variant ?? "multi"))
      throw new TypeError("Invalid variant.");
    super(
      saved ? undefined : key,
      saved
        ? production
        : origin(options.baseURL ?? process.env.MELITRA_BASE_URL ?? production),
      timeout,
    );
    this.#saved = saved;
    this.#vanilla = options.variant === "vanilla";
  }
  async listMultis() {
    const result = await this.request("GET", "/v1/multis");
    if (!Array.isArray(result.multis))
      throw new MelitraError("Invalid Multi discovery response.");
    return result;
  }
  async listAmps() {
    let result;
    try {
      result = await this.request("GET", "/v1/amps");
    } catch (e) {
      if (!(e instanceof MelitraError && e.statusCode === 404)) throw e;
      const { mentors, ...other } = await this.request("GET", "/v1/mentors");
      result = { ...other, amps: mentors };
    }
    if (!Array.isArray(result.amps))
      throw new MelitraError("Invalid Multi discovery response.");
    return result;
  }
  async ask(prompt: string): Promise<Response> {
    this.checkOpen();
    if (this.#busy)
      throw new MelitraError("Wait for the current ask to finish.");
    if (
      typeof prompt !== "string" ||
      !prompt.trim() ||
      [...prompt].length > 100000
    )
      throw new TypeError("Invalid prompt.");
    const messages = [...this.#messages, { role: "user", content: prompt }];
    this.#busy = true;
    try {
      let data: Data;
      if (this.#saved) {
        const token = savedToken(this.#saved.id);
        const principal = createHash("sha256").update(token).digest("hex");
        if (this.#principal && principal !== this.#principal)
          throw new MelitraError(
            "Saved access changed. Start a new conversation.",
          );
        this.#principal = principal;
        const question = this.#messages.length
          ? "Continue this conversation and answer the latest user message.\n" +
            JSON.stringify(messages)
          : prompt;
        if ([...question].length > 12000)
          throw new MelitraError("Conversation limit reached.");
        data = await invokeSaved(
          this.#saved,
          token,
          style(question, prompt),
          this.timeout,
        );
      } else {
        const previous = this.#messages.reduce(
          (sum, m) => sum + [...m.content].length,
          0,
        );
        if (messages.length > 100 || previous + [...prompt].length > 100000)
          throw new MelitraError("Conversation limit reached.");
        data = await this.request(
          "POST",
          "/v1/chat",
          {
            configuration: this.name,
            variant: this.#vanilla ? "vanilla" : "multi",
            messages: [
              ...this.#messages,
              {
                role: "user",
                content: this.#vanilla
                  ? prompt
                  : style(prompt, prompt, 100000 - previous),
              },
            ],
            conversation_id: this.#conversation,
          },
          true,
        );
        for (const k of ["request_id", "model", "configuration_version"])
          if (typeof data[k] !== "string" || !data[k])
            throw new MelitraError("Invalid chat response.");
        if (this.#conversation && this.#conversation !== data.conversation_id)
          throw new MelitraError("Invalid conversation ID.");
      }
      if (typeof data.response !== "string" || !data.response.trim())
        throw new MelitraError("Invalid chat response.");
      const field = (key: string) => {
        const v = data[key];
        if (v == null) return undefined;
        if (typeof v !== "string" || !v)
          throw new MelitraError("Invalid response field: " + key);
        return v;
      };
      const reply = {
        text: data.response,
        requestId: field("request_id"),
        model: field("model"),
        configurationVersion: field("configuration_version"),
        conversationId: field("conversation_id"),
        releaseId: field("release_id"),
        multiId: field("multi_id"),
        revisionId: field("revision_id"),
      };
      if (!this.#vanilla) {
        this.#messages = [
          ...messages,
          { role: "assistant", content: reply.text },
        ];
        this.#conversation = reply.conversationId;
      }
      return reply;
    } finally {
      this.#busy = false;
    }
  }
  chat(prompt: string) {
    return this.ask(prompt);
  }
  private async report(path: string, body?: Data) {
    return new Report(
      await this.request(body ? "POST" : "GET", path, body, true),
      (p, b) => this.request("POST", p, b, true),
    );
  }
  review(input: string, { edit = false } = {}) {
    if (
      !input?.trim() ||
      [...input].length > 4000000 ||
      typeof edit !== "boolean"
    )
      throw new TypeError("Invalid review input.");
    return this.report("/v1/reviews", { multi_id: this.name, input, edit });
  }
  reviewBatch(
    calls: { title: string; text: string }[],
    { title = "Batch review", focus = "" } = {},
  ) {
    if (
      !Array.isArray(calls) ||
      !calls.length ||
      calls.length > 10 ||
      calls.some((c) => !c?.title?.trim() || !c?.text?.trim())
    )
      throw new TypeError("Provide 1–10 named artifacts.");
    return this.report("/v1/reviews/batch", {
      multi_id: this.name,
      calls,
      title,
      focus,
    });
  }
  getReview(id: string) {
    if (!/^report_[a-f0-9]{32}$/.test(id))
      throw new TypeError("Invalid report ID.");
    return this.report("/v1/reviews/" + id);
  }
  importReview(review: Data) {
    return this.report("/v1/reviews/import", {
      ...review,
      multi_id: this.name,
    });
  }
  close() {
    if (this.#busy)
      throw new MelitraError("Wait for the current ask to finish.");
    this.#messages = [];
    this.#principal = undefined;
    super.close();
  }
}
type LegacyOptions = Omit<MultiOptions, "variant"> & {
  variant?: MultiOptions["variant"] | "mentor";
};
export class Amp extends Multi {
  constructor(name: string, options: LegacyOptions = {}) {
    super(name, {
      ...options,
      variant: options.variant === "mentor" ? "multi" : options.variant,
      apiKey: options.apiKey ?? process.env.MELITRA_API_KEY ?? "",
    });
  }
}
export class Mentor extends Amp {
  constructor(name: string, options: LegacyOptions = {}) {
    super(name, { timeout: 120000, ...options });
  }
}
export function multi(name: string, options?: MultiOptions) {
  return new Multi(name, options);
}
