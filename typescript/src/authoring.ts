import { Transport, style, type Data, record } from "./http.js";
import type {
  StudioWorkspace,
  StudioBuild,
  StudioArtifact,
  ConstitutionTemplate,
  ConstitutionDraft,
  PinnedConstitution,
} from "./studio-types.js";
const base = "/v1/builder/";
function id(value: string) {
  if (!/^[a-z]+_[0-9a-f]{32}$/.test(value))
    throw new TypeError("Invalid Studio ID.");
  return value;
}
function workspace(key: string) {
  return base + "workspaces/" + id(key);
}
function runPath(key: string) {
  return base + "runs/" + id(key);
}
function constitution(key: string, artifact?: string, pin = false) {
  return (
    workspace(key) +
    "/constitution-draft" +
    (pin ? "/pin" : "") +
    (artifact ? "?artifact_id=" + id(artifact) : "")
  );
}
function tenantId(value: string) {
  if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(value))
    throw new TypeError("Invalid tenant.");
  return value;
}
function calibrationPath(tenant: string, baseline: string) {
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}$/.test(baseline))
    throw new TypeError("Invalid baseline.");
  return "/v1/workbench/" + tenantId(tenant) + "/calibration/" + baseline;
}
export abstract class Authoring extends Transport {
  protected abstract readonly name: string;
  private async studio<T>(
    method: string,
    path: string,
    body?: Data,
  ): Promise<T> {
    return (await this.request(method, path, body)) as T;
  }
  scaffold() {
    return this.request("POST", base + "scaffold", { name: this.name });
  }
  bootstrap() {
    return this.studio<StudioWorkspace>("POST", base + "workspaces", {
      name: this.name,
    });
  }
  addArtifact(
    ws: string,
    options: { name: string; text: string; requestId: string },
  ) {
    return this.studio<StudioArtifact>("POST", workspace(ws) + "/artifacts", {
      name: options.name,
      text: options.text,
      request_id: options.requestId,
    });
  }
  getArtifact(key: string) {
    return this.studio<StudioArtifact>("GET", base + "artifacts/" + id(key));
  }
  updateArtifact(
    key: string,
    options: {
      revision: string;
      name: string;
      text: string;
      annotations: Data[];
    },
  ) {
    return this.studio<StudioArtifact>(
      "PUT",
      base + "artifacts/" + id(key),
      options,
    );
  }
  getConstitutionTemplate() {
    return this.studio<ConstitutionTemplate>(
      "GET",
      base + "constitution-template",
    );
  }
  getConstitutionDraft(ws: string, artifactId?: string) {
    return this.studio<ConstitutionDraft>("GET", constitution(ws, artifactId));
  }
  updateConstitutionFields(
    ws: string,
    options: {
      revision: string | null;
      fields: Record<string, string | null>;
      artifactId?: string;
    },
  ) {
    return this.studio<ConstitutionDraft>(
      "PATCH",
      constitution(ws, options.artifactId),
      { revision: options.revision, fields: options.fields },
    );
  }
  pinConstitutionDraft(ws: string, revision: string, artifactId?: string) {
    return this.studio<PinnedConstitution>(
      "POST",
      constitution(ws, artifactId, true),
      { revision },
    );
  }
  registerConstitution(ws: string, text: string) {
    return this.request("POST", workspace(ws) + "/constitutions", { text });
  }
  build(
    ws: string,
    artifactId: string,
    options: {
      artifactRevision: string;
      requestId: string;
      constitutionId?: string;
    },
  ) {
    return this.studio<StudioBuild>("POST", workspace(ws) + "/runs", {
      artifact_id: id(artifactId),
      artifact_revision: options.artifactRevision,
      request_id: options.requestId,
      constitution_id: options.constitutionId && id(options.constitutionId),
    });
  }
  getBuild(run: string) {
    return this.studio<StudioBuild>("GET", runPath(run));
  }
  editBuild(
    run: string,
    options: { revision: string; stage: "rubrics" | "draft"; records: Data[] },
  ) {
    return this.studio<StudioBuild>("PATCH", runPath(run) + "/draft", options);
  }
  approveBuild(run: string, revision: string) {
    return this.studio<StudioBuild>("POST", runPath(run) + "/approve", {
      revision,
    });
  }
  reviseBuild(run: string, revision: string) {
    return this.studio<StudioBuild>("POST", runPath(run) + "/revise", {
      revision,
    });
  }
  getScorecard(run: string) {
    return this.request("GET", runPath(run) + "/scorecard");
  }
  tryEvaluatedMulti(run: string, revision: string, prompt: string) {
    return this.request("POST", runPath(run) + "/try", {
      revision,
      prompt: style(prompt),
    });
  }
  tryEvaluatedAmp = this.tryEvaluatedMulti;
  listMyAmps() {
    return this.request("GET", base + "amps");
  }
  async listMyMultis() {
    const result = await this.listMyAmps();
    return { ...result, multis: result.amps };
  }
  publishAmp(
    key: string,
    options: { generation: number; runId: string; revision: string },
  ) {
    return this.request("POST", base + "amps/" + id(key) + "/versions", {
      generation: options.generation,
      run_id: options.runId,
      revision: options.revision,
    });
  }
  publishMulti(
    key: string,
    options: { generation: number; runId: string; revision: string },
  ) {
    return this.publishAmp(id(key).replace(/^multi_/, "amp_"), options);
  }
  invokeMulti(key: string, prompt: string, version?: string) {
    return this.request("POST", "/v1/multis/" + id(key) + "/invoke", {
      prompt: style(prompt),
      version,
    });
  }
  invokeAmp(key: string, prompt: string, version?: string) {
    return this.request("POST", base + "amps/" + id(key) + "/invoke", {
      prompt: style(prompt),
      version,
    });
  }
  calibrate(
    tenant: string,
    baseline: string,
    options: { evidenceIds: string[]; requestId: string },
  ) {
    return this.request("POST", calibrationPath(tenant, baseline), {
      selected: options.evidenceIds,
      request_id: options.requestId,
    });
  }
  async calibrationEvidence(tenant: string, baseline: string) {
    const rows = await this.json("GET", calibrationPath(tenant, baseline));
    if (!Array.isArray(rows)) throw new Error("Invalid calibration evidence.");
    return rows.map((row) => {
      const { id, source } = record(row);
      if (typeof id !== "string" || typeof source !== "string")
        throw new Error("Invalid calibration evidence.");
      return { id, source };
    });
  }
  getCalibration(tenant: string, job: string) {
    if (!/^[a-f0-9]{32}$/.test(job)) throw new TypeError("Invalid job ID.");
    return this.request(
      "GET",
      "/v1/workbench/" + tenantId(tenant) + "/jobs/" + job,
    );
  }
}
