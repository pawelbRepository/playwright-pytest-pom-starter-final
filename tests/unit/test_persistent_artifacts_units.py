"""Trace / video / screenshot on the persistent-profile path.

`FW_USE_BROWSER_PROFILE` builds its own context with `launch_persistent_context`,
which never passes through pytest-playwright's `new_context()` — so the plugin's
artefact wiring does not reach it. The `context` fixture therefore drives the
plugin's recorder by hand, and saves the video itself because `Video.save_as`
cannot work there: a persistent context has no separate `Browser`, so closing it
ends the browser PROCESS, and the video is only finalised at that moment.

Four contracts are pinned here, each of which broke once during development:

* **One tab from the start.** The context must hand the test the page the browser
  already opened. Adding one and closing the original flashed a second tab on
  every headed run.
* **The retain-on-failure policy.** Keeping every video fills a CI disk; keeping
  none loses the evidence you turned the flag on for.
* **Teardown resilience.** `on_will_close_browser_context` starts with
  `tracing.stop()`, which RAISES when the context is already gone (a browser
  crash, an OOM kill in a container). Letting that escape skipped `ctx.close()`
  entirely — measured: leaked browser process, a held profile lock that poisons
  every later test in the worker, and a teardown ERROR pointing at conftest.py,
  so the report blamed the framework rather than the SUT.
* **Never fail silently.** Asking for a video and getting neither a file nor a
  message is the single outcome this path exists to abolish — it is how the
  original bug hid: `TargetClosedError` fell into pytest-playwright's "silent
  catch empty videos" branch on every persistent-profile run.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import allure
import pytest

from tests import conftest
from tests.conftest import _resolve_video_path, _save_persistent_video


def _node(failed: bool | None):
    """A pytest item stand-in. ``None`` means rep_call was never set."""
    if failed is None:
        return SimpleNamespace()
    return SimpleNamespace(rep_call=SimpleNamespace(failed=failed))


def _src(tmp_path: Path, name: str = "raw.webm") -> Path:
    p = tmp_path / name
    p.write_bytes(b"fake-webm-payload")
    return p


@allure.epic("Framework")
@allure.feature("Persistent-profile artefacts: video policy")
class TestSavePersistentVideo:
    @allure.story("--video on keeps the file whatever the outcome")
    @pytest.mark.regression
    @pytest.mark.parametrize("failed", [True, False])
    def test_on_always_keeps(self, tmp_path, failed):
        src, out = _src(tmp_path), tmp_path / "out"
        _save_persistent_video(src, "on", str(out), _node(failed))
        assert (out / "video.webm").read_bytes() == b"fake-webm-payload"
        assert not src.exists(), "the raw recording should not be left behind"

    @allure.story("retain-on-failure keeps only for a failed test")
    @pytest.mark.regression
    def test_retain_on_failure_keeps_when_failed(self, tmp_path):
        src, out = _src(tmp_path), tmp_path / "out"
        _save_persistent_video(src, "retain-on-failure", str(out), _node(True))
        assert (out / "video.webm").exists()

    @allure.story("retain-on-failure discards a passing test's video")
    @pytest.mark.regression
    def test_retain_on_failure_discards_when_passed(self, tmp_path):
        src, out = _src(tmp_path), tmp_path / "out"
        _save_persistent_video(src, "retain-on-failure", str(out), _node(False))
        assert not (out / "video.webm").exists()
        assert not src.exists(), "a discarded video must not linger in the temp dir"

    @allure.story("A missing rep_call counts as failed, so evidence is kept")
    @pytest.mark.regression
    def test_missing_rep_call_keeps(self, tmp_path):
        # An error that prevented teardown should not silently discard the
        # recording OF that error.  Matches pytest-playwright's own default.
        src, out = _src(tmp_path), tmp_path / "out"
        _save_persistent_video(src, "retain-on-failure", str(out), _node(None))
        assert (out / "video.webm").exists()

    @allure.story("A vanished source is reported, not raised")
    @pytest.mark.regression
    def test_missing_source_does_not_raise(self, tmp_path, caplog):
        # This runs in the fixture's teardown: raising would turn a green test
        # red over a diagnostic artefact.
        _save_persistent_video(tmp_path / "gone.webm", "on", str(tmp_path / "o"), _node(False))
        assert "is not there" in caplog.text

    @allure.story("An unwritable destination is reported, not raised")
    @pytest.mark.regression
    def test_copy_failure_does_not_raise(self, tmp_path, monkeypatch, caplog):
        # A full disk, a read-only reports/ mount or a Windows MAX_PATH overrun
        # are all realistic on CI, and none of them is the test's fault.
        import shutil as _shutil

        def _boom(*_a, **_k):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(_shutil, "copyfile", _boom)
        _save_persistent_video(_src(tmp_path), "on", str(tmp_path / "out"), _node(True))
        assert "Could not save the video" in caplog.text


@allure.epic("Framework")
@allure.feature("Persistent-profile artefacts: video path resolution")
class TestResolveVideoPath:
    @allure.story("No video is resolved when the flag is off")
    @pytest.mark.regression
    @pytest.mark.parametrize("option", ["off", ""])
    def test_off_resolves_nothing(self, option):
        page = SimpleNamespace(video=SimpleNamespace(path=lambda: "never.webm"))
        assert _resolve_video_path(page, option) is None

    @allure.story("The path is resolved while the page is still alive")
    @pytest.mark.regression
    def test_resolves_path(self, tmp_path):
        target = tmp_path / "page@abc.webm"
        page = SimpleNamespace(video=SimpleNamespace(path=lambda: str(target)))
        assert _resolve_video_path(page, "on") == target

    @allure.story("Requested but not recording -> a warning, never silence")
    @pytest.mark.regression
    def test_requested_but_absent_warns(self, caplog):
        page = SimpleNamespace(video=None)
        assert _resolve_video_path(page, "on") is None
        assert "was requested but this persistent context is not recording" in caplog.text

    @allure.story("A raising video.path() degrades to None with a warning")
    @pytest.mark.regression
    def test_raising_path_warns(self, caplog):
        def _boom():
            raise RuntimeError("target closed")

        page = SimpleNamespace(video=SimpleNamespace(path=_boom))
        assert _resolve_video_path(page, "on") is None
        assert "Could not resolve the video path" in caplog.text


@allure.epic("Framework")
@allure.feature("Video resolution knobs")
class TestVideoSize:
    """`FW_VIDEO_*` must be tunable WITHOUT moving the viewport.

    In headless the window size is also the context viewport, so shrinking
    videos through `FW_WINDOW_*` would move responsive breakpoints and change
    what the tests exercise. Resolution is Playwright's only video lever (no
    bitrate, no fps, fixed codec), which is exactly why it needs its own knob.
    """

    @staticmethod
    def _args(**overrides):
        from config.settings import Settings
        from infrastructure.browser_manager import build_context_args

        return build_context_args(Settings(**overrides))

    @allure.story("Unset video size inherits the window size")
    @pytest.mark.regression
    def test_defaults_to_window(self):
        args = self._args(window_width=1600, window_height=900)
        assert args["record_video_size"] == {"width": 1600, "height": 900}

    @allure.story("FW_VIDEO_* overrides the recording only")
    @pytest.mark.regression
    def test_override_leaves_viewport_alone(self):
        args = self._args(
            headless=True, window_width=1920, window_height=1080,
            video_width=1280, video_height=720,
        )
        assert args["record_video_size"] == {"width": 1280, "height": 720}
        # The load-bearing half: the viewport must NOT follow the video down, or
        # the tests would start seeing a different layout than they were written
        # for — the whole reason these are two knobs and not one.
        assert args["viewport"] == {"width": 1920, "height": 1080}

    @allure.story("One dimension alone is refused at startup")
    @pytest.mark.regression
    @pytest.mark.parametrize("half", [{"video_width": 1280}, {"video_height": 720}])
    def test_half_a_size_is_refused(self, half):
        # Each falls back to its own window dimension, so one alone produced a
        # mixed box (1280x1080) that Playwright then letterboxed. Nobody means
        # that; rejecting it costs one word in the command.
        from pydantic import ValidationError

        from config.settings import Settings

        with pytest.raises(ValidationError, match="must be set together"):
            Settings(**half)

    @allure.story("A negative size is refused at startup")
    @pytest.mark.regression
    def test_negative_rejected(self):
        from pydantic import ValidationError

        from config.settings import Settings

        with pytest.raises(ValidationError):
            Settings(video_width=-1)


class _FakePage:
    def __init__(self, video=None, url="about:blank", raise_on_close=False):
        self.video = video
        self.url = url
        self.closed = False
        self.raise_on_close = raise_on_close

    def close(self):
        if self.raise_on_close:
            raise RuntimeError("TargetClosedError: Page.close")
        self.closed = True


class _FakeContext:
    """Enough BrowserContext for the fixture's persistent branch."""

    def __init__(self, pages=None):
        self.pages = list(pages or [_FakePage()])
        self.closed = 0
        self.handlers: dict[str, list] = {}
        self.open_tabs_at_close: list | None = None

    def new_page(self):
        p = _FakePage()
        self.pages.append(p)
        return p

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def close(self):
        self.closed += 1
        self.open_tabs_at_close = [p for p in self.pages if not p.closed]


class _FakeRecorder:
    """The plugin recorder, optionally exploding the way a dead context makes it."""

    def __init__(self, raise_on_close=False):
        self.raise_on_close = raise_on_close
        self.armed = 0
        self.open_tabs_at_trace: list | None = None

    def on_did_create_browser_context(self, ctx):
        self.armed += 1

    def on_will_close_browser_context(self, ctx):
        self.open_tabs_at_trace = [p for p in ctx.pages if not p.closed]
        if self.raise_on_close:
            # What tracing.stop() does when the context is already gone.
            raise RuntimeError("TargetClosedError: Tracing.stop")


@allure.epic("Framework")
@allure.feature("Persistent-profile artefacts: the tab the test drives")
class TestPreparePersistentContext:
    """One tab, from the first frame of the run.

    `launch_persistent_context` always opens a page; opening another and closing
    that one made a headed run visibly flash a second tab at every start. Reusing
    the browser's own tab is only safe because the recorder is armed FIRST and
    both video and tracing are context-level, so the pre-existing page is filmed
    and traced like any other.
    """

    @allure.story("The browser's own first tab is driven, never a second one")
    @pytest.mark.regression
    def test_reuses_the_launch_tab(self):
        launched = _FakePage()
        ctx = _FakeContext([launched])
        recorder = _FakeRecorder()

        pages, discard = conftest._prepare_persistent_context(ctx, recorder)

        assert pages == [launched], "the test must be handed the tab that already existed"
        assert ctx.pages == [launched], "no second tab may be opened"
        assert not launched.closed
        assert (recorder.armed, discard) == (1, [])

    @allure.story("A restored tab is closed, and a blank one is preferred to it")
    @pytest.mark.regression
    def test_restored_tabs_are_closed_and_their_videos_discarded(self, tmp_path):
        stub = tmp_path / "stub.webm"
        restored = _FakePage(
            video=SimpleNamespace(path=lambda: str(stub)), url="https://app.example/old"
        )
        blank = _FakePage()
        ctx = _FakeContext([restored, blank])

        pages, discard = conftest._prepare_persistent_context(ctx, _FakeRecorder(), "on")

        assert pages == [blank], "a URL from a previous session must not be what we drive"
        assert (restored.closed, blank.closed) == (True, False)
        assert discard == [stub], "the restored tab's stub video belongs to nobody"

    @allure.story("With only restored tabs, the first one is driven rather than a new one")
    @pytest.mark.regression
    def test_only_restored_tabs_keeps_the_first(self):
        first = _FakePage(url="https://app.example/a")
        second = _FakePage(url="https://app.example/b")
        ctx = _FakeContext([first, second])

        pages, _ = conftest._prepare_persistent_context(ctx, _FakeRecorder())

        assert pages == [first]
        assert (first.closed, second.closed) == (False, True)
        assert len(ctx.pages) == 2, "no extra tab may be opened"

    @allure.story("A tab the test opens later still has its video saved")
    @pytest.mark.regression
    def test_a_tab_the_test_opens_is_tracked(self):
        blank = _FakePage()
        ctx = _FakeContext([blank])

        pages, _ = conftest._prepare_persistent_context(ctx, _FakeRecorder())
        popup = _FakePage()
        for handler in ctx.handlers["page"]:
            handler(popup)

        assert pages == [blank, popup]


@allure.epic("Framework")
@allure.feature("Persistent-profile artefacts: teardown resilience")
class TestTeardownClosesContext:
    """Behavioural, by driving the fixture's generator with fakes.

    An earlier version of this class asserted the AST *shape* instead — that
    some nested `try` existed and some `.close` appeared inside it. That is too
    weak: it passes for implementations that are still broken. Driving the real
    generator and asserting `ctx.close()` actually ran is the property that
    matters, and it fails for any arrangement that does not have it.
    """

    @staticmethod
    def _drive(tmp_path, recorder, monkeypatch, ctx=None):
        """Run the fixture's persistent branch to teardown; return the context."""
        ctx = ctx or _FakeContext()
        settings = SimpleNamespace(
            profile_dir=lambda root, worker="": tmp_path / "prof",
            browser=SimpleNamespace(),  # not CHROMIUM -> skips the profile hygiene
        )
        monkeypatch.setattr(
            conftest, "_prepare_persistent_context",
            lambda c, r, v="off": (r.on_did_create_browser_context(c), ([], []))[1],
        )
        monkeypatch.setattr(conftest, "_resolve_video_path", lambda p, o: None)
        gen = conftest.context.__wrapped__(
            new_context=lambda: None,
            browser_type=SimpleNamespace(launch_persistent_context=lambda *a, **k: ctx),
            browser_type_launch_args={},
            browser_context_args={},
            settings=settings,
            _artifacts_recorder=recorder,
            output_path=str(tmp_path / "out"),
            request=SimpleNamespace(
                config=SimpleNamespace(getoption=lambda *_a, **_k: "off"),
                node=SimpleNamespace(get_closest_marker=lambda _name: None),
            ),
        )
        assert next(gen) is ctx
        with pytest.raises(StopIteration):
            next(gen)
        return ctx

    @allure.story("ctx.close() runs even when the recorder raises")
    @pytest.mark.regression
    def test_close_survives_recorder_failure(self, tmp_path, monkeypatch, caplog):
        # The measured bug: tracing.stop() raises when the context is already
        # gone (browser crash, container OOM kill), the exception escaped the
        # fixture, ctx.close() never ran — leaking the browser process and the
        # per-worker profile lock, which then poisons every later test.
        ctx = self._drive(tmp_path, _FakeRecorder(raise_on_close=True), monkeypatch)
        assert ctx.closed == 1, "ctx.close() must run even when the recorder raises"
        assert "could not be captured" in caplog.text, "the failure must be logged"

    @allure.story("The happy path closes exactly once")
    @pytest.mark.regression
    def test_close_on_clean_teardown(self, tmp_path, monkeypatch):
        recorder = _FakeRecorder()
        ctx = self._drive(tmp_path, recorder, monkeypatch)
        assert (ctx.closed, recorder.armed) == (1, 1)

    @allure.story("Tabs close after the recorder's last look and before the context")
    @pytest.mark.regression
    def test_tabs_close_between_recorder_and_context(self, tmp_path, monkeypatch):
        # Closing the context with the app still loaded in a tab took ~31 s on a
        # remote SUT; closing the tab first took under one. The recorder must
        # still see the live tab, or a failure loses its screenshot.
        tab = _FakePage()
        recorder = _FakeRecorder()
        ctx = self._drive(tmp_path, recorder, monkeypatch, ctx=_FakeContext([tab]))
        assert recorder.open_tabs_at_trace == [tab], "the recorder ran after the tabs closed"
        assert ctx.open_tabs_at_close == [], "ctx.close() ran with a tab still open"

    @allure.story("A tab that is already gone does not stop the context from closing")
    @pytest.mark.regression
    def test_tab_close_failure_still_closes_context(self, tmp_path, monkeypatch):
        dead = _FakePage(raise_on_close=True)
        ctx = self._drive(tmp_path, _FakeRecorder(), monkeypatch, ctx=_FakeContext([dead]))
        assert ctx.closed == 1

    @allure.story("Teardown logs one line naming the time each phase took")
    @pytest.mark.regression
    def test_teardown_timing_is_logged(self, tmp_path, monkeypatch, caplog):
        caplog.set_level("INFO", logger=conftest.logger.name)
        self._drive(tmp_path, _FakeRecorder(), monkeypatch)
        lines = [r.getMessage() for r in caplog.records if "Context teardown" in r.getMessage()]
        assert len(lines) == 1, lines
        assert re.fullmatch(
            r"Context teardown: trace \d+\.\ds, tabs \d+\.\ds, context \d+\.\ds, video \d+\.\ds",
            lines[0],
        ), lines[0]

    @allure.story("A failed close is named as such, not charged to the video step")
    @pytest.mark.regression
    def test_failed_close_is_named_in_the_timing(self, tmp_path, monkeypatch, caplog):
        class _BrokenContext(_FakeContext):
            def close(self):
                raise RuntimeError("driver connection lost")

        caplog.set_level("INFO", logger=conftest.logger.name)
        self._drive(tmp_path, _FakeRecorder(), monkeypatch, ctx=_BrokenContext())
        (line,) = [r.getMessage() for r in caplog.records if "Context teardown" in r.getMessage()]
        assert re.fullmatch(
            r"Context teardown: trace \d+\.\ds, tabs \d+\.\ds, close failed \d+\.\ds, video \d+\.\ds",
            line,
        ), line

    @allure.story("A failure while preparing the context still closes it")
    @pytest.mark.regression
    def test_setup_failure_closes_context(self, tmp_path, monkeypatch):
        # Between launch_persistent_context and the yield the context is live but
        # unguarded; anything raising there would hold the per-worker profile for
        # the rest of the session.
        ctx = _FakeContext()
        monkeypatch.setattr(
            conftest, "_prepare_persistent_context",
            lambda c, r, v="off": (_ for _ in ()).throw(RuntimeError("boom")),
        )
        settings = SimpleNamespace(
            profile_dir=lambda root, worker="": tmp_path / "prof",
            browser=SimpleNamespace(),
        )
        gen = conftest.context.__wrapped__(
            new_context=lambda: None,
            browser_type=SimpleNamespace(launch_persistent_context=lambda *a, **k: ctx),
            browser_type_launch_args={}, browser_context_args={},
            settings=settings, _artifacts_recorder=_FakeRecorder(),
            output_path=str(tmp_path / "out"),
            request=SimpleNamespace(
                config=SimpleNamespace(getoption=lambda *_a, **_k: "off"),
                node=SimpleNamespace(get_closest_marker=lambda _name: None),
            ),
        )
        with pytest.raises(RuntimeError, match="boom"):
            next(gen)
        assert ctx.closed == 1, "a setup failure must not leak the profile directory"


def _marked_node(*markers: str):
    return SimpleNamespace(get_closest_marker=lambda name: object() if name in markers else None)


@allure.epic("Framework")
@allure.feature("Artefacts: the no_video marker")
class TestNoVideoMarker:
    """``@pytest.mark.no_video`` records nothing for one test, whatever ``--video``
    says, on BOTH context paths: pytest-playwright reads ``record_video_dir`` from
    the ``browser_context_args`` fixture, and the persistent path merges the same
    dict into ``launch_persistent_context``."""

    _PLUGIN_ARGS = {"record_video_dir": "videos", "base_url": "http://x"}

    @allure.story("A no_video test gets no recording directory and no video size")
    @pytest.mark.regression
    @pytest.mark.parametrize("marked", [True, False], ids=["no_video", "unmarked"])
    def test_context_args_drop_the_recording(self, marked):
        from config.settings import Settings

        args = conftest.browser_context_args.__wrapped__(
            browser_context_args=dict(self._PLUGIN_ARGS),
            settings=Settings(headless=True),
            request=SimpleNamespace(node=_marked_node("no_video") if marked else _marked_node()),
        )

        recording = {"record_video_dir", "record_video_size"} & set(args)
        assert recording == (set() if marked else {"record_video_dir", "record_video_size"})
        assert args["base_url"] == "http://x", "only the recording keys may be dropped"

    @allure.story("On the persistent path the recorder is told 'off', so nothing warns")
    @pytest.mark.regression
    @pytest.mark.parametrize("marked", [True, False], ids=["no_video", "unmarked"])
    def test_persistent_path_passes_off_to_the_recorder(self, tmp_path, monkeypatch, marked):
        prepared = {}

        def _prepare(c, r, video_option="off"):
            prepared["video"] = video_option
            return [], []

        monkeypatch.setattr(conftest, "_prepare_persistent_context", _prepare)
        monkeypatch.setattr(conftest, "_resolve_video_path", lambda p, o: None)
        gen = conftest.context.__wrapped__(
            new_context=lambda: None,
            browser_type=SimpleNamespace(launch_persistent_context=lambda *a, **k: _FakeContext()),
            browser_type_launch_args={}, browser_context_args={},
            settings=SimpleNamespace(
                profile_dir=lambda root, worker="": tmp_path / "prof", browser=SimpleNamespace(),
            ),
            _artifacts_recorder=_FakeRecorder(),
            output_path=str(tmp_path / "out"),
            request=SimpleNamespace(
                config=SimpleNamespace(getoption=lambda *_a, **_k: "retain-on-failure"),
                node=_marked_node("no_video") if marked else _marked_node(),
            ),
        )
        next(gen)
        with pytest.raises(StopIteration):
            next(gen)

        assert prepared["video"] == ("off" if marked else "retain-on-failure")


@allure.epic("Framework")
@allure.feature("Persistent profile: the arguments of the context")
class TestPersistentContextArguments:
    @allure.story("The browser_context_args marker and --device work on a profile too")
    @pytest.mark.regression
    def test_the_marker_applies_and_a_device_is_accepted(self, tmp_path, monkeypatch):
        launched = {}
        monkeypatch.setattr(conftest, "_prepare_persistent_context", lambda *_a: ([], []))
        marker = pytest.mark.browser_context_args(locale="de-DE", storage_state="auth.json").mark
        gen = conftest.context.__wrapped__(
            new_context=lambda: None,
            browser_type=SimpleNamespace(
                launch_persistent_context=lambda *_a, **k: launched.update(k) or _FakeContext()
            ),
            browser_type_launch_args={"headless": True},
            browser_context_args={"locale": "pl-PL", "is_mobile": True, "default_browser_type": "webkit"},
            settings=SimpleNamespace(
                profile_dir=lambda root, worker="": tmp_path / "prof", browser=SimpleNamespace(),
            ),
            _artifacts_recorder=_FakeRecorder(),
            output_path=str(tmp_path / "out"),
            request=SimpleNamespace(
                config=SimpleNamespace(getoption=lambda *_a, **_k: "off"),
                node=SimpleNamespace(
                    get_closest_marker=lambda name: marker if name == "browser_context_args" else None,
                ),
            ),
        )
        next(gen)
        gen.close()
        # Not accepted by launch_persistent_context: storage_state, default_browser_type.
        assert launched == {"headless": True, "locale": "de-DE", "is_mobile": True}
