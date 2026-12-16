import io
import sys
from unittest.mock import Mock

import pytest

from melitra import cli


@pytest.mark.parametrize("use_file", [True, False])
def test_submit_feedback_sends_selected_text(monkeypatch, tmp_path, use_file):
    api = Mock(return_value={"status": "sent"})
    monkeypatch.setattr(cli, "api", api)
    argv = ["melitra", "--submit-feedback"]
    if use_file:
        log = tmp_path / "error.log"
        log.write_text("example log\n", encoding="utf-8")
        argv.extend(["--log", str(log)])
    else:
        monkeypatch.setattr(sys, "stdin", io.StringIO("example log\n"))
    monkeypatch.setattr(sys, "argv", argv)
    cli.main()
    assert api.call_args.args == ("/v1/issue-reports", {"message": "example log", "page": f"/cli/{cli.VERSION}"})


@pytest.mark.parametrize("message", [" \n", "a" * 20_001])
def test_invalid_feedback_never_sent(monkeypatch, message):
    api = Mock()
    monkeypatch.setattr(cli, "api", api)
    monkeypatch.setattr(sys, "stdin", io.StringIO(message))
    with pytest.raises(ValueError):
        cli.submit_feedback(None)
    api.assert_not_called()
