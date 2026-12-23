// Deliberately distinct from production copy: the CLI must render the service response.
export function guideFixture(profile) {
  return {version: 1, profile, discovery: "Fixture source selection.", summary: "Fixture summary.",
    implementation: "Fixture implementation instructions.",
    questions: profile === "webdev" ? [
      {id: "style", label: "Desired visual aesthetic", question: "Which visual direction?", example: "Neon lights"},
      {id: "audience", label: "Audience", question: "Who will use it?", example: "Mobile visitors"},
    ] : []};
}
