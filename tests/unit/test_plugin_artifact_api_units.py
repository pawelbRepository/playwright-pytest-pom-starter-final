"""The pytest-playwright internals the persistent-profile path drives by hand.

`FW_USE_BROWSER_PROFILE` builds its own context with `launch_persistent_context`,
which never passes through pytest-playwright's `new_context()` — so none of the
plugin's trace / video / screenshot wiring reaches it. Rather than re-implement
the artefact policy (a second source of truth for `--tracing` / `--video` /
`--screenshot`, the retain-on-failure decision, the per-test folder naming), the
`context` fixture drives the plugin's own recorder directly.

That buys consistency at the cost of depending on surface the plugin never
promised: `_artifacts_recorder` is underscore-private.  That is one reason the
plugin is held to the tested minor version.

A *rename* is the benign case, and it is worth being precise about why, because
the opposite is the intuitive guess. `tests/conftest.py::context` requests
`_artifacts_recorder` as a fixture PARAMETER, so a rename does not resolve and
every browser test errors at setup — loud, immediate, and impossible to miss.

The case this module actually earns its keep on is **semantic drift**: the names
all survive, but the behaviour moves out from under them — the plugin stops
injecting `record_video_dir`, or its recorder stops starting the trace. Nothing
raises, and the artefacts quietly stop appearing, which is invisible exactly when
you need them (a red CI run with an empty `playwright/` folder). That is the same
silent-loss shape that hid the video bug in the first place: `Video.save_as` was
raising `TargetClosedError` into the plugin's "silent catch empty videos" branch
for every persistent-profile run.

So this module asserts the shape exists. It is browser-free and runs in
`-m framework`, meaning a `pip install -U pytest-playwright` that moves any of
this fails a three-second suite with a message naming the symbol, instead of
being discovered later from missing evidence.
"""
from __future__ import annotations

import inspect

import allure
import pytest

from pytest_playwright import pytest_playwright as pw_plugin

_ADVICE = (
    "pytest-playwright changed the surface tests/conftest.py::context drives for "
    "the FW_USE_BROWSER_PROFILE path. Re-read that fixture against the installed "
    "plugin: either adapt it, or drop back to producing no artefacts on that path "
    "— but do not leave it silently recording nothing."
)


@allure.epic("Framework")
@allure.feature("Persistent-profile artefacts: plugin API")
class TestPluginArtifactApi:
    @allure.story("The recorder fixture the context fixture requests still exists")
    @pytest.mark.regression
    @pytest.mark.parametrize("name", ["_artifacts_recorder", "output_path"])
    def test_fixture_exists(self, name):
        fn = getattr(pw_plugin, name, None)
        assert fn is not None, f"pytest_playwright.{name} is gone. {_ADVICE}"
        # Both spellings on purpose: pytest 8 decorated the function in place and
        # tagged it ``_pytestfixturefunction``; pytest 9 wraps it in a
        # ``FixtureFunctionDefinition`` carrying ``_fixture_function_marker``.
        # Asserting only the newer one would make this guard fail on a supported
        # older pytest — the guard must fire for a PLUGIN change, not for ours.
        is_fixture = hasattr(fn, "_pytestfixturefunction") or hasattr(
            fn, "_fixture_function_marker"
        )
        assert is_fixture, (
            f"pytest_playwright.{name} is no longer a pytest fixture. {_ADVICE}"
        )

    @allure.story("The recorder still exposes the three methods we call")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        "method",
        [
            "on_did_create_browser_context",   # starts the trace, subscribes to "page"
            "on_will_close_browser_context",   # stops the trace, takes the screenshot
            "did_finish_test",                 # keep-or-delete, runs in the plugin's own teardown
        ],
    )
    def test_recorder_method_exists(self, method):
        recorder = getattr(pw_plugin, "ArtifactsRecorder", None)
        assert recorder is not None, f"ArtifactsRecorder is gone. {_ADVICE}"
        fn = getattr(recorder, method, None)
        assert callable(fn), f"ArtifactsRecorder.{method} is gone. {_ADVICE}"
        # Both hooks are called with exactly one positional argument, the context.
        if method != "did_finish_test":
            params = list(inspect.signature(fn).parameters)
            assert params[:2] == ["self", "context"], (
                f"ArtifactsRecorder.{method} no longer takes (self, context): "
                f"{params}. {_ADVICE}"
            )

    @allure.story("The plugin still records the test outcome as rep_call")
    @pytest.mark.regression
    def test_rep_call_hook_present(self):
        # _save_persistent_video reads node.rep_call to honour retain-on-failure.
        # The attribute is set by the plugin's own makereport hook; without it the
        # helper would silently fall back to "failed" and keep every video.
        hook = getattr(pw_plugin, "pytest_runtest_makereport", None)
        assert hook is not None, f"The plugin's makereport hook is gone. {_ADVICE}"
        src = inspect.getsource(hook)
        assert "rep_" in src, (
            f"The plugin's makereport hook no longer sets rep_<phase>. {_ADVICE}"
        )

    @allure.story("The plugin still injects record_video_dir into the context args")
    @pytest.mark.regression
    def test_record_video_dir_still_injected(self):
        # SEMANTICS, not just symbols.  The persistent path never sets
        # ``record_video_dir`` itself — it inherits whatever the plugin's
        # ``browser_context_args`` put there for ``--video on`` /
        # ``retain-on-failure``.  If the plugin stopped injecting it, every guard
        # above would still pass while videos quietly stopped existing: the same
        # silent-loss shape this whole path was written to abolish.
        src = inspect.getsource(pw_plugin.browser_context_args)
        assert "record_video_dir" in src, (
            "pytest-playwright no longer injects record_video_dir into "
            "browser_context_args, so the persistent-profile path records no "
            "video. " + _ADVICE
        )

    @allure.story("Video.path() still answers before the context closes")
    @pytest.mark.regression
    def test_video_path_api_exists(self):
        # The whole persistent-profile video route depends on resolving the file
        # name up front: once launch_persistent_context's browser process is gone,
        # Video.save_as raises TargetClosedError, so the path must be captured
        # while the page is alive and the finished file copied off disk.
        from playwright.sync_api import Video

        assert callable(getattr(Video, "path", None)), (
            "playwright.sync_api.Video.path is gone — the persistent-profile "
            "video route in tests/conftest.py::context depends on it. " + _ADVICE
        )
