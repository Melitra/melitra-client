import io
import sys
from unittest.mock import Mock

import pytest

from melitra import cli, feedback, session


@pytest.mark.parametrize("command", ["feedback", "submit-feedback", "--submit-feedback"])
@pytest.mark.parametrize("use_file", [True, False])
def test_submit_feedback_sends_selected_text(monkeypatch, tmp_path, use_file, command):
    api = Mock(return_value={"status": "sent"})
    monkeypatch.setattr(feedback, "api", api)
    argv = ["melitra", command]
    if use_file:
        log = tmp_path / "error.log"
        log.write_text("example log\n", encoding="utf-8")
        argv.extend(["--log", str(log)])
    else:
        monkeypatch.setattr(sys, "stdin", io.StringIO("example log\n"))
    monkeypatch.setattr(sys, "argv", argv)
    cli.main()
    assert api.call_args.args == ("/v1/issue-reports", {"message": "example log", "page": f"/cli/{feedback.VERSION}"})


@pytest.mark.parametrize("message", [" \n", "a" * 20_001])
def test_invalid_feedback_never_sent(monkeypatch, message):
    api = Mock()
    monkeypatch.setattr(feedback, "api", api)
    monkeypatch.setattr(sys, "stdin", io.StringIO(message))
    with pytest.raises(ValueError):
        cli.submit_feedback(None)
    api.assert_not_called()

@pytest.mark.parametrize("report", ["The picker froze.\nAfter sign-in.", ""])
def test_chat_feedback_returns_to_session(monkeypatch, report):
    send = Mock()
    monkeypatch.setattr(session, "send_feedback", send)
    prompt = Mock(side_effect=["/feedback", report, "/end"])
    monkeypatch.setattr(session.ui, "message_prompt", prompt)
    session.run_session(None)
    assert prompt.call_count == 3
    if report:
        send.assert_called_once_with(report)
    else:
        send.assert_not_called()
