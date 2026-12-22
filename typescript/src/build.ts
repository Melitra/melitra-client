import { uploadBuildSources } from "./build-sources.js";
import { builder } from "./access.js";
import { record, type Data } from "./http.js";
const stageNames: Record<string, string> = {
  sources: "awaiting_sources",
  interview: "awaiting_answers",
  preview: "ready_for_vibe",
};
export async function authorize(stage = "login") {
  const access = record(await builder("/v1/studio/access?stage=" + stage));
  if (
    access.authorized !== true ||
    !["own", "melitra"].includes(String(access.compute_mode))
  )
    throw new Error("Run melitra login and select a compute mode.");
  if (stage === "sources" && access.compute_mode !== "melitra")
    throw new Error("Continue with the Builder plugin for own compute.");
}
function rows(value: unknown) {
  if (!Array.isArray(value)) throw new Error("Invalid Studio listing.");
  return value.map(record);
}
export async function buildStep(
  step: string | undefined,
  name: string | undefined,
  files: string[] = [],
  maxCredits = 0,
): Promise<Data> {
  if (
    !step ||
    ![
      "list",
      "create",
      "sources",
      "status",
      "scorecard",
      "share",
      "install-share",
    ].includes(step)
  )
    throw new Error("Unsupported build step.");
  if (step !== "list" && !name?.trim())
    throw new Error("Supply a workspace name.");
  await authorize(step === "sources" ? "sources" : "login");
  const balance = record(await builder("/v1/studio/credits"));
  if (balance.plan === "free")
    throw new Error(
      "Building a Multi needs Basic. Use melitra templates to ask a pre-built Multi.",
    );
  const workspaces = rows(await builder("/workspaces"));
  if (step === "list") return { workspaces };
  const matches = workspaces.filter((r) => r.name === name || r.id === name);
  if (matches.length > 1) throw new Error("Select a workspace ID.");
  if (!matches.length && step !== "create")
    throw new Error("Create the workspace with melitra build create NAME.");
  const ws = matches[0] ?? record(await builder("/workspaces", { name }));
  if (typeof ws.id !== "string" || !/^ws_[a-f0-9]{32}$/.test(ws.id))
    throw new Error("Invalid workspace ID.");
  const result: Data = {
    workspace_id: ws.id,
    name: ws.name,
    multi_id: ws.multi_id ?? ws.id.replace(/^ws_/, "multi_"),
  };
  if (step === "create") return result;
  const inventory = rows(
    await builder("/workspaces/" + ws.id + "/artifacts"),
  );
  if (step === "sources") return uploadBuildSources(ws, inventory, files, maxCredits);
  const artifacts = inventory.filter((r) => r.name === "amp-companion.json");
  if (
    artifacts.length !== 1 ||
    !/^artifact_[a-f0-9]{32}$/.test(String(artifacts[0].id))
  )
    throw new Error("Select the intended build in Studio.");
  const path = "/artifacts/" + artifacts[0].id;
  const artifact = record(await builder(path));
  const plan = record(JSON.parse(String(artifact.text)));
  if (plan.archived || plan.status === "working")
    throw new Error("Check the archived or processing build in Studio.");
  const web = record(plan.web ?? {});
  const state =
    plan.stage === "scorecard"
      ? plan.scorecard
        ? "scorecard_ready"
        : web.cases
          ? "ready_to_evaluate"
          : "ready_to_draft"
      : (stageNames[String(plan.stage)] ?? plan.stage);
  Object.assign(result, {
    stage: plan.stage,
    state,
    revision: artifact.revision,
    credits: balance,
  });
  if (step !== "status") {
    if (!plan.scorecard) throw new Error("Complete evaluations first.");
    if (step === "scorecard") {
      const score = record(await builder(path + "?scorecard_status=1"));
      if (score.revision !== artifact.revision)
        throw new Error("Build changed. Reload the scorecard.");
      Object.assign(result, {
        scorecard: plan.scorecard,
        reward: score.scorecard_reward,
      });
    } else
      result.studio_url =
        "https://melitra.com/studio/?unified=1&ide=1&layout=sessions&constitutionStage=interview&candidate=multi&focus=stage&resultArtifact=" +
        artifacts[0].id;
  }
  return result;
}
