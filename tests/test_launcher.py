"""Tests for executable launcher behavior and frozen resource path resolution."""

import sys
from pathlib import Path

from olx_parser import launcher
from olx_parser.web import app as web_app_module


def test_find_available_port():
    port = launcher._find_available_port(start_port=18900, max_tries=10)
    assert 18900 <= port < 18910


def test_package_root_uses_meipass_when_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert web_app_module._package_root() == Path(tmp_path) / "olx_parser"


def test_launcher_dispatches_no_args_to_web_ui(monkeypatch):
    called = []
    monkeypatch.setattr(launcher, "launch_web_ui", lambda: called.append("web"))
    monkeypatch.setattr(launcher, "cli_app", lambda **kwargs: called.append("cli"))

    launcher.main([])
    assert called == ["web"]


def test_launcher_dispatches_with_args_to_cli(monkeypatch):
    called = []
    monkeypatch.setattr(launcher, "launch_web_ui", lambda: called.append("web"))
    monkeypatch.setattr(launcher, "cli_app", lambda **kwargs: called.append("cli"))

    launcher.main(["--help"])
    assert called == ["cli"]
