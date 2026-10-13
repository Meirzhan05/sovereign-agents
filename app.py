"""Local research dashboard. Rendering is read-only; controls step the controller."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from sovereign_agents.budget import open_application_ledger
from sovereign_agents.config import (
    EpisodeConfig,
    M1EpisodeConfig,
    M4EpisodeConfig,
    M4FullNotebookEpisodeConfig,
    current_m4_config,
    parse_config_json,
    require_current_m4_config,
)
from sovereign_agents.dashboard import (
    chronological_turn_rows,
    country_name,
    met_fraction,
    outcome_label,
    render_config_preview,
    render_exchange,
    render_m1_country_state,
    render_m1_performance,
    render_progress,
    render_round_end,
    render_turn_details,
    round_turns,
)
from sovereign_agents.development_dashboard import render_development_state
from sovereign_agents.episode import EpisodeController, progress_marker
from sovereign_agents.providers import (
    OpenAIAdapter,
    country_request_timeout_needs_extension,
    extend_country_request_timeout,
)
from sovereign_agents.recovery_guidance import recovery_guidance
from sovereign_agents.report_dashboard import render_report_preview
from sovereign_agents.situation_room import (
    available_rounds,
    provider_model_ids,
    render_live_situation,
    render_round_stage,
    render_situation_overview,
    render_welcome,
)
from sovereign_agents.theme import APP_CSS
from sovereign_agents.trace import (
    MAX_TRACE_BYTES,
    RunInUseError,
    StaleRunError,
    encode_trace,
    ensure_not_ahead_of_disk,
    read_trace_bytes,
    read_trace_text,
    resolve_runs_dir,
    run_lock,
)

st.set_page_config(page_title="Sovereign Agents", page_icon="⚡", layout="wide")
st.markdown(APP_CSS, unsafe_allow_html=True)


def number(value: float | None, digits: int = 3) -> str:
    return "Unavailable" if value is None else f"{value:.{digits}f}"


def percentage(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:.2%}"


# Chosen before any ledger, trace or report is opened. A directory named only in
# .env therefore applies to the first paid action as well as to later ones.
RUNS_DIR = resolve_runs_dir()


def run_directory() -> Path:
    return RUNS_DIR


def clear_recording_link() -> None:
    st.session_state.pop("opened_run", None)
    st.query_params.pop("run", None)


class NonLiveRecording(ValueError):
    """The product opens recordings from live model runs only."""


class LiveConfigurationError(ValueError):
    """The user explicitly requested live work without local credentials."""


def load_live_environment() -> None:
    """Load credentials only after an explicit live action has been selected."""
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    if not os.environ.get("OPENAI_API_KEY"):
        raise LiveConfigurationError(
            "Set OPENAI_API_KEY in local environment configuration; do not paste it into chat."
        )


def load_live_replay(text: str) -> EpisodeController:
    recorded = EpisodeController.load_replay(text)
    if recorded.snapshot()["source_mode"] != "live":
        raise NonLiveRecording("Only live LLM recordings can be opened.")
    return recorded


def saved_live_paths() -> list[Path]:
    paths = []
    for path in (run_directory() / "traces").glob("*.json"):
        try:
            load_live_replay(read_trace_text(path))
        except Exception:  # one malformed recording must not hide the others
            continue
        paths.append(path)
    return sorted(paths, key=lambda path: path.stat().st_mtime, reverse=True)


def recorded_attempts() -> list[dict[str, Any]]:
    attempts = []
    for path in (run_directory() / "traces").glob("*.json"):
        try:
            recorded = EpisodeController.load_replay(read_trace_text(path)).snapshot()
        except Exception:  # one malformed recording must not hide the others
            continue
        if recorded["source_mode"] != "live" or not recorded["requests"]:
            continue
        attempts.append(
            {
                "Run": recorded["run_id"],
                "Created": recorded.get("created_at", ""),
                # One text type per column: Arrow cannot mix numbers with "legacy".
                "Version": str(recorded.get("metadata", {}).get("config_version", "legacy")),
                "Output limit": (recorded.get("metadata", {}).get("provider") or {}).get(
                    "max_output_tokens"
                ),
                "Input limit": (recorded.get("metadata", {}).get("provider") or {}).get(
                    "max_input_bytes"
                ),
                "Rounds": len(recorded["rounds"]),
                "Configured rounds": recorded["config"]["rounds"],
                "Status": recorded["status"],
                "Rules": recorded["config"].get("rules_version", "v1"),
                "Needs-met change": recorded["metrics"].get(
                    "overall_improvement", recorded["metrics"].get("energy_improvement")
                ),
                "Forecast improvement": recorded["metrics"]["forecast_improvement"],
                "Joint comparison": recorded["metrics"]["joint_status"],
            }
        )
    return sorted(attempts, key=lambda attempt: attempt["Created"])


def new_episode(config: EpisodeConfig | M1EpisodeConfig) -> EpisodeController:
    ledger = open_application_ledger(run_directory() / "budget.json")
    adapter = OpenAIAdapter(
        model_id=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
        rules_version=config.as_dict().get("rules_version", "v1"),
        **({"contract_version": config.as_dict()["version"]}
           if config.as_dict().get("rules_version") == "M4" else {}),
    )
    return EpisodeController(
        config,
        adapter,
        trace_dir=run_directory() / "traces",
        ledger=ledger,
    )


def report_writer_intro() -> None:
    st.markdown(
        '<section class="sa-report-intro"><p class="sa-report-title">Report writer</p>'
        "<p>An AI writer explains a recorded run in plain language, using only its verified "
        "facts. <b>1.</b> Prepare the recorded facts (free). <b>2.</b> Generate the report "
        "(a paid request). Saved reports reopen without new requests.</p></section>",
        unsafe_allow_html=True,
    )


def perform(action: Callable[[], Any]) -> None:
    if st.session_state.get("busy", False):
        return
    st.session_state["busy"] = True
    st.session_state.pop("ui_error", None)
    try:
        action()
    except NonLiveRecording:
        st.session_state["ui_error"] = "Only live LLM recordings can be opened."
    except (LiveConfigurationError, RunInUseError, StaleRunError) as error:
        st.session_state["ui_error"] = str(error)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError):
        st.session_state["ui_error"] = (
            "The operation could not finish. Check the local configuration or run file. "
            "Existing run data and spending have been preserved."
        )
    finally:
        st.session_state["busy"] = False


def request_action(name: str) -> None:
    """Button callback: name the control clicked, for the run this click starts.

    Streamlit discards the value of a widget that renders disabled, so the click
    itself cannot be read in a run that disables the controls. The callback runs
    before that run and hands the request over through session state instead.
    """
    st.session_state["requested_action"] = name


@contextmanager
def exclusive_run(episode: EpisodeController) -> Iterator[None]:
    """Let one driver at a time write a run, and never one that is behind the saved copy.

    Every action that can write the run's trace runs inside this block. Another
    dashboard session or process that holds the run, or a saved copy with
    requests this controller does not have, stops the action before any write.
    """
    if episode.trace_dir is None:
        yield
        return
    with run_lock(episode.trace_dir, episode.run_id):
        ensure_not_ahead_of_disk(
            episode.trace_dir, episode.run_id, episode.snapshot()["requests"]
        )
        yield


def initialize(config: EpisodeConfig | M1EpisodeConfig) -> None:
    load_live_environment()
    existing = st.session_state.get("episode")
    if existing is not None and existing.snapshot()["mode"] != "replay":
        try:
            with exclusive_run(existing):
                existing.export()
        except (RunInUseError, StaleRunError):
            pass  # the saved copy is newer or in use; keep it as it is
    st.session_state["episode"] = new_episode(config)
    st.session_state.pop("loaded_text", None)
    clear_recording_link()


def run_remaining(
    episode: EpisodeController, on_progress: Callable[[dict[str, Any]], None]
) -> None:
    with exclusive_run(episode):
        prepare_live_action(episode)
        while episode.snapshot()["status"] == "ready":
            snapshot = episode.snapshot()
            # Each iteration is a fresh operation; a consumed ID must not block progress.
            after = episode.advance_round(
                f"{snapshot['run_id']}:round:{snapshot['round']}:{uuid.uuid4().hex}",
                on_progress=on_progress,
            )
            if progress_marker(after) == progress_marker(snapshot):
                break


def prepare_live_action(episode: EpisodeController) -> None:
    """Ensure a retained live controller has a client before model work.

    A stale Streamlit session may retain a valid controller whose adapter lost
    its SDK client during a code reload. Rendering keeps that controller intact;
    this helper is called only by an explicit live operation.
    """
    if not isinstance(episode.adapter, OpenAIAdapter):
        raise RuntimeError("Live inference is unavailable for this run.")
    snapshot = episode.snapshot()
    recorded_provider = (snapshot.get("metadata", {}).get("provider") or {})
    recorded_limit = recorded_provider.get("max_output_tokens")
    recorded_input_limit = recorded_provider.get("max_input_bytes")
    if recorded_input_limit is None:
        recorded_input_limit = (snapshot.get("metadata", {}).get("model_parameters") or {}).get(
            "max_input_bytes"
        )
    client = getattr(episode.adapter, "_client", None)
    if (
        client is not None
        and getattr(episode.adapter, "max_output_tokens", None) is None
        and getattr(episode.adapter, "max_input_bytes", None) is None
        and not country_request_timeout_needs_extension(episode.adapter)
        and (
            snapshot.get("metadata", {}).get("bilateral_message_policy", {}).get("version") == 1
            or getattr(episode.adapter, "bilateral_message_policy_version", None) == 1
        )
    ):
        return
    if client is None:
        load_live_environment()
    rebuilt = OpenAIAdapter.from_recording(
        snapshot,
        client=client,
        build_client=client is None,
        remove_output_limit=True,
        remove_input_limit=True,
        upgrade_bilateral_message_policy=True,
    )
    extend_country_request_timeout(rebuilt)
    # The transition marks read the controller's adapter. Install the rebuilt one
    # for them only, and restore the session exactly if any mark refuses, so a
    # refused mark never leaves a swapped adapter that the next click skips.
    previous_adapter = episode.adapter
    previous_metadata = deepcopy(episode.trace_metadata)
    episode.adapter = rebuilt
    try:
        episode._ensure_bilateral_message_policy()
        episode._mark_output_limit_removed(recorded_limit)
        episode._mark_input_limit_removed(recorded_input_limit)
        episode._mark_timeout_extended(EpisodeController._recorded_timeout(snapshot.get("metadata")))
    except BaseException:
        episode.adapter = previous_adapter
        episode.trace_metadata = previous_metadata
        raise


if "episode" in st.session_state:
    previous = st.session_state["episode"]
    if previous.snapshot()["source_mode"] != "live":
        if previous.snapshot()["mode"] != "replay":
            try:
                with exclusive_run(previous):
                    previous.export()
            except (RunInUseError, StaleRunError):
                pass  # the saved copy is newer or in use; keep it as it is
        del st.session_state["episode"]
        st.session_state.pop("opened_run", None)
        st.session_state.pop("loaded_text", None)
    elif type(previous) is not EpisodeController or (
        previous.snapshot()["mode"] != "replay" and not isinstance(previous.adapter, OpenAIAdapter)
    ):
        # Streamlit retains objects from the previous module across code reloads.
        try:
            # Saving the retained run and rebuilding it both write the trace, so they run
            # inside the run lock and only after the copy is known not to be behind the
            # saved one. If another session drives the run, or the saved copy is newer,
            # nothing is written and the retained session stays as it is.
            with exclusive_run(previous):
                text = previous.export()
                adapter = previous.adapter
                replaying = previous.snapshot()["mode"] == "replay"
                if not replaying and not isinstance(adapter, OpenAIAdapter):
                    adapter = OpenAIAdapter.from_retained_session(
                        json.loads(text), adapter, remove_output_limit=True,
                        remove_input_limit=True, upgrade_bilateral_message_policy=True,
                    )
                    extend_country_request_timeout(adapter)
                recovered = (
                    load_live_replay(text)
                    if replaying
                    else EpisodeController.resume(
                        text, adapter, previous.ledger, previous.trace_dir
                    )
                )
        except (RunInUseError, StaleRunError) as refusal:
            st.session_state["ui_error"] = str(refusal)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError):
            st.session_state["ui_error"] = (
                "This run could not be recovered after the update. Its data and spending "
                "have been preserved. Download run JSON, then initialize a new run or load a recording."
            )
        else:
            st.session_state["episode"] = recovered
            ui_error = st.session_state.get("ui_error")
            if isinstance(ui_error, str) and ui_error.startswith(
                (
                    "The operation could not finish.",
                    "This run could not be recovered after the update.",
                    "Another session or process is running this run right now.",
                )
            ):
                st.session_state.pop("ui_error", None)
            st.session_state["recovery_notice"] = (
                "Your existing run has been recovered. Its data and spending have been preserved."
            )

requested_run = st.query_params.get("run")
if requested_run and st.session_state.get("opened_run") != requested_run:
    if re.fullmatch(r"[0-9a-f]{32}", requested_run):
        path = run_directory() / "traces" / f"{requested_run}.json"
        try:
            raw = read_trace_bytes(path)
            text = raw.decode("utf-8")
            st.session_state["episode"] = load_live_replay(text)
            st.session_state["loaded_text"] = text
            st.session_state["loaded_source_bytes"] = raw
            st.session_state["opened_run"] = requested_run
        except NonLiveRecording:
            st.session_state["ui_error"] = "Only live LLM recordings can be opened."
            clear_recording_link()
        except (ValueError, OSError, KeyError, TypeError, UnicodeError):
            st.session_state["ui_error"] = "The requested recording could not be loaded."
            clear_recording_link()
    else:
        st.session_state["ui_error"] = "The requested recording identifier is invalid."
        clear_recording_link()

st.markdown(
    '<header class="sa-mast"><p class="sa-title" role="heading" aria-level="1">'
    "Sovereign <span>Agents</span></p></header>",
    unsafe_allow_html=True,
)
# The run a click starts renders every run control disabled while the requested
# action works, so a stray second click cannot interrupt a paid stage.
requested = st.session_state.pop("requested_action", None)
busy = st.session_state.get("busy", False) or requested is not None
selected_config: M4FullNotebookEpisodeConfig | None = None
# Actions for the open run are filled in once it is known, but shown first.
run_actions = st.sidebar.container()
with st.sidebar:
    st.subheader("New run")
    # Old Streamlit sessions may still carry these keys. They describe a
    # historical UI choice, not the active episode, so discard them before
    # preparing a fresh current-M4 preview. Existing episodes are untouched.
    st.session_state.pop("economic_preset", None)
    conditions = st.selectbox(
        "Conditions",
        ["changing", "stable"],
        key="m4_conditions",
        format_func=lambda value: {
            "changing": "Changing conditions",
            "stable": "Stable conditions",
        }[value],
    )
    settings = st.expander("Run settings")
    # Shown under the folded settings, so a disabled Initialize always has a visible reason.
    settings_error: str | None = None
    with settings:
        configuration_upload = st.file_uploader("Economic configuration JSON", type=["json"])
        event_seed_input = ""
        try:
            if configuration_upload is not None:
                if configuration_upload.size > 1_000_000:
                    raise ValueError("Configuration exceeds the 1 MB import limit.")
                uploaded_config_bytes = configuration_upload.getvalue()
                source_identity = "upload:" + hashlib.sha256(uploaded_config_bytes).hexdigest()
                if st.session_state.get("config_preview_identity") != source_identity:
                    uploaded_config = require_current_m4_config(
                        parse_config_json(uploaded_config_bytes)
                    )
                    st.session_state["config_preview_identity"] = source_identity
                    st.session_state["config_preview_config"] = uploaded_config
                selected_config = require_current_m4_config(
                    st.session_state["config_preview_config"]
                )
            else:
                source_identity = f"current-m4:{conditions}"
                preview = st.session_state.get("config_preview_config")
                if (
                    st.session_state.get("config_preview_identity") != source_identity
                    or not isinstance(preview, M4FullNotebookEpisodeConfig)
                    or preview.as_dict().get("version") != 8
                ):
                    st.session_state["config_preview_identity"] = source_identity
                    st.session_state["config_preview_config"] = current_m4_config(
                        scenario=conditions
                    )
                selected_config = st.session_state["config_preview_config"]
        except (ValueError, TypeError, UnicodeError, KeyError):
            settings_error = (
                "Invalid economic configuration. Check the JSON fields, resource grids and versions."
            )
        if selected_config is not None:
            identity = source_identity
            rounds = int(
                st.number_input(
                    "Rounds",
                    min_value=1,
                    max_value=1000,
                    value=selected_config.rounds,
                    key=f"rounds:{identity}",
                )
            )
            seed_text = st.text_input(
                "Turn-order seed", value=str(selected_config.seed), key=f"seed:{identity}"
            )
            try:
                if selected_config.scenario == "changing":
                    changing_config = selected_config
                    old_bounds = changing_config.event_round_bounds or (5, 9)
                    default_bounds = (
                        old_bounds
                        if old_bounds[1] <= rounds
                        else (1, rounds)
                    )
                    first_event_round = int(
                        st.number_input(
                            "First condition-event round",
                            min_value=1,
                            max_value=rounds,
                            value=default_bounds[0],
                            key=f"event-first:{identity}:{rounds}",
                        )
                    )
                    last_event_round = int(
                        st.number_input(
                            "Last condition-event round",
                            min_value=first_event_round,
                            max_value=rounds,
                            value=max(first_event_round, default_bounds[1]),
                            key=f"event-last:{identity}:{rounds}",
                        )
                    )
                    default_count_max = min(3, last_event_round - first_event_round + 1)
                    min_events = int(
                        st.number_input(
                            "Minimum condition events",
                            min_value=1,
                            max_value=default_count_max,
                            value=1,
                            key=f"event-min:{identity}:{rounds}",
                        )
                    )
                    max_events = int(
                        st.number_input(
                            "Maximum condition events",
                            min_value=min_events,
                            max_value=last_event_round - first_event_round + 1,
                            value=min(default_count_max, 3),
                            key=f"event-max:{identity}:{rounds}",
                        )
                    )
                    event_seed_input = st.text_input(
                        "Condition-event seed (blank for a fresh seed)",
                        value=str(changing_config.event_seed) if configuration_upload is not None and isinstance(changing_config, M4FullNotebookEpisodeConfig) and changing_config.event_seed_reuse else "",
                        key=f"event-seed:{identity}",
                    )
                    event_seed = (
                        int(event_seed_input.strip()) if event_seed_input.strip() else changing_config.event_seed
                    )
                    selected_config = replace(
                        changing_config,
                        rounds=rounds,
                        seed=int(seed_text),
                        event_seed=event_seed,
                        external_events=(),
                        event_round_bounds=(first_event_round, last_event_round),
                        event_count_range=(min_events, max_events),
                    )
                    selected_config = replace(selected_config, event_seed_reuse=bool(event_seed_input.strip()))
                else:
                    selected_config = replace(selected_config, rounds=rounds, seed=int(seed_text))
            except ValueError:
                selected_config = None
                settings_error = "Turn-order and condition-event seeds must be integers."
    if settings_error:
        st.error(settings_error)
    # Clicking a run action is the explicit paid action (owner decision, ADR 0024).
    st.button(
        "Initialize new run",
        key="initialize",
        disabled=busy or selected_config is None,
        on_click=request_action,
        args=("initialize",),
    )
    if requested == "initialize" and selected_config is not None:
        prepared_config = selected_config
        if (
            isinstance(prepared_config, M4EpisodeConfig)
            and prepared_config.scenario == "changing"
            and not event_seed_input.strip()
        ):
            prepared_config = replace(prepared_config, event_seed=None, external_events=())
        perform(lambda: initialize(prepared_config))
        st.rerun()
    st.subheader("Recordings")
    paths = saved_live_paths()
    if paths:
        selected_path = st.selectbox("Saved trace", paths, format_func=lambda path: path.stem[:12])
        st.button(
            "Load saved run",
            key="load_saved",
            disabled=busy,
            on_click=request_action,
            args=("load_saved",),
        )
        if requested == "load_saved":

            def load_saved() -> None:
                raw = read_trace_bytes(selected_path)
                text = raw.decode("utf-8")
                st.session_state["episode"] = load_live_replay(text)
                st.session_state["loaded_text"] = text
                st.session_state["loaded_source_bytes"] = raw
                st.session_state["opened_run"] = st.session_state["episode"].run_id
                st.query_params["run"] = st.session_state["episode"].run_id

            perform(load_saved)
            st.rerun()
    with st.expander("Load from file"):
        uploaded_run = st.file_uploader("Load exported run", type=["json"])
        if uploaded_run is not None:
            st.button(
                "Load uploaded run",
                key="load_uploaded",
                disabled=busy,
                on_click=request_action,
                args=("load_uploaded",),
            )
        if uploaded_run is not None and requested == "load_uploaded":

            def load_uploaded() -> None:
                assert uploaded_run is not None
                if uploaded_run.size > MAX_TRACE_BYTES:
                    raise ValueError("Run exceeds the 25 MB import limit.")
                raw = uploaded_run.getvalue()
                text = raw.decode("utf-8")
                st.session_state["episode"] = load_live_replay(text)
                st.session_state["loaded_text"] = text
                st.session_state["loaded_source_bytes"] = raw
                # The ?run= link reopens the local trace, so offer it only for that exact copy.
                run_id = st.session_state["episode"].run_id
                try:
                    local_matches = read_trace_bytes(run_directory() / "traces" / f"{run_id}.json") == raw
                except (ValueError, OSError):
                    local_matches = False
                if local_matches:
                    st.session_state["opened_run"] = run_id
                    st.query_params["run"] = run_id
                else:
                    clear_recording_link()

            perform(load_uploaded)
            st.rerun()

if "episode" not in st.session_state:
    render_welcome()
    if st.session_state.get("ui_error"):
        st.error(st.session_state["ui_error"])
if selected_config is not None:
    # The settings Initialize new run will use, checkable before that paid action.
    # With a run open they describe the next run, not the one shown below.
    with st.expander(
        "Selected configuration preview"
        if "episode" not in st.session_state
        else "Configuration preview for the next new run"
    ):
        render_config_preview(selected_config)
if "episode" not in st.session_state:
    report_writer_intro()
    render_report_preview(
        run_directory() / "reports",
        busy=busy,
        load_live_environment=load_live_environment,
    )
    st.stop()

episode: EpisodeController = st.session_state["episode"]
snapshot = episode.snapshot()
if snapshot.get("schema_version") not in (1, 2, 3, 4, 5, 6, 7, 8):
    st.error("This recording version is unsupported. Load a supported recorded run.")
    st.stop()
activity_area = st.empty()


def show_progress(current: dict[str, Any]) -> None:
    # Called by the controller as each request finishes; it only redraws.
    with activity_area.container():
        render_live_situation(current)
        with st.expander("Current exchange detail", expanded=False):
            render_progress(current)


with run_actions:
    read_only = snapshot["mode"] == "replay"
    controller_ready = type(episode) is EpisodeController and (
        read_only or isinstance(episode.adapter, OpenAIAdapter)
    )
    reset_allowed = isinstance(episode.config, M4FullNotebookEpisodeConfig)
    # Whether an action applies, apart from one already being under way. Clicking
    # it is the explicit paid action (ADR 0024).
    step_allowed = controller_ready and not read_only and snapshot["status"] == "ready"
    retry_allowed = controller_ready and not read_only and snapshot["status"] == "error"
    reset_permitted = controller_ready and not read_only and reset_allowed
    resume_allowed = read_only and snapshot["status"] != "complete"
    st.subheader("This run")
    # Only applicable actions are shown. Every shown control renders before the
    # requested action starts, so all of them are disabled while it works.
    if step_allowed:
        st.button(
            "Run remaining rounds",
            key="run_remaining",
            type="primary",
            disabled=busy,
            on_click=request_action,
            args=("run_remaining",),
        )
    if retry_allowed:
        # The caption also moves Retry below where Run remaining or Resume sat, so the
        # second half of a double click on those cannot land on this paid control.
        st.caption("Paused on an error; see How to recover.")
        st.button(
            "Retry failed stage",
            key=f"retry_stage:{snapshot['run_id']}:{len(snapshot['requests'])}",
            type="primary",
            disabled=busy,
            on_click=request_action,
            args=("retry",),
        )
    if resume_allowed:
        st.button(
            "Resume interrupted run",
            key="resume_saved",
            type="primary",
            disabled=busy,
            on_click=request_action,
            args=("resume",),
        )
    if snapshot["status"] == "complete":
        st.caption("All rounds are complete.")
    with st.expander("More actions"):
        st.button(
            "Reset run",
            key="reset_run",
            disabled=busy or not reset_permitted,
            on_click=request_action,
            args=("reset",),
        )
        if not reset_allowed:
            st.caption(
                "Historical runs keep their recorded rules. Use Initialize new run for current M4."
            )
        st.download_button(
            "Download run JSON",
            data=encode_trace(snapshot),
            file_name=f"{snapshot['run_id']}.json",
            mime="application/json",
            on_click="ignore",
        )
    st.divider()

    if requested == "run_remaining" and step_allowed:
        with st.spinner("Running the remaining rounds…"):
            perform(lambda: run_remaining(episode, show_progress))
        st.rerun()
    if requested == "retry" and retry_allowed:

        def retry_failed_stage() -> None:
            with exclusive_run(episode):
                prepare_live_action(episode)
                episode.retry(f"retry:{uuid.uuid4().hex}", on_progress=show_progress)

        perform(retry_failed_stage)
        st.rerun()
    if requested == "reset" and reset_permitted:

        def reset_run() -> None:
            with exclusive_run(episode):
                episode.reset()
            clear_recording_link()
            st.session_state.pop("loaded_text", None)
            st.session_state.pop("loaded_source_bytes", None)

        perform(reset_run)
        st.rerun()
    if requested == "resume" and resume_allowed:

        def resume_saved() -> None:
            load_live_environment()
            loaded_text = st.session_state["loaded_text"]
            traces = run_directory() / "traces"
            # Resuming writes to traces/<run_id>.json. An older exported copy, or a
            # run another session is driving, must not replace the saved evidence.
            with run_lock(traces, snapshot["run_id"]):
                ensure_not_ahead_of_disk(
                    traces, snapshot["run_id"], json.loads(loaded_text)["requests"]
                )
                adapter = OpenAIAdapter.from_recording(
                    snapshot, remove_output_limit=True, remove_input_limit=True,
                    upgrade_bilateral_message_policy=True,
                )
                extend_country_request_timeout(adapter)
                ledger = open_application_ledger(run_directory() / "budget.json")
                st.session_state["episode"] = EpisodeController.resume(
                    loaded_text, adapter, ledger, traces
                )

        perform(resume_saved)
        st.rerun()

if snapshot["mode"] == "replay":
    label = "Recorded real-model run" if snapshot["requests"] else "Recorded live setup"
else:
    label = f"Live inference: {len(snapshot['countries'])} LLM-controlled countries"
completed = len(snapshot["rounds"])
run_details = (
    f"{label} · {completed}/{snapshot['config']['rounds']} rounds completed · "
    f"rules {snapshot['config'].get('rules_version', 'v1')} · "
    f"turn-order seed {snapshot['config']['seed']} · "
    f"model {snapshot.get('model_id', 'recorded')} · status {snapshot['status']}"
)
if snapshot["source_mode"] == "live":
    # The provider's own model IDs are the visible evidence of genuine inference.
    returned_models = provider_model_ids(snapshot)
    if returned_models:
        run_details += " · provider-returned model IDs: " + ", ".join(returned_models)
rounds_shown = available_rounds(snapshot)
selected_round: int | None = None
with activity_area.container():
    if st.session_state.get("ui_error"):
        st.error(st.session_state["ui_error"])
    if notice := st.session_state.pop("recovery_notice", None):
        st.success(notice)
    if snapshot["error"]:
        error = snapshot["error"]
        st.error(
            f"{country_name(snapshot, error['country'])} stopped during "
            f"{error['stage'].replace('_', ' ')}: {error['message']}"
        )
        with st.expander("How to recover"):
            st.caption(recovery_guidance(snapshot))
    render_situation_overview(snapshot)
    picker, details = st.columns([1, 4], vertical_alignment="center")
    with details:
        st.caption(run_details)
    if not rounds_shown:
        st.info(
            "No turns are recorded yet."
            + (
                " Resume the run from the sidebar to continue it."
                if read_only and snapshot["status"] != "complete"
                else " Press Run remaining rounds in the sidebar to start."
                if not read_only and snapshot["status"] == "ready"
                else ""
            )
        )
        render_round_stage(snapshot, int(snapshot.get("round") or 1))
    else:
        with picker:
            selected_round = st.selectbox(
                "Round",
                rounds_shown,
                index=len(rounds_shown) - 1,
                format_func=lambda value: f"Round {value}",
                key=f"activity_round:{snapshot['run_id']}:{len(snapshot['turns'])}",
                label_visibility="collapsed",
            )
        render_round_stage(snapshot, selected_round)
if (
    snapshot["mode"] != "replay"
    and isinstance(episode.adapter, OpenAIAdapter)
    and getattr(episode.adapter, "_client", None) is None
):
    st.warning("Live credentials will be checked when you explicitly start or resume inference.")

report_area = st.container()
inspector, countries, performance, history, notebooks = st.tabs(
    [
        "Turn inspector",
        "Country state",
        "Performance",
        "History and observations",
        "Strategy notebooks",
    ]
)
with inspector:
    if selected_round is None:
        st.caption("Turn details appear here after the first country turn.")
    else:
        turns = round_turns(snapshot, selected_round)
        selected_actor = st.radio(
            "Country turn",
            [turn["actor"] for turn in turns],
            index=len(turns) - 1,
            format_func=lambda code: country_name(snapshot, code),
            horizontal=True,
            key=f"activity_turn:{snapshot['run_id']}:{selected_round}:{len(turns)}",
        )
        selected_turn = next(turn for turn in turns if turn["actor"] == selected_actor)
        position = next(
            index + 1 for index, turn in enumerate(turns) if turn["actor"] == selected_actor
        )
        current_turn = (snapshot.get("pending") or {}).get("current_turn")
        render_exchange(snapshot, selected_turn, position, active=selected_turn is current_turn)
        render_turn_details(snapshot, selected_turn)
        render_round_end(snapshot, selected_round)
        with st.expander("All turns in this round"):
            for index, turn in enumerate(turns, 1):
                st.write(
                    f"**Turn {index} · {country_name(snapshot, turn['actor'])}:** {outcome_label(turn)}"
                )
with countries:
    if snapshot.get("schema_version") in (2, 3, 4, 5, 6, 7, 8):
        render_m1_country_state(snapshot)
        if snapshot.get("schema_version") in (3, 4, 5, 6, 7, 8):
            render_development_state(snapshot)
    else:
        st.caption(
            "Current world balances at the saved checkpoint. The interaction above shows state at that turn."
        )
        latest_round = snapshot["rounds"][-1]["countries"] if snapshot["rounds"] else {}
        for column, (code, state) in zip(st.columns(4), snapshot["countries"].items(), strict=True):
            with column.container(border=True):
                st.markdown(f"#### {state['name']}")
                profile = "Importer" if state["production"] < state["need"] else "Exporter"
                st.caption(f"{profile}. LLM controller.")
                st.metric("Energy in reserve", state["energy"])
                st.write(f"{state['credits']} credits")
                st.caption(f"Produces {state['production']}; needs {state['need']} each round.")
                if code in latest_round:
                    outcome = latest_round[code]
                    st.progress(
                        met_fraction(outcome["consumed"], outcome["need"]),
                        text=f"Last round: {outcome['consumed']}/{outcome['need']} needs met",
                    )
                    st.caption(f"Last-round shortage: {outcome['shortfall']} energy units.")

with performance:
    if snapshot.get("schema_version") in (2, 3, 4, 5, 6, 7, 8):
        render_m1_performance(snapshot)
    else:
        metrics = snapshot.get("metrics", {})
        early, late = metrics.get("early", {}), metrics.get("late", {})
        left, right = st.columns(2)
        with left:
            st.subheader("First four rounds")
            st.metric("Energy needs met", percentage(early.get("energy_fulfillment")))
            st.metric("Execution forecast error", number(early.get("forecast_error")))
            st.caption(
                f"{early.get('energy_count', 0)} country-rounds; {early.get('forecast_count', 0)} observed offers."
            )
        with right:
            st.subheader("Last four rounds")
            st.metric("Energy needs met", percentage(late.get("energy_fulfillment")))
            st.metric("Execution forecast error", number(late.get("forecast_error")))
            st.caption(
                f"{late.get('energy_count', 0)} country-rounds; {late.get('forecast_count', 0)} observed offers."
            )
        st.write(f"Two-metric comparison: **{metrics.get('joint_status', 'unavailable')}**")
        st.caption(
            "Energy improvement: "
            + number(metrics.get("energy_improvement"))
            + ". Forecast-error improvement: "
            + number(metrics.get("forecast_improvement"))
            + "."
        )
        series = metrics.get("per_round", [])
        if series:
            st.line_chart(
                [
                    {"Round": row["round"], "Energy fulfillment": row["energy_fulfillment"]}
                    for row in series
                ],
                x="Round",
                y="Energy fulfillment",
                color="#237665",
            )
            st.line_chart(
                [
                    {"Round": row["round"], "Forecast error": row["forecast_error"]}
                    for row in series
                ],
                x="Round",
                y="Forecast error",
                color="#235E82",
            )
            st.dataframe(
                [
                    {
                        "Country": state["name"],
                        "Early fulfillment": early.get("per_country", {}).get(code),
                        "Late fulfillment": late.get("per_country", {}).get(code),
                    }
                    for code, state in snapshot["countries"].items()
                ],
                hide_index=True,
                width="stretch",
            )
        st.caption(
            "This is a descriptive within-run comparison. Inventories, offer mix and partner behavior "
            "change together; accumulated energy can improve fulfillment. It does not isolate a memory effect."
        )
    with st.expander("All genuine attempts and development versions"):
        attempts = recorded_attempts()
        st.caption(
            f"{len(attempts)} genuine attempts retained, including smoke tests and interrupted runs. "
            "A presentation example is selected from completed episodes meeting both measures. "
            "Compare results within one fixed configuration; development versions are disclosed."
        )
        st.dataframe(attempts, hide_index=True, width="stretch")

with history:
    st.subheader("Chronological turns")
    st.dataframe(
        chronological_turn_rows(snapshot),
        hide_index=True,
        width="stretch",
    )
    country = st.selectbox("Inspect country history", list(snapshot["countries"]))
    st.json(snapshot["histories"][country])
    with st.expander("Latest actual observation for this country"):
        requests = [
            request
            for request in snapshot["requests"]
            if request["country"] == country and request.get("observation")
        ]
        if requests:
            st.json(requests[-1]["observation"])
        else:
            st.caption("No model request has occurred yet.")

report_source: bytes | None = None
report_supported = snapshot.get("schema_version") in (1, 2, 3, 4, 5, 6, 7, 8)
if not report_supported:
    report_area.info(
        "Report generation supports v1, M1, M2 and M3 recordings. M4 reports are not available yet."
    )
if snapshot["source_mode"] == "live" and report_supported:
    if snapshot["mode"] == "replay":
        report_source = st.session_state.get("loaded_source_bytes")
    else:
        try:
            report_source = read_trace_bytes(
                run_directory() / "traces" / f"{snapshot['run_id']}.json"
            )
        except (ValueError, OSError, UnicodeError):
            pass
with report_area:
    report_writer_intro()
    render_report_preview(
        run_directory() / "reports",
        source=report_source,
        snapshot=snapshot if report_supported else None,
        busy=busy,
        load_live_environment=load_live_environment,
    )

with notebooks:
    from sovereign_agents.notebook_dashboard import render_notebooks

    render_notebooks(snapshot)
