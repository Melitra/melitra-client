"""Send user-supplied problem reports to Melitra support."""
import sys

from .client import api, status
from .updates import VERSION

LIMIT = 20_000


def submit_feedback(log):
    if log is None:
        if sys.stdin.isatty():
            status("Paste feedback or logs for Melitra support. Remove secrets first.")
            status("Press Ctrl+D on a new line to send, or Ctrl+C to cancel.")
        message = sys.stdin.read(LIMIT + 1)
    else:
        with log.open(encoding="utf-8") as stream:
            message = stream.read(LIMIT + 1)
    send_feedback(message)


def send_feedback(message):
    if len(message) > LIMIT or not message.strip():
        raise ValueError("Send between 1 and 20,000 characters. Trim long logs to the relevant excerpt.")
    result = api("/v1/issue-reports", {"message": message.strip(), "page": f"/cli/{VERSION}"},
                 label="Sending feedback to Melitra support", timeout=30)
    if result.get("status") != "sent":
        raise RuntimeError("Melitra did not confirm receipt of your feedback.")
    status("Feedback sent to Melitra support.")
