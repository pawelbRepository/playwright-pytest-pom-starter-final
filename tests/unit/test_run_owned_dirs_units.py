"""Browser-free unit tests for the directories a run OWNS, and for downloads.

Two knobs meet here.  ``env_name`` (filled from ``--env``) names the persistent
profile, the download folder and the per-run report folder, so a v1 run and a
v2 run can go at the same time instead of colliding on a profile directory that
admits one browser.  ``download_dir`` / ``accept_downloads`` keep files the SUT
hands a test in the repo's ``downloads/<env>/``, and keep the BROWSER from
writing them at all — the page object reads the content over the session
(``BasePage._download_via``) and files it itself (``keep_downloaded_*``).
"""
from __future__ import annotations

import base64
import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import allure
import pytest

from config.settings import Settings
from core.base_page import BasePage
from infrastructure import browser_manager
from infrastructure.browser_manager import (
    build_context_args,
    build_launch_args,
    silence_profile_prompts,
)

_REPO = Path(__file__).resolve().parents[2]


@allure.epic("Framework")
@allure.feature("Run-owned directories: the environment names them")
class TestEnvironmentNamesTheDirectories:
    @allure.story("The persistent profile carries the environment, so two can run at once")
    @pytest.mark.regression
    def test_profile_is_suffixed_with_the_environment(self):
        v1 = Settings(use_browser_profile=True, env_name="shopmock_v1")
        v2 = Settings(use_browser_profile=True, env_name="shopmock_v2")
        assert v1.profile_dir(_REPO).name == ".browser-profile-shopmock_v1"
        assert v2.profile_dir(_REPO).name == ".browser-profile-shopmock_v2"

    @allure.story("Environment first, then the xdist worker")
    @pytest.mark.regression
    def test_environment_and_worker_suffixes_compose(self):
        cfg = Settings(use_browser_profile=True, env_name="shopmock_v2")
        assert cfg.profile_dir(_REPO, "gw1").name == ".browser-profile-shopmock_v2-gw1"

    @allure.story("No environment selected keeps the historical names")
    @pytest.mark.regression
    def test_no_environment_keeps_the_unsuffixed_names(self):
        cfg = Settings(use_browser_profile=True)
        assert cfg.profile_dir(_REPO).name == ".browser-profile"
        assert cfg.profile_dir(_REPO, "gw0").name == ".browser-profile-gw0"
        assert cfg.downloads_dir(_REPO) == _REPO / "downloads"

    @allure.story("Downloads land in a per-environment SUBDIRECTORY of the repo")
    @pytest.mark.regression
    def test_downloads_land_under_the_environment(self):
        assert Settings(env_name="shopmock_v2").downloads_dir(_REPO) == _REPO / "downloads" / "shopmock_v2"

    @allure.story("An absolute download directory is still split by environment")
    @pytest.mark.regression
    def test_an_absolute_download_dir_is_still_split(self, tmp_path):
        got = Settings(env_name="shopmock_v1", download_dir=str(tmp_path)).downloads_dir(_REPO)
        assert got == tmp_path / "shopmock_v1"

    @allure.story("A blank download directory means the default folder, not an error")
    @pytest.mark.regression
    @pytest.mark.parametrize(("env_name", "expected"), [
        ("", _REPO / "downloads"),
        ("shopmock_v1", _REPO / "downloads" / "shopmock_v1"),
    ])
    def test_blank_download_dir_is_the_default(self, env_name, expected):
        # With an environment set — every real run — "blank means the repo
        # root" used to give <repo>/shopmock_v1, outside the gitignored folder.
        assert Settings(download_dir="  ", env_name=env_name).downloads_dir(_REPO) == expected


@allure.epic("Framework")
@allure.feature("Downloads: the browser does not write them")
class TestDownloadLaunchAndContextArgs:
    @allure.story("Downloads are DENIED by default — the opposite of Playwright's default")
    @pytest.mark.regression
    def test_accept_downloads_defaults_off(self):
        assert build_context_args(Settings())["accept_downloads"] is False

    @allure.story("FW_ACCEPT_DOWNLOADS turns the browser's own write back on")
    @pytest.mark.regression
    def test_accept_downloads_can_be_turned_on(self):
        assert build_context_args(Settings(accept_downloads=True))["accept_downloads"] is True

    @allure.story("An accepted download lands in the repo-local, per-environment folder")
    @pytest.mark.regression
    @pytest.mark.parametrize("engine", ["chromium", "firefox", "webkit"])
    def test_downloads_path_is_the_downloads_dir(self, engine):
        cfg = Settings(browser=engine, env_name="shopmock_v1")
        # Spelled from this test's OWN repo root, not from the expression the
        # code uses — that would pass for a wrong ``_REPO_ROOT`` too.
        assert build_launch_args(cfg)["downloads_path"] == str(_REPO / "downloads" / "shopmock_v1")


@allure.epic("Framework")
@allure.feature("Persistent profile: download preferences")
class TestProfileDownloadPreferences:
    @staticmethod
    def _read(profile: Path) -> dict:
        return json.loads((profile / "Default" / "Preferences").read_text(encoding="utf-8"))

    @allure.story("The profile's own download directory points into the repo")
    @pytest.mark.regression
    def test_default_directory_is_seeded_and_created(self, tmp_path):
        target = tmp_path / "downloads" / "shopmock_v1"
        silence_profile_prompts(tmp_path / "profile", target)
        download = self._read(tmp_path / "profile")["download"]
        assert download == {
            "prompt_for_download": False,
            "directory_upgrade": True,
            "default_directory": str(target),
        }
        assert target.is_dir(), "Chrome ignores a default_directory that does not exist"

    @allure.story("One caller's directory never leaks into the next call")
    @pytest.mark.regression
    def test_module_constant_is_not_mutated(self, tmp_path):
        silence_profile_prompts(tmp_path / "a", tmp_path / "dl-a")
        silence_profile_prompts(tmp_path / "b")
        assert "default_directory" not in self._read(tmp_path / "b")["download"]
        assert "default_directory" not in browser_manager._PROFILE_QUIET_PREFS["download"]


def _fake_page(download_url: str, *, body: bytes = b"a,b\n1,2\n", status: int = 200,
               browser_copy: Path | None = None):
    """Enough of a Page for ``_download_via``: an ``expect_download`` context
    manager yielding a download, the context's ``request`` and ``evaluate``."""
    page = MagicMock()
    download = SimpleNamespace(
        url=download_url, suggested_filename="orders.csv",
        path=lambda: str(browser_copy),
    )

    @contextmanager
    def expect_download(timeout=None):
        page.download_timeout = timeout
        yield SimpleNamespace(value=download)

    page.expect_download = expect_download
    page.response = SimpleNamespace(
        ok=200 <= status < 300, status=status, body=lambda: body, dispose=MagicMock(),
    )
    page.context.request.get.return_value = page.response
    page.evaluate.return_value = base64.b64encode(body).decode()
    return page


def _page_load_ms() -> float:
    probe = BasePage(MagicMock())
    return probe._ms(probe._page_load_timeout)


@allure.epic("Framework")
@allure.feature("Downloads: reading the file without the browser's disk write")
class TestDownloadVia:
    @allure.story("An http(s) download is fetched over the context's own session")
    @pytest.mark.regression
    def test_http_download_is_fetched_over_the_session(self):
        page = _fake_page("http://localhost:5001/account/orders/export.csv")
        clicked = []

        name, body = BasePage(page)._download_via(lambda: clicked.append(True))

        assert (name, body, clicked) == ("orders.csv", b"a,b\n1,2\n", [True])
        page.context.request.get.assert_called_once_with(
            "http://localhost:5001/account/orders/export.csv", timeout=_page_load_ms(),
        )
        assert page.download_timeout == _page_load_ms(), "both waits are on the page_load tier"
        page.response.dispose.assert_called_once_with()

    @allure.story("A blob: download is read from the page itself, as base64")
    @pytest.mark.regression
    def test_blob_download_is_read_from_the_page(self):
        page = _fake_page("blob:http://localhost:5001/1234", body=b"x;y\xff\x00")

        name, body = BasePage(page)._download_via(lambda: None)

        assert (name, body) == ("orders.csv", b"x;y\xff\x00")
        page.context.request.get.assert_not_called()

    @allure.story("A blob: the app already revoked names the file instead of a bare fetch error")
    @pytest.mark.regression
    def test_revoked_blob_names_the_file(self):
        page = _fake_page("blob:http://localhost:5001/1234")
        page.evaluate.side_effect = Exception("TypeError: Failed to fetch")

        with pytest.raises(RuntimeError, match=r"'orders\.csv'.*FW_ACCEPT_DOWNLOADS"):
            BasePage(page)._download_via(lambda: None)

    @allure.story("A data: download is decoded here, without the page or the network")
    @pytest.mark.regression
    def test_data_url_needs_no_page(self):
        url = "data:text/csv;base64," + base64.b64encode(b"a;b\r\n").decode()
        page = _fake_page(url)

        name, body = BasePage(page)._download_via(lambda: None)

        assert (name, body) == ("orders.csv", b"a;b\r\n")
        page.evaluate.assert_not_called()
        page.context.request.get.assert_not_called()

    @allure.story("FW_ACCEPT_DOWNLOADS=true reads the browser's own copy instead of replaying the URL")
    @pytest.mark.regression
    def test_accepted_download_reads_the_browser_copy(self, tmp_path):
        copy_on_disk = tmp_path / "3f2c-guid"
        copy_on_disk.write_bytes(b"from the browser")
        page = _fake_page("http://localhost:5001/export", browser_copy=copy_on_disk)
        base = BasePage(page)
        base._accept_downloads = True

        assert base._download_via(lambda: None) == ("orders.csv", b"from the browser")
        page.context.request.get.assert_not_called()

    @allure.story("A failed fetch names the file and the status instead of returning junk")
    @pytest.mark.regression
    def test_http_error_raises_with_the_status(self):
        page = _fake_page("http://localhost:5001/account/orders/export.csv", status=403)

        with pytest.raises(RuntimeError, match="HTTP 403"):
            BasePage(page)._download_via(lambda: None)
        page.response.dispose.assert_called_once_with()


@allure.epic("Framework")
@allure.feature("Downloads: the copy a human opens")
class TestKeepDownloaded:
    @allure.story("Text is saved with exactly one BOM, so Excel opens it like a hand download")
    @pytest.mark.regression
    @pytest.mark.parametrize("text", ["a,b\r\n1,2\r\n", "\ufeffa,b\r\n1,2\r\n"], ids=["no-bom", "bom"])
    def test_text_gets_exactly_one_bom(self, tmp_path, monkeypatch, text):
        monkeypatch.setattr(Settings, "downloads_dir", lambda self, root: tmp_path / "dl")
        path = BasePage(MagicMock()).keep_downloaded_text("orders.csv", text)

        raw = Path(path).read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf") and not raw.startswith(b"\xef\xbb\xbf" * 2)
        assert raw[3:] == b"a,b\r\n1,2\r\n", "line endings must survive untouched"
        assert Path(path).parent == tmp_path / "dl"

    @allure.story("Bytes are saved as they came")
    @pytest.mark.regression
    def test_bytes_are_saved_verbatim(self, tmp_path, monkeypatch):
        monkeypatch.setattr(Settings, "downloads_dir", lambda self, root: tmp_path / "dl")
        path = BasePage(MagicMock()).keep_downloaded_bytes("report.pdf", b"%PDF-1.7\x00\xff")
        assert Path(path).read_bytes() == b"%PDF-1.7\x00\xff"

    @allure.story("A locked copy from the last run does not fail the test")
    @pytest.mark.regression
    def test_unwritable_name_falls_back_to_a_unique_one(self, tmp_path, monkeypatch):
        # A DIRECTORY where the file should go makes the write raise the same
        # OSError family a file held open in Excel does on Windows.
        monkeypatch.setattr(Settings, "downloads_dir", lambda self, root: tmp_path / "dl")
        (tmp_path / "dl" / "orders.csv").mkdir(parents=True)

        path = BasePage(MagicMock()).keep_downloaded_text("orders.csv", "a,b\r\n")

        saved = Path(path)
        assert saved.parent == tmp_path / "dl" and saved.name != "orders.csv"
        assert saved.name.startswith("orders_") and saved.suffix == ".csv"
        assert saved.read_bytes() == b"\xef\xbb\xbfa,b\r\n"

    @allure.story("If no copy can be written at all, the test still goes on")
    @pytest.mark.regression
    def test_unwritable_folder_returns_empty_and_warns(self, tmp_path, monkeypatch, caplog):
        blocker = tmp_path / "dl"
        blocker.write_text("a FILE where the folder should be")
        monkeypatch.setattr(Settings, "downloads_dir", lambda self, root: blocker)

        assert BasePage(MagicMock()).keep_downloaded_bytes("x.bin", b"\x00") == ""
        assert caplog.text.count("Could not save downloaded x.bin") == 2
