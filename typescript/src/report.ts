import { record, MelitraError, type Data } from "./http.js";
export interface ReviewItem extends Data {
  id: string;
  text: string;
}
const aliases: Record<string, string> = {
  neutral: "coachable_moment",
  needs_attention: "needs_improvement",
  what_worked_well: "praise",
};
function item(value: unknown): ReviewItem {
  const i = record(value);
  if (typeof i.id !== "string" || typeof i.text !== "string")
    throw new MelitraError("Invalid review item.");
  const key = String(i.classification ?? "coachable_moment");
  const classification = aliases[key] ?? key;
  if (
    ![
      "coachable_moment",
      "needs_improvement",
      "praise",
      "policy_violation",
      "unknown",
    ].includes(classification)
  )
    throw new MelitraError("Invalid classification.");
  return { ...i, id: i.id, text: i.text, classification };
}
export class Report {
  #data: Data;
  constructor(
    data: Data,
    private readonly submit: (path: string, body: Data) => Promise<Data>,
  ) {
    if (
      typeof data.id !== "string" ||
      !/^report_[a-f0-9]{32}$/.test(data.id) ||
      !Number.isInteger(data.revision) ||
      !Array.isArray(data.comments) ||
      !Array.isArray(data.next_steps)
    )
      throw new MelitraError("Invalid review.");
    this.#data = structuredClone({
      ...data,
      summary: item(data.summary),
      comments: data.comments.map(item),
      next_steps: data.next_steps.map(item),
    });
  }
  get id() {
    return this.#data.id as string;
  }
  get summary() {
    return structuredClone(this.#data.summary) as ReviewItem;
  }
  get comments() {
    return structuredClone(this.#data.comments) as ReviewItem[];
  }
  get nextSteps() {
    return structuredClone(this.#data.next_steps) as ReviewItem[];
  }
  get submittedAt() {
    return this.#data.submitted_at as string | undefined;
  }
  get bookmarkIds() {
    return structuredClone(this.#data.bookmark_ids ?? []) as string[];
  }
  get lastFeedback() {
    return structuredClone(this.#data.last_feedback) as
      | Record<string, string>
      | undefined;
  }
  get feedbackComplete() {
    return this.#data.submission_status === "submitted_for_training";
  }
  get feedbackCompletedAt() {
    return this.#data.feedback_completed_at as string | undefined;
  }
  toJSON() {
    return structuredClone(this.#data);
  }
  toString() {
    return [
      "Summary",
      this.summary.text,
      "",
      "Comments",
      ...this.comments.map((i) => i.text),
      "",
      "Next steps",
      ...this.nextSteps.map((i) => i.text),
    ].join("\n");
  }
  async calibrate(changes: Data) {
    const result = await this.submit(
      "/v1/reviews/" + this.id + "/calibrations",
      { ...changes, revision: this.#data.revision },
    );
    const updated = new Report(record(result.report), this.submit);
    if (updated.id !== this.id)
      throw new MelitraError("Calibration returned a different report.");
    this.#data = updated.#data;
    return this;
  }
}
