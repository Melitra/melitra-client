import { requestSections } from "./reply.js";
import { attachLinks, githubDiff } from "./github.js";
import { askBoard } from "./multiplayer.js";
import { settings } from "./settings.js";
import { authorize, buildStep } from "./build.js";
import { attach, type ReviewInput } from "./context.js";
import { randomUUID } from "node:crypto";
import {
  builder,
  grant,
  installations,
  install,
  forget,
  select,
  savedToken,
  invokeSaved,
} from "./access.js";
import { record, style, type Data } from "./http.js";
import { installPlugin } from "./plugin.js";
export interface RunOptions {
  formatted?: boolean;
  board?: string;
  maxCredits?: number;
  synthesize?: string;
  pr?: string;
  commit?: string;
  files?: string[];
  website?: string;
  diff?: boolean;
  previewOnly?: boolean;
  prompt?: string;
  stdin?: string;
  multiName?: string;
  plugin?: string;
  onEvent?: (event: Data) => void;
}
export async function hostedMultis() {
  const catalog = record(await builder("/companion-amps"));
  if (!Array.isArray(catalog.amps))
    throw new Error("Invalid template catalog.");
  return catalog.amps
    .map(record)
    .filter((r) => r.available && (r.kind === "owned" || (r.kind === "template" && r.published)))
    .map((r) => {
      if (
        typeof r.name !== "string" ||
        typeof r.id !== "string" ||
        !/^skill_[a-f0-9]{32}$/.test(r.id)
      )
        throw new Error("Invalid template.");
      return {
        kind: String(r.kind),
        name: r.name,
        revision_id: r.id,
        description: r.description,
        suggested_prompt:
          typeof r.suggested_prompt === "string"
            ? r.suggested_prompt
            : undefined,
      };
    });
}
export async function templates() {
  return (await hostedMultis()).filter((row) => row.kind === "template");
}
export async function askTemplate(
  name: string,
  question: string,
  formatted = false,
  files?: string[],
  websiteUrl?: string,
) {
  const rows = (await hostedMultis()).filter(
    (r) =>
      r.name.toLowerCase() === name.toLowerCase() || r.revision_id === name,
  );
  if (rows.length !== 1)
    throw new Error("Choose a template from melitra templates.");
  const context = attach(websiteUrl ? question : await attachLinks(question), files);
  const row = rows[0];
  const answer = await invokeTemplate(row, context.question, formatted, context.attachment, websiteUrl);
  return {...answer, reviewer: {name:row.name, revision_id:row.revision_id, kind:row.kind}} as Data;
}
export async function invokeTemplate(
  row: Awaited<ReturnType<typeof templates>>[number],
  question: string,
  formatted = false,
  attachment?: ReviewInput,
  websiteUrl?: string,
) {
  if (!question.trim() || [...question].length > 12000)
    throw new Error("Provide a question of at most 12,000 characters.");
  process.stderr.write("This request uses one of your Melitra credits.\n");
  const uuid = () => randomUUID().replaceAll("-", "");
  return record(
    await builder("/companion-amps/" + row.revision_id + "/invoke", {
      prompt: style(formatted ? requestSections(question) : question, question),
      request_id: uuid(),
      session_id: uuid(),
      published_template_only: row.kind !== "owned",
      ...(websiteUrl && { website_url: websiteUrl }),
      ...(attachment && { attachment }),
    }),
  );
}
export class InputRequired extends Error {}
export async function run(
  command: string,
  step?: string,
  name?: string,
  options: RunOptions = {},
): Promise<Data> {
  const emit = (event: string, fields: Data = {}) =>
    options.onEvent?.({ event, ...fields });
  emit("started", { command, step: step ?? null });
  let result: Data;
  if (command === "list") {
    const rows = new Map<string, Data>(
      installations().map((row) => [row.id, { ...row }]),
    );
    for (const row of grant() ? await hostedMultis() : []) {
      rows.set(row.revision_id, {
        ...rows.get(row.revision_id),
        name: row.name,
        revision_id: row.revision_id,
        description: row.description,
        id: row.revision_id,
        kind: row.kind,
        payer: "caller",
      });
    }
    const multis = [...rows.values()];
    result = { multis, amps: multis.map(({ id, name }) => ({ id, name })) };
  } else if (command === "use" && step === "list") {
    result = {
      ids: installations()
        .map((i) => i.id)
        .sort(),
    };
  } else if (command === "use" && step === "forget" && name) {
    forget(name);
    result = { removed: name };
  } else if (command === "use" && step === "access") {
    if (options.plugin) {
      if (name || options.stdin)
        throw new Error("Supply only one access source.");
      result = { id: await installPlugin(options.plugin, options.multiName) };
    } else {
      if (!options.stdin)
        throw new InputRequired("Pipe a token into melitra use access.");
      let token = options.stdin.trim();
      if (!name) {
        const sep = token.indexOf(".");
        if (sep < 0) throw new Error("Expected ID.token.");
        name = token.slice(0, sep);
        token = token.slice(sep + 1);
      }
      result = { id: install(name, token, options.multiName) };
    }
  } else if (command === "ask" || (command === "use" && step === "request")) {
    let question =
      !options.prompt || options.prompt === "-"
        ? options.stdin
        : options.prompt +
          (options.stdin ? "\n\nContext from stdin:\n" + options.stdin : "");
    if (!question?.trim() || [...question].length > 12000)
      throw new InputRequired(
        "Supply a question of at most 12,000 characters.",
      );
    if (command === "ask") {
      if (options.pr || options.commit) {
        if (
          (options.pr && options.commit) ||
          options.diff ||
          options.stdin !== undefined
        )
          throw new Error("Choose a single GitHub change or local diff.");
        question = await githubDiff(
          question,
          (options.pr ?? options.commit)!,
          options.pr ? "pr" : "commit",
        );
      } else if (!options.website) {
        question = await attachLinks(question);
      }
      if ([...question].length > 12000)
        throw new Error("Question and context exceed 12,000 characters.");
    }
    let attachment: ReviewInput | undefined;
    if (options.files?.length || options.diff) {
      if (options.stdin !== undefined)
        throw new Error("Use file and diff context separately from stdin.");
      ({ question, attachment } = attach(question, options.files, options.diff));
    }
    if (options.previewOnly) {
      emit("completed", { command, step: "preview" });
      return { prompt: style(question), cost: 0, ...(options.website ? { website_url: options.website } : {}) };
    }
    if (options.board) {
      if (command !== "ask" || name)
        throw new Error("Use --multiplayer with ask and omit --multi.");
      result = await askBoard(
        options.board,
        question,
        options.maxCredits ?? 0,
        options.synthesize,
        options.onEvent,
        attachment,
      );
      emit("completed", { command, step: step ?? null });
      return result;
    }
    const item = select(
      name ?? (command === "ask" ? settings().amp : undefined),
    );
    if (!item)
      throw new InputRequired("Select an installed Multi with melitra list.");
    const token = savedToken(item.id);
    const cost = { payer: "creator", credits: item.revision_id ? 1 : 2 };
    emit("request_started", cost);
    result = await invokeSaved(
      item,
      token,
      style(options.formatted ? requestSections(question) : question, question),
      450000,
      options.website,
      attachment,
    );
    if (typeof result.response !== "string" || !result.response.trim())
      throw new Error("Invalid shared response.");
    emit("request_completed", cost);
  } else if (command === "credits") {
    await authorize();
    result = record(await builder("/v1/studio/credits"));
  } else if (command === "build") {
    result = await buildStep(step, name, options.files, options.maxCredits);
  } else
    throw new Error("Unsupported command or arguments. Run melitra --help.");
  emit("completed", { command, step: step ?? null });
  return result;
}
