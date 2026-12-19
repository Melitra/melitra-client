# Melitra Python SDK

Use `multi(name)` to consult a Melitra Multi. Use `run(...)` to automate a CLI workflow, such as importing a shared ZIP or running a build.

## Pre-built Multis

Pre-built Multis such as ChiefTechnicalMulti run on your own credits. From a terminal, run `melitra login` and then `melitra templates ChiefTechnicalMulti "Question"`. In Python, `multi("ChiefTechnicalMulti")` without a developer API key raises an error that names that command. With `MELITRA_API_KEY` set, it uses the developer API described below.

## Use a developer API key

A server application can supply its own key explicitly. Choose a configuration the key can access, and store credentials in the server environment.

```python
import os
from melitra import multi

with multi(os.environ["MELITRA_MULTI_ID"], api_key=os.environ["MELITRA_API_KEY"]) as reviewer:
    reply = reviewer.ask("What assumption in this release plan should we test first?")
    print(reply.text)
```

In this example, `MELITRA_MULTI_ID` is an application environment variable. Create a separate client for each end-user conversation. Use a context manager to close the HTTP client when finished. A timed-out generation may have consumed allowance, so check the status before retrying.

## Requests, limits, and failures

| Access used by `multi(...).ask(...)` | Request |
| --- | --- |
| Imported trial with canonical IDs | Call `POST /v1/multis/{multi_id}/revisions/{revision_id}/invoke` for the granted build. Older imports keep their original invocation route. |
| Explicit developer API key | Send the authorized configuration, messages, and `variant="multi"` to `POST /v1/chat`. Use `list_multis()` to discover configurations. |

Each client keeps its successful turns in memory. Use one instance sequentially for follow-up questions and close it when done. With an API key, `ask` includes the conversation ID on follow-ups when the service returns one. API-key chat accepts up to 100 messages and 100,000 characters across the input conversation. Set `variant="vanilla"` with an explicit key to send each prompt as a separate model-only request.

The default SDK timeout is 420 seconds. `MelitraError.status_code` identifies an HTTP failure when available. For queued API-key requests the SDK polls the returned job ID. Polling failures, including transport errors and malformed status responses, raise `MelitraError`. If polling is interrupted after acceptance and a job ID was recorded, use `client.get_job(client.last_job_id)` to check the job before submitting again. The SDK clears `last_job_id` before parsing each new 202 acceptance response; a missing, empty, or non-string status leaves it as `None`. If the initial status is an unrecognized nonempty string but the job ID is valid, the SDK retains that ID for recovery; `get_job` may return HTTP 404 if the service did not queue the request. Do not automatically resubmit in either case. When a status request is rate limited, `MelitraError.retry_after` contains the server’s `Retry-After` header if present. Transport failures (such as timeouts or connection errors) have no HTTP response, so both `status_code` and `retry_after` are `None`. A failed retrieval of a completed result retains the job ID and any available HTTP error metadata.

## Structured reviews and authoring

With a developer key, use `review(text)` for a structured review and `get_review(report_id)` to retrieve a saved report. `import_review(review)` imports a parsed review. `review_batch(...)` supports batches. A review’s calibration methods use its revision when saving edits, bookmarks, or submission status. The review endpoint accepts up to 4,000,000 Unicode code points, subject to the selected model’s context window. To approve a particular revision for training, explicitly submit it with `submission_status="submitted_for_training"`.

For Studio authoring, use `bootstrap` to open a workspace, `add_artifact` to add source material, and `build` to start a run. Inspect the run with `get_build`, review the draft, and use `approve_build` and `get_scorecard` when ready. A workspace ID identifies the authoring workspace. A Multi ID identifies the Multi across releases. A revision ID identifies a particular build, including the build a trial recipient was granted access to.

Use `get_constitution_draft` to read the Studio draft and `update_constitution_fields` with its revision to edit it. Use `pin_constitution_draft` to obtain a `constitution_id` for a build. When a workspace contains several drafts, pass the selected `artifact_id`.

## CLI automation

```python
from melitra import run

result = run("build", "status", "ReleaseReview")
print(result)
```

The CLI reference covers scripted builds, progress callbacks, and credit budgets. [Scripts and callbacks](../CLI.md#scripts-and-callbacks) · [Developer portal](https://melitra.com/build/)

For Node.js applications, see the [TypeScript SDK examples and API conventions](../typescript/README.md#use-the-sdk).
