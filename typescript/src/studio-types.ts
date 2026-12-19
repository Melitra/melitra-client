export interface StudioWorkspace {
  id: string;
  name: string;
  created_at: number;
  message: string;
  evaluation_model: Record<string, string>;
}

export interface StudioArtifact {
  id: string;
  workspace_id: string;
  name: string;
  text: string;
  revision: string;
  annotations: Record<string, unknown>[];
  message: string;
}

export type BuildStatus =
  | "queued"
  | "drafting"
  | "awaiting_review"
  | "evaluation_queued"
  | "evaluating"
  | "completed"
  | "failed";

export interface _BuildReviewFields {
  next_action?: Record<string, string>;
  draft_sequence?: number;
  approved_revision?: string;
  approved_at?: number;
}

export interface StudioBuild extends _BuildReviewFields {
  id: string;
  workspace_id: string;
  artifact: StudioArtifact;
  status: BuildStatus;
  stage: string;
  message: string;
  updated_at: number;
  revision: string | null;
  draft: Record<string, unknown> | null;
  scorecard: Record<string, unknown> | null;
  events: Record<string, unknown>[];
}

export interface ConstitutionDraft {
  workspace_id: string;
  artifact_id: string | null;
  revision: string | null;
  fields: Record<string, string>;
}

export interface _ConstitutionFieldFlags {
  first_run?: boolean;
}

export interface ConstitutionField extends _ConstitutionFieldFlags {
  id: string;
  label: string;
  instruction: string;
  placeholder: string;
}

export interface ConstitutionSection {
  id: string;
  title: string;
  guidance: string;
  fields: ConstitutionField[];
}

export interface ConstitutionTemplate {
  schema: string;
  editable_in: string[];
  supports_pinning: boolean;
  sections: ConstitutionSection[];
}

export interface PinnedConstitution {
  workspace_id: string;
  draft_revision: string;
  constitution_id: string;
}
