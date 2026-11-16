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
from functools import partial
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from sovereign_agents.budget import (
    ZERO_COST_LEDGER_NAME,
    open_application_ledger,
    open_zero_cost_ledger,
)
from sovereign_agents.config import (
    DEFAULT_NEW_RUN_CONFIG_VERSION,
    NEW_RUN_CONFIG_VERSIONS,
    REAL_WORLD_VERSION,
    EpisodeConfig,
    M1EpisodeConfig,
    M4EpisodeConfig,
    M4FullNotebookEpisodeConfig,
    RealWorldEpisodeConfig,
    current_m4_config,
    parse_config_json,
    require_current_m4_config,
)
from sovereign_agents.dashboard import (
    chronological_turn_rows,
    country_name,
    render_config_preview,
    render_country_table,
    render_round_end,
    render_turn_details,
    round_turns,
)
from sovereign_agents.development_dashboard import render_development_state
from sovereign_agents.episode import EpisodeController, progress_marker
from sovereign_agents.local_provider import (
    LOCAL_PROVIDER,
    adapter_from_recording,
    adapter_from_retained_session,
    recorded_provider,
)
from sovereign_agents.providers import (
    OpenAIAdapter,
    country_request_timeout_needs_extension,
    extend_country_request_timeout,
)
from sovereign_agents.real_world_view import render_real_world_report, render_real_world_round
from sovereign_agents.recordings import (
    attempt_row,
    conditions_label,
    recording_label,
    started_label,
    status_label,
    summarize_recording,
)
from sovereign_agents.recovery_guidance import recovery_guidance
from sovereign_agents.report_dashboard import render_report_writer
from sovereign_agents.results_view import render_results
from sovereign_agents.situation_room import (
    available_rounds,
    condition_events,
    provider_model_ids,
    render_live_situation,
    render_round_stage,
    render_situation_overview,
    render_welcome,
)
from sovereign_agents.theme import APP_CSS, facts, section
from sovereign_agents.trace import (
    MAX_TRACE_BYTES,
    RunInUseError,
    StaleRunError,
    encode_trace,
    ensure_not_ahead_of_disk,
    read_limit,
    read_trace_bytes,
    resolve_runs_dir,
    run_lock,
)
from sovereign_agents.versions import (
    DEVELOPMENT_SCHEMA_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    SUPPORTED_SCHEMA_VERSIONS,
)
from sovereign_agents.world_loader import WORLD_INPUTS_ENV, load_world_file

st.set_page_config(page_title="Sovereign Agents", page_icon="⚡", layout="wide")
st.markdown(APP_CSS, unsafe_allow_html=True)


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


class WorldFileMissing(Exception):
    """Version 11 is selected but no world-inputs file is named."""


class WorldFileProblem(Exception):
    """The named world-inputs file cannot be read or loaded; the message says why."""


def load_live_environment(provider: str | None = None) -> None:
    """Load credentials only after an explicit live action has been selected."""
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    key = "LOCAL_MODEL_API_KEY" if provider == LOCAL_PROVIDER else "OPENAI_API_KEY"
    if not os.environ.get(key):
        raise LiveConfigurationError(
            f"Set {key} in local environment configuration; do not paste it into chat."
        )


def load_live_replay(text: str) -> EpisodeController:
    recorded = EpisodeController.load_replay(text)
    if recorded.snapshot()["source_mode"] != "live":
        raise NonLiveRecording("Only live LLM recordings can be opened.")
    return recorded


@st.cache_data(show_spinner="Reading recordings…", max_entries=1024)
def _recording_summary(path: str, modified_ns: int, size: int) -> dict[str, Any] | None:
    # Keyed by size and modification time, so a changed file is validated again.
    del modified_ns, size
    return summarize_recording(Path(path))


def saved_recordings() -> list[tuple[Path, dict[str, Any]]]:
    """Valid recordings, most recently started first, with their display summaries."""
    found = []
    for path in (run_directory() / "traces").glob("*.json"):
        try:
            status = path.stat()
        except OSError:
            continue
        summary = _recording_summary(str(path), status.st_mtime_ns, status.st_size)
        if summary is not None:
            found.append((summary["created_at"], status.st_mtime, path, summary))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [(path, summary) for _, _, path, summary in found]


def saved_live_recordings() -> list[tuple[Path, dict[str, Any]]]:
    return [item for item in saved_recordings() if item[1]["source_mode"] == "live"]


def recorded_attempts() -> list[dict[str, Any]]:
    attempts = [
        summary
        for _, summary in saved_recordings()
        if summary["source_mode"] == "live" and summary["request_count"]
    ]
    return [attempt_row(summary) for summary in sorted(attempts, key=lambda item: item["created_at"])]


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
        '<section class="sa-report-intro"><p>An AI writer explains a recorded run in plain '
        "language, citing only its verified facts. Generating a report is paid; reopening a "
        "saved one is free.</p></section>",
        unsafe_allow_html=True,
    )


def open_recording(path: Path) -> None:
    raw = read_trace_bytes(path)
    text = raw.decode("utf-8")
    st.session_state["episode"] = load_live_replay(text)
    st.session_state["loaded_text"] = text
    st.session_state["loaded_source_bytes"] = raw
    st.session_state["opened_run"] = st.session_state["episode"].run_id
    st.query_params["run"] = st.session_state["episode"].run_id


def close_run() -> None:
    episode = st.session_state.get("episode")
    if episode is not None and episode.snapshot()["mode"] != "replay":
        try:
            with exclusive_run(episode):
                episode.export()
        except (RunInUseError, StaleRunError):
            pass  # the saved copy is newer or in use; keep it as it is
    for key in ("episode", "loaded_text", "loaded_source_bytes"):
        st.session_state.pop(key, None)
    clear_recording_link()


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


def remember_choice(widget_key: str, memory_key: str) -> None:
    """Keep a lazily rendered view open across reruns that do not report its state."""
    st.session_state[memory_key] = st.session_state[widget_key]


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
    recorded_provider_metadata = (snapshot.get("metadata", {}).get("provider") or {})
    recorded_limit = recorded_provider_metadata.get("max_output_tokens")
    recorded_input_limit = recorded_provider_metadata.get("max_input_bytes")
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
        load_live_environment(recorded_provider(snapshot))
    rebuilt = adapter_from_recording(
        snapshot,
        openai_adapter=OpenAIAdapter,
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
                    adapter = adapter_from_retained_session(
                        json.loads(text), adapter, openai_adapter=OpenAIAdapter, remove_output_limit=True,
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
recordings = saved_live_recordings()
if isinstance(requested, str) and requested.startswith("open:"):
    # An Open button on the start page names its recording.
    chosen = next(
        (path for path, summary in recordings if summary["run_id"] == requested[5:]), None
    )
    if chosen is not None:
        perform(partial(open_recording, chosen))
    st.rerun()
if requested == "close":
    perform(close_run)
    st.rerun()
# Actions for the open run are filled in once it is known, but shown first.
run_actions = st.sidebar.container()
with st.sidebar:
    st.subheader("Recordings")
    if recordings:
        labels = {path: recording_label(summary) for path, summary in recordings}
        selected_path = st.selectbox(
            "Recording", list(labels), format_func=lambda path: labels[path]
        )
        st.button(
            "Load saved run",
            key="load_saved",
            disabled=busy,
            on_click=request_action,
            args=("load_saved",),
        )
        if requested == "load_saved" and selected_path is not None:
            perform(partial(open_recording, selected_path))
            st.rerun()
    with st.expander("Open a run file"):
        uploaded_run = st.file_uploader("Exported run (JSON)", type=["json"])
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
                if uploaded_run.size > read_limit():
                    raise ValueError(
                        f"Run exceeds the {read_limit() // 1_000_000} MB import limit "
                        f"({MAX_TRACE_BYTES // 1_000_000} MB before version 10)."
                    )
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
    settings = st.expander("Advanced settings")
    # Shown under the folded settings, so a disabled Initialize always has a visible reason.
    settings_error: str | None = None
    with settings:
        # Version 8 stays the new-run default; version 9 (ADRs 0032 and 0033)
        # and version 10 (ADR 0040) are explicit choices. Changing the default
        # is an owner decision.
        world_version = st.selectbox(
            "World",
            list(NEW_RUN_CONFIG_VERSIONS),
            index=NEW_RUN_CONFIG_VERSIONS.index(DEFAULT_NEW_RUN_CONFIG_VERSION),
            key="new_run_world",
            format_func=lambda value: {
                8: "Current world (version 8)",
                9: "Real-shaped world with storage limits (version 9)",
                10: "Real-shaped world with commodity phases (version 10)",
                11: "Real-data world from a world-inputs file (version 11)",
            }[value],
        )
        world_file_text = ""
        if world_version == REAL_WORLD_VERSION:
            # Version 11 is built from one world-inputs file (Milestone 6 PR 7). Loading it
            # is free; the file's notice and provisional count show before the paid action.
            world_file_text = st.text_input(
                "World-inputs file",
                value=os.environ.get(WORLD_INPUTS_ENV, ""),
                key="world_inputs_path",
                help="Path to a world-inputs JSON file. Check one for free with "
                "python -m sovereign_agents.world_loader FILE.",
            ).strip()
        configuration_upload = st.file_uploader("Economic configuration JSON", type=["json"])
        event_seed_input = ""
        try:
            if configuration_upload is None and world_version == REAL_WORLD_VERSION:
                if not world_file_text:
                    raise WorldFileMissing
                world_path = Path(world_file_text).expanduser()
                try:
                    stat = world_path.stat()
                except OSError as error:
                    raise WorldFileProblem(
                        f"Cannot read the world-inputs file {world_path}: "
                        f"{error.strerror or error}."
                    ) from None
                # A rerun reuses the loaded file; a changed or replaced file loads again.
                source_identity = f"world-inputs:{world_path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"
                if st.session_state.get("config_preview_identity") != source_identity:
                    try:
                        loaded_world = load_world_file(world_path)
                    except ValueError as error:
                        raise WorldFileProblem(
                            f"Cannot load the world-inputs file: {error}"
                        ) from None
                    st.session_state["config_preview_identity"] = source_identity
                    st.session_state["config_preview_config"] = loaded_world.config
                    st.session_state["world_inputs_loaded"] = loaded_world.as_dict()
                selected_config = require_current_m4_config(
                    st.session_state["config_preview_config"]
                )
                world_info = st.session_state["world_inputs_loaded"]
                st.info(
                    f"{world_info['notice']}  \n**{world_info['provisional_count']} provisional "
                    f"values** in the file; {world_info['stand_ins']} stand-in(s) used; window "
                    f"{world_info['window']} ({world_info['kind']}), {world_info['rounds']} rounds."
                )
                with st.expander("World-inputs file summary"):
                    st.code("\n".join(world_info["summary"]), language=None)
            elif configuration_upload is not None:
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
                uploaded_version = selected_config.as_dict()["version"]
                if uploaded_version != world_version:
                    # The file records its own world; say so instead of ignoring the choice.
                    st.info(
                        f"The uploaded configuration uses version {uploaded_version}; "
                        "it overrides the World choice above."
                    )
            else:
                source_identity = f"current-m4:{conditions}" + (
                    "" if world_version == DEFAULT_NEW_RUN_CONFIG_VERSION else f":v{world_version}"
                )
                preview = st.session_state.get("config_preview_config")
                if (
                    st.session_state.get("config_preview_identity") != source_identity
                    or not isinstance(preview, M4FullNotebookEpisodeConfig)
                    or preview.as_dict().get("version") != world_version
                ):
                    st.session_state["config_preview_identity"] = source_identity
                    st.session_state["config_preview_config"] = current_m4_config(
                        scenario=conditions, version=world_version
                    )
                selected_config = st.session_state["config_preview_config"]
        except WorldFileMissing:
            settings_error = (
                "Version 11 needs a world-inputs file. Enter its path under Advanced settings."
            )
        except WorldFileProblem as problem:
            # The loader's own reason, such as the holdout guard's list of what is missing.
            settings_error = str(problem)
        except (ValueError, TypeError, UnicodeError, KeyError):
            settings_error = (
                "Invalid economic configuration. Check the JSON fields, resource grids and versions."
            )
        if selected_config is not None:
            identity = source_identity
            if isinstance(selected_config, RealWorldEpisodeConfig):
                # One round per month of the file's window; stable conditions (ADR 0043).
                st.caption(
                    f"Rounds: {selected_config.rounds}, one per month of the window. "
                    "Version 11 has no random events, so conditions are stable."
                )
                rounds = selected_config.rounds
            else:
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
                elif isinstance(selected_config, RealWorldEpisodeConfig):
                    selected_config = replace(selected_config, seed=int(seed_text))
                else:
                    selected_config = replace(selected_config, rounds=rounds, seed=int(seed_text))
            except ValueError:
                selected_config = None
                settings_error = "Turn-order and condition-event seeds must be integers."
    if settings_error:
        st.error(settings_error)
    st.caption("Starting a run makes paid model requests.")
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


def render_recording_list(items: list[tuple[Path, dict[str, Any]]]) -> None:
    """Newest recordings as rows a viewer can open with one click."""
    for _, summary in items:
        with st.container(border=True):
            info, numbers, action = st.columns([5, 5, 1.4], vertical_alignment="center")
            with info:
                st.markdown(
                    f"**{started_label(summary['created_at'])}** · {conditions_label(summary)}  \n"
                    f"{summary['rounds_done']}/{summary['rounds_total']} rounds · "
                    f"{status_label(summary)}"
                )
            with numbers:
                early, late = summary["needs_early"], summary["needs_late"]
                if early is not None and late is not None:
                    error_early, error_late = summary["forecast_early"], summary["forecast_late"]
                    st.markdown(
                        f"Needs met {early:.0%} → {late:.0%}"
                        + (
                            f"  \nForecast error {error_early:.2f} → {error_late:.2f}"
                            if error_early is not None and error_late is not None
                            else ""
                        )
                    )
                elif (summary["rounds_total"] or 0) < 8:
                    st.caption("Too few rounds to compare.")
                else:
                    st.caption("First or last four rounds not finished.")
            with action:
                st.button(
                    "Open",
                    key=f"open:{summary['run_id']}",
                    disabled=busy,
                    on_click=request_action,
                    args=(f"open:{summary['run_id']}",),
                )


if "episode" not in st.session_state:
    render_welcome()
    if st.session_state.get("ui_error"):
        st.error(st.session_state["ui_error"])
    section("Recordings")
    if recordings:
        render_recording_list(recordings[:6])
        if len(recordings) > 6:
            with st.expander(f"{len(recordings) - 6} older recordings"):
                render_recording_list(recordings[6:])
    else:
        st.info("No recordings yet. Start a new run from the sidebar.")
    if selected_config is not None:
        # The settings Initialize new run will use, checkable before that paid action.
        with st.expander("What a new run starts with"):
            render_config_preview(selected_config)
    saved_reports = st.expander(
        "Saved reports",
        expanded=bool(st.session_state.get("last_start_reports", False)),
        key="start_reports",
        on_change=remember_choice,
        args=("start_reports", "last_start_reports"),
    )
    if saved_reports.open:
        with saved_reports:
            report_writer_intro()
            render_report_writer(
                run_directory() / "reports",
                busy=busy,
                load_live_environment=load_live_environment,
            )
    st.stop()

episode: EpisodeController = st.session_state["episode"]
snapshot = episode.snapshot()
if snapshot.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
    st.error("This recording version is unsupported. Load a supported recorded run.")
    st.stop()
activity_area = st.empty()


def show_progress(current: dict[str, Any]) -> None:
    # Called by the controller as each request finishes; it only redraws.
    with activity_area.container():
        render_live_situation(current)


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
            st.caption("This recording uses older rules. Use Initialize new run instead.")
        st.download_button(
            "Download run JSON",
            data=encode_trace(snapshot),
            file_name=f"{snapshot['run_id']}.json",
            mime="application/json",
            on_click="ignore",
        )
        st.button(
            "Close run",
            key="close_run",
            disabled=busy,
            on_click=request_action,
            args=("close",),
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
            loaded_text = st.session_state["loaded_text"]
            loaded = json.loads(loaded_text)
            provider = recorded_provider(loaded)
            load_live_environment(provider)
            traces = run_directory() / "traces"
            # Resuming writes to traces/<run_id>.json. An older exported copy, or a
            # run another session is driving, must not replace the saved evidence.
            with run_lock(traces, snapshot["run_id"]):
                ensure_not_ahead_of_disk(traces, snapshot["run_id"], loaded["requests"])
                adapter = adapter_from_recording(
                    snapshot, openai_adapter=OpenAIAdapter,
                    remove_output_limit=True, remove_input_limit=True,
                    upgrade_bilateral_message_policy=True,
                )
                extend_country_request_timeout(adapter)
                # The self-hosted model's zero-cost entries never enter the paid ledger.
                ledger = (
                    open_zero_cost_ledger(run_directory() / ZERO_COST_LEDGER_NAME)
                    if provider == LOCAL_PROVIDER
                    else open_application_ledger(run_directory() / "budget.json")
                )
                st.session_state["episode"] = EpisodeController.resume(
                    loaded_text, adapter, ledger, traces
                )

        perform(resume_saved)
        st.rerun()

rounds_shown = available_rounds(snapshot)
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
if (
    snapshot["mode"] != "replay"
    and isinstance(episode.adapter, OpenAIAdapter)
    and getattr(episode.adapter, "_client", None) is None
):
    st.warning("Live credentials will be checked when you explicitly start or resume inference.")

# Each view renders only while it is open, so reading one never pays for the others.
watch, results, report, audit = st.tabs(
    ["Watch", "Results", "Report", "Audit"],
    key="view",
    default=st.session_state.get("last_view", "Watch"),
    on_change=remember_choice,
    args=("view", "last_view"),
)
if watch.open:
    with watch:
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
            event_rounds = {event["round"] for event in condition_events(snapshot)}
            round_key = f"activity_round:{snapshot['run_id']}:{len(snapshot['turns'])}"
            if len(rounds_shown) <= 24:
                # One click per round; ◆ marks a round in which conditions changed.
                selected_round = st.segmented_control(
                    "Round",
                    rounds_shown,
                    default=rounds_shown[-1],
                    required=True,
                    format_func=lambda value: f"{value} ◆" if value in event_rounds else str(value),
                    key=round_key,
                )
            else:
                selected_round = st.selectbox(
                    "Round",
                    rounds_shown,
                    index=len(rounds_shown) - 1,
                    format_func=lambda value: f"Round {value}",
                    key=round_key,
                )
            if event_rounds:
                st.caption("◆ Conditions changed in that round.")
            render_round_stage(snapshot, selected_round)
            if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
                render_real_world_round(snapshot, selected_round)
            section("Look inside a turn")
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
            render_turn_details(snapshot, selected_turn)
            render_round_end(snapshot, selected_round)

if results.open:
    with results:
        render_results(snapshot)

if report.open and snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
    with report:
        # Version 11 has its own report, built from the recording alone (no request).
        render_real_world_report(snapshot)
elif report.open:
    with report:
        report_source: bytes | None = None
        if snapshot["source_mode"] == "live":
            if snapshot["mode"] == "replay":
                report_source = st.session_state.get("loaded_source_bytes")
            else:
                try:
                    report_source = read_trace_bytes(
                        run_directory() / "traces" / f"{snapshot['run_id']}.json"
                    )
                except (ValueError, OSError, UnicodeError):
                    pass
        report_writer_intro()
        with st.spinner("Checking saved reports…"):
            render_report_writer(
                run_directory() / "reports",
                source=report_source,
                snapshot=snapshot,
                busy=busy,
                load_live_environment=load_live_environment,
            )

if audit.open:
    with audit:
        from sovereign_agents.notebook_dashboard import render_notebooks

        section("This run")
        returned_models = provider_model_ids(snapshot) if snapshot["source_mode"] == "live" else []
        facts(
            [
                (label, value)
                for label, value in (
                    (
                        "Source",
                        (
                            "Recorded real-model run"
                            if snapshot["requests"]
                            else "Recorded live setup"
                        )
                        if snapshot["mode"] == "replay"
                        else f"Live inference: {len(snapshot['countries'])} LLM-controlled countries",
                    ),
                    ("Started", started_label(snapshot.get("created_at", ""))),
                    ("Rounds", f"{len(snapshot['rounds'])}/{snapshot['config']['rounds']}"),
                    ("Status", snapshot["status"]),
                    ("Conditions", (snapshot["config"].get("scenario") or "not applicable")),
                    ("Configuration version", snapshot["config"].get("version", 1)),
                    ("Turn-order seed", snapshot["config"]["seed"]),
                    ("Configured model", snapshot.get("model_id", "recorded")),
                    (
                        "Model IDs returned by the provider",
                        ", ".join(returned_models) or "none recorded",
                    ),
                    ("Model requests", len(snapshot["requests"])),
                    ("Run ID", snapshot["run_id"]),
                )
            ]
        )
        section("Countries now")
        render_country_table(snapshot)
        if snapshot.get("schema_version") in DEVELOPMENT_SCHEMA_VERSIONS:
            render_development_state(snapshot)
        section("Every turn")
        st.dataframe(chronological_turn_rows(snapshot), hide_index=True, width="stretch")
        section("What each country saw")
        country = st.selectbox(
            "Country",
            list(snapshot["countries"]),
            format_func=lambda code: country_name(snapshot, code),
            key="audit_country",
        )
        with st.expander("Recent interactions it remembers"):
            st.json(snapshot["histories"][country])
        with st.expander("Latest observation sent to its model"):
            requests = [
                request
                for request in snapshot["requests"]
                if request["country"] == country and request.get("observation")
            ]
            if requests:
                st.json(requests[-1]["observation"])
            else:
                st.caption("No model request has occurred yet.")
        render_notebooks(snapshot)
        section("Every recorded attempt")
        attempts = recorded_attempts()
        st.caption(
            f"{len(attempts)} genuine attempts are kept, including tests and interrupted runs. "
            "A presentation example is selected from completed runs meeting both measures. "
            "Compare results only within one configuration and recording version."
        )
        st.dataframe(attempts, hide_index=True, width="stretch")
