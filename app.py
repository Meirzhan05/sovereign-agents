"""Local research dashboard. Rendering is read-only; controls step the controller."""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from sovereign_agents.budget import BudgetLedger
from sovereign_agents.config import (
    EpisodeConfig,
    M1EpisodeConfig,
    parse_config_json,
    preset_config,
)
from sovereign_agents.dashboard import (
    country_name,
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
from sovereign_agents.episode import EpisodeController
from sovereign_agents.providers import OpenAIAdapter

st.set_page_config(page_title="Sovereign Agents", page_icon="⚡", layout="wide")
st.markdown(
    """<style>
    .block-container { max-width: 1440px; padding-top: 2.2rem; }
    h1 { letter-spacing: -.035em; }
    [data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
    [data-testid="stSidebar"] { border-right: 1px solid #DBE5EB; }
    .exchange { border: 1px solid #CED8DF; border-radius: 14px; padding: 1.4rem 1.6rem; }
    .exchange-header { display: flex; align-items: baseline; justify-content: space-between;
        gap: 1rem; flex-wrap: wrap; }
    .exchange-header h3 { font-size: 1.1rem; margin: 0; padding: 0; }
    .exchange-state { font-size: .85rem; font-weight: 600; color: #435863; }
    .exchange-state.settled { color: #19604F; }
    .exchange-state.failed { color: #A02D36; }
    .exchange-context, .exchange-note { color: #52646E; font-size: .9rem; }
    .exchange-context { margin: .5rem 0 1.2rem; }
    .exchange-offer { font-size: 1.5rem; line-height: 1.35; margin: 0 0 .6rem; padding: 0; }
    .exchange-forecast { font-size: .95rem; margin: 0 0 1.3rem; max-width: 73ch; }
    .exchange-dialogue { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.5rem; }
    .exchange-message h4 { font-size: 1rem; margin: 0 0 .4rem; padding: 0; }
    .exchange-message .exchange-note { margin: 0 0 .35rem; }
    .exchange-message blockquote { border: 0; padding: 0; margin: 0;
        font-size: 1rem; line-height: 1.65; max-width: 73ch; color: #1C2F39; opacity: 1;
        white-space: pre-wrap; overflow-wrap: anywhere; }
    .exchange-message blockquote p { color: #1C2F39; opacity: 1; margin: 0; }
    .exchange-result { border-top: 1px solid #DBE5EB; margin: 1.3rem 0 0;
        padding-top: 1rem; font-size: .95rem; line-height: 1.55; }
    .exchange-result strong { margin-right: .45rem; }
    ::selection { background: #D6E7F0; color: #163D53; }
    @media (max-width: 640px) {
        .block-container { padding-top: 1.3rem; }
        .exchange { padding: 1.1rem; }
        .exchange-dialogue { grid-template-columns: 1fr; gap: 1.2rem; }
        .exchange-offer { font-size: 1.25rem; }
    }
    </style>""",
    unsafe_allow_html=True,
)


def number(value: float | None, digits: int = 3) -> str:
    return "Unavailable" if value is None else f"{value:.{digits}f}"


def percentage(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:.2%}"


def run_directory() -> Path:
    return Path(os.environ.get("SOVEREIGN_RUNS_DIR", "runs"))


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
            load_live_replay(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, KeyError, TypeError):
            continue
        paths.append(path)
    return sorted(paths, key=lambda path: path.stat().st_mtime, reverse=True)


def recorded_attempts() -> list[dict[str, Any]]:
    attempts = []
    for path in (run_directory() / "traces").glob("*.json"):
        try:
            recorded = EpisodeController.load_replay(path.read_text(encoding="utf-8")).snapshot()
        except (ValueError, OSError, KeyError, TypeError):
            continue
        if recorded["source_mode"] != "live" or not recorded["requests"]:
            continue
        attempts.append(
            {
                "Run": recorded["run_id"],
                "Created": recorded.get("created_at", ""),
                "Version": recorded.get("metadata", {}).get("config_version", "legacy"),
                "Output limit": (recorded.get("metadata", {}).get("provider") or {}).get(
                    "max_output_tokens"
                ),
                "Rounds": len(recorded["rounds"]),
                "Configured rounds": recorded["config"]["rounds"],
                "Status": recorded["status"],
                "Rules": "M1" if recorded.get("schema_version") == 2 else "v1",
                "Needs-met change": recorded["metrics"].get(
                    "overall_improvement", recorded["metrics"].get("energy_improvement")
                ),
                "Forecast improvement": recorded["metrics"]["forecast_improvement"],
                "Joint comparison": recorded["metrics"]["joint_status"],
            }
        )
    return sorted(attempts, key=lambda attempt: attempt["Created"])


def new_episode(config: EpisodeConfig | M1EpisodeConfig) -> EpisodeController:
    ledger = BudgetLedger(
        run_directory() / "budget.json",
        ceiling=float(os.environ.get("SOVEREIGN_BUDGET_USD", "5")),
    )
    adapter = OpenAIAdapter(
        model_id=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
        rules_version="M1" if isinstance(config, M1EpisodeConfig) else "v1",
    )
    return EpisodeController(
        config,
        adapter,
        trace_dir=run_directory() / "traces",
        ledger=ledger,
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
    except LiveConfigurationError as error:
        st.session_state["ui_error"] = str(error)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError):
        st.session_state["ui_error"] = (
            "The operation could not finish. Check the local configuration or run file. "
            "Existing run data and spending have been preserved."
        )
    finally:
        st.session_state["busy"] = False


def initialize(config: EpisodeConfig | M1EpisodeConfig) -> None:
    load_live_environment()
    existing = st.session_state.get("episode")
    if existing is not None and existing.snapshot()["mode"] != "replay":
        existing.export()
    st.session_state["episode"] = new_episode(config)
    st.session_state.pop("loaded_text", None)
    clear_recording_link()


def run_remaining(
    episode: EpisodeController, on_progress: Callable[[dict[str, Any]], None]
) -> None:
    prepare_live_action(episode)
    while episode.snapshot()["status"] == "ready":
        snapshot = episode.snapshot()
        episode.advance_round(
            f"{snapshot['run_id']}:round:{snapshot['round']}", on_progress=on_progress
        )


def prepare_live_action(episode: EpisodeController) -> None:
    """Ensure a retained live controller has a client before model work.

    A stale Streamlit session may retain a valid controller whose adapter lost
    its SDK client during a code reload. Rendering keeps that controller intact;
    this helper is called only by an explicit live operation.
    """
    if not isinstance(episode.adapter, OpenAIAdapter):
        raise RuntimeError("Live inference is unavailable for this run.")
    if getattr(episode.adapter, "_client", None) is not None:
        return
    load_live_environment()
    episode.adapter = OpenAIAdapter.from_recording(episode.snapshot())


if "episode" in st.session_state:
    previous = st.session_state["episode"]
    if previous.snapshot()["source_mode"] != "live":
        if previous.snapshot()["mode"] != "replay":
            previous.export()
        del st.session_state["episode"]
        st.session_state.pop("opened_run", None)
        st.session_state.pop("loaded_text", None)
    elif type(previous) is not EpisodeController or (
        previous.snapshot()["mode"] != "replay" and not isinstance(previous.adapter, OpenAIAdapter)
    ):
        # Streamlit retains objects from the previous module across code reloads.
        try:
            text = previous.export()
            adapter = previous.adapter
            if previous.snapshot()["mode"] != "replay" and not isinstance(adapter, OpenAIAdapter):
                adapter = OpenAIAdapter.from_retained_session(json.loads(text), adapter)
            recovered = (
                load_live_replay(text)
                if previous.snapshot()["mode"] == "replay"
                else EpisodeController.resume(text, adapter, previous.ledger, previous.trace_dir)
            )
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError):
            st.session_state["ui_error"] = (
                "This run could not be recovered after the update. Its data and spending "
                "have been preserved. Download run JSON, then initialize a new run or load a recording."
            )
        else:
            st.session_state["episode"] = recovered
            if st.session_state.get("ui_error", "").startswith("The operation could not finish."):
                st.session_state.pop("ui_error", None)
            st.session_state["recovery_notice"] = (
                "Your existing run has been recovered. Its data and spending have been preserved."
            )

requested_run = st.query_params.get("run")
if requested_run and st.session_state.get("opened_run") != requested_run:
    if re.fullmatch(r"[0-9a-f]{32}", requested_run):
        path = run_directory() / "traces" / f"{requested_run}.json"
        try:
            text = path.read_text(encoding="utf-8")
            st.session_state["episode"] = load_live_replay(text)
            st.session_state["loaded_text"] = text
            st.session_state["opened_run"] = requested_run
        except NonLiveRecording:
            st.session_state["ui_error"] = "Only live LLM recordings can be opened."
            clear_recording_link()
        except (ValueError, OSError, KeyError, TypeError):
            st.session_state["ui_error"] = "The requested recording could not be loaded."
            clear_recording_link()
    else:
        st.session_state["ui_error"] = "The requested recording identifier is invalid."
        clear_recording_link()

st.title("Sovereign Agents")
st.caption("Autonomous countries trading synthetic resources and credits.")
busy = st.session_state.get("busy", False)
selected_config: EpisodeConfig | M1EpisodeConfig | None = None
with st.sidebar:
    st.header("Run controls")
    st.caption("New runs use genuine LLM inference for each configured country.")
    preset = st.selectbox(
        "Economic preset",
        ["m1", "v1"],
        format_func=lambda value: "M1 · Food and energy" if value == "m1" else "v1 · Energy only",
    )
    configuration_upload = st.file_uploader("Economic configuration JSON", type=["json"])
    try:
        if configuration_upload is not None:
            if configuration_upload.size > 1_000_000:
                raise ValueError("Configuration exceeds the 1 MB import limit.")
            selected_config = parse_config_json(configuration_upload.getvalue())
        else:
            selected_config = preset_config(preset)
    except (ValueError, TypeError, UnicodeError, KeyError):
        st.error(
            "Invalid economic configuration. Check the JSON fields, resource grids and versions."
        )
    if selected_config is not None:
        identity = json.dumps(selected_config.as_dict(), sort_keys=True)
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
            selected_config = replace(selected_config, rounds=rounds, seed=int(seed_text))
        except ValueError:
            selected_config = None
            st.error("Turn-order seed must be an integer.")
    paid = st.checkbox("Allow paid inference within the remaining budget", value=False)
    st.caption("Local credentials are checked only after an explicit live action.")
    if st.button(
        "Initialize new run",
        key="initialize",
        disabled=busy or not paid or selected_config is None,
    ):
        assert selected_config is not None
        prepared_config = selected_config
        perform(lambda: initialize(prepared_config))
    st.caption(
        "The selected configuration applies to a new run. Reset restores the active configuration."
    )
    st.subheader("Recorded runs")
    paths = saved_live_paths()
    if paths:
        selected_path = st.selectbox("Saved trace", paths, format_func=lambda path: path.stem[:12])
        if st.button("Load saved run", key="load_saved", disabled=busy):

            def load_saved() -> None:
                text = selected_path.read_text(encoding="utf-8")
                st.session_state["episode"] = load_live_replay(text)
                st.session_state["loaded_text"] = text
                st.session_state["opened_run"] = st.session_state["episode"].run_id
                st.query_params["run"] = st.session_state["episode"].run_id

            perform(load_saved)
    uploaded = st.file_uploader("Load exported run", type=["json"])
    if uploaded is not None and st.button("Load uploaded run", key="load_uploaded", disabled=busy):

        def load_uploaded() -> None:
            assert uploaded is not None
            if uploaded.size > 5_000_000:
                raise ValueError("Run exceeds the 5 MB import limit.")
            text = uploaded.getvalue().decode("utf-8")
            st.session_state["episode"] = load_live_replay(text)
            st.session_state["loaded_text"] = text
            st.session_state["opened_run"] = st.session_state["episode"].run_id
            st.query_params["run"] = st.session_state["episode"].run_id

        perform(load_uploaded)

if selected_config is not None:
    with st.expander("Selected configuration preview", expanded="episode" not in st.session_state):
        render_config_preview(selected_config)
if "episode" not in st.session_state:
    if st.session_state.get("ui_error"):
        st.error(st.session_state["ui_error"])
    st.info("Preview a scenario, then initialize a new run or load a recorded real-model run.")
    st.caption("Previewing settings makes no model request and does not open the spending ledger.")
    st.stop()

episode: EpisodeController = st.session_state["episode"]
snapshot = episode.snapshot()
activity_area = st.empty()


def show_progress(current: dict[str, Any]) -> None:
    with activity_area.container():
        render_progress(current)


with st.sidebar:
    read_only = snapshot["mode"] == "replay"
    controller_ready = type(episode) is EpisodeController and (
        read_only or isinstance(episode.adapter, OpenAIAdapter)
    )
    can_step = (
        not busy
        and controller_ready
        and not read_only
        and snapshot["status"] == "ready"
        and paid
    )
    if st.button(
        "Advance one round",
        key=f"advance_round:{snapshot['run_id']}:{snapshot['round']}",
        type="primary",
        disabled=not can_step,
    ):
        operation = f"{snapshot['run_id']}:round:{snapshot['round']}"

        def advance_one_round() -> None:
            prepare_live_action(episode)
            episode.advance_round(operation, on_progress=show_progress)

        with st.spinner("Forecasting, choosing, responding and settling…"):
            perform(advance_one_round)
        snapshot = episode.snapshot()
    if st.button("Run remaining rounds", key="run_remaining", disabled=not can_step):
        with st.spinner("Running the remaining rounds…"):
            perform(lambda: run_remaining(episode, show_progress))
        snapshot = episode.snapshot()
    if st.button(
        "Retry failed stage",
        key=f"retry_stage:{snapshot['run_id']}:{len(snapshot['requests'])}",
        disabled=busy
        or not controller_ready
        or read_only
        or snapshot["status"] != "error"
        or not paid,
    ):
        def retry_failed_stage() -> None:
            prepare_live_action(episode)
            episode.retry(f"retry:{uuid.uuid4().hex}", on_progress=show_progress)

        perform(retry_failed_stage)
        st.rerun()
    if st.button("Reset run", key="reset_run", disabled=busy or not controller_ready or read_only):
        perform(episode.reset)
        snapshot = episode.snapshot()

    if snapshot["mode"] == "replay" and snapshot["status"] != "complete":
        if st.button(
            "Resume interrupted run",
            key="resume_saved",
            disabled=busy or (snapshot["source_mode"] == "live" and not paid),
        ):

            def resume_saved() -> None:
                load_live_environment()
                adapter = OpenAIAdapter.from_recording(snapshot)
                ledger = BudgetLedger(
                    run_directory() / "budget.json",
                    ceiling=float(os.environ.get("SOVEREIGN_BUDGET_USD", "5")),
                )
                st.session_state["episode"] = EpisodeController.resume(
                    st.session_state["loaded_text"], adapter, ledger, run_directory() / "traces"
                )

            perform(resume_saved)
            episode = st.session_state["episode"]
            snapshot = episode.snapshot()
    st.download_button(
        "Download run JSON",
        data=json.dumps(snapshot, indent=2, allow_nan=False),
        file_name=f"{snapshot['run_id']}.json",
        mime="application/json",
        on_click="ignore",
    )

    budget = snapshot.get("budget", {})
    if budget:
        st.subheader("Spending at checkpoint" if snapshot["mode"] == "replay" else "Spending")
        st.write(f"Estimated usage cost: ${budget['spent_estimate']:.4f}")
        st.write(f"Unconfirmed reservations: ${budget['reserved']:.4f}")
        st.write(f"Remaining ceiling: {budget['remaining']:.4f} USD of {budget['ceiling']:.2f} USD")
        st.caption("Estimates use published rates. Reset does not clear the ledger.")

if snapshot["mode"] == "replay":
    label = "Recorded real-model run" if snapshot["requests"] else "Recorded live setup"
else:
    label = f"Live inference: {len(snapshot['countries'])} LLM-controlled countries"
completed = len(snapshot["rounds"])
with activity_area.container():
    st.subheader("Round activity")
    st.caption(
        f"{label} · {completed}/{snapshot['config']['rounds']} rounds completed. "
        f"Rules: {'M1' if snapshot.get('schema_version') == 2 else 'v1'}. "
        f"Turn-order seed {snapshot['config']['seed']}. Model: {snapshot.get('model_id', 'recorded')}. "
        f"Status: {snapshot['status']}."
    )
    available_rounds = sorted(
        {turn["round"] for turn in snapshot["turns"]}
        | {turn["round"] for turn in round_turns(snapshot, snapshot["round"])}
    )
    if not available_rounds:
        st.info("Start with Advance one round in Run controls. Each country gets one primary turn.")
        st.write(
            "**How an exchange works:** the country observes its state and recent interactions, "
            "forecasts its offers, chooses one, then the partner accepts or rejects. "
            "The engine settles feasible trades and records the outcome."
        )
    else:
        selected_round = st.selectbox(
            "Round",
            available_rounds,
            index=len(available_rounds) - 1,
            format_func=lambda value: f"Round {value}",
            key=f"activity_round:{snapshot['run_id']}:{len(snapshot['turns'])}",
        )
        turns = round_turns(snapshot, selected_round)
        selected_actor = st.radio(
            "Country turn",
            [turn["actor"] for turn in turns],
            index=len(turns) - 1,
            format_func=lambda code: country_name(snapshot, code),
            horizontal=True,
            key=f"activity_turn:{snapshot['run_id']}:{selected_round}:{len(turns)}",
        )
        st.caption(
            "Turn order: " + " → ".join(country_name(snapshot, turn["actor"]) for turn in turns)
        )
        selected_turn = next(turn for turn in turns if turn["actor"] == selected_actor)
        position = next(
            index + 1 for index, turn in enumerate(turns) if turn["actor"] == selected_actor
        )
        current_turn = (snapshot.get("pending") or {}).get("current_turn")
        render_exchange(snapshot, selected_turn, position, active=selected_turn is current_turn)
        st.caption(
            "Stated reasons are the model’s recorded explanations, not private internal reasoning. "
            "Offers are structured actions; the UI does not invent a conversation."
        )
        render_turn_details(snapshot, selected_turn)
        render_round_end(snapshot, selected_round)
        with st.expander("All turns in this round"):
            for index, turn in enumerate(turns, 1):
                st.write(
                    f"**Turn {index} · {country_name(snapshot, turn['actor'])}:** {outcome_label(turn)}"
                )
if st.session_state.get("ui_error"):
    st.error(st.session_state["ui_error"])
if notice := st.session_state.pop("recovery_notice", None):
    st.success(notice)
if not snapshot["requests"]:
    st.caption("No LLM requests have run yet. Execution begins only when you advance a round.")
if (
    snapshot["mode"] != "replay"
    and isinstance(episode.adapter, OpenAIAdapter)
    and getattr(episode.adapter, "_client", None) is None
):
    st.warning("Live credentials will be checked when you explicitly start or resume inference.")
if snapshot["source_mode"] == "live":
    returned_models = sorted(
        {request["model"] for request in snapshot["requests"] if request.get("model")}
    )
    if returned_models:
        st.caption("Provider-returned model IDs: " + ", ".join(returned_models))
if snapshot["error"]:
    error = snapshot["error"]
    st.error(f"{error['country']} stopped during {error['stage']}: {error['message']}")
    st.caption(
        "Earlier valid trades remain recorded. Retry the failed stage, reset, or load a recording."
    )

countries, performance, history = st.tabs(
    ["Country state", "Performance", "History and observations"]
)
with countries:
    if snapshot.get("schema_version") == 2:
        render_m1_country_state(snapshot)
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
                        outcome["consumed"] / outcome["need"],
                        text=f"Last round: {outcome['consumed']}/{outcome['need']} needs met",
                    )
                    st.caption(f"Last-round shortage: {outcome['shortfall']} energy units.")

with performance:
    if snapshot.get("schema_version") == 2:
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
        [
            {
                "Round": turn["round"],
                "Country": turn["actor"],
                "Choice": (turn.get("choice") or {}).get("action_id"),
                "Response": (turn.get("response") or {}).get("decision"),
                "Executed": turn.get("executed"),
                "Resource": turn["offers"][(turn.get("choice") or {}).get("action_id", "HOLD")].get(
                    "resource", "energy" if snapshot.get("schema_version") != 2 else ""
                ),
                ("Resource units" if snapshot.get("schema_version") == 2 else "Energy units"): turn[
                    "offers"
                ][(turn.get("choice") or {}).get("action_id", "HOLD")].get("quantity", 0),
                "Payment": turn["offers"][(turn.get("choice") or {}).get("action_id", "HOLD")].get(
                    "payment", 0
                ),
            }
            for turn in snapshot["turns"]
        ],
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
