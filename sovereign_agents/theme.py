"""Global dashboard stylesheet and small shared presentation helpers."""

import re
from html import escape

import streamlit as st

_RAW_CSS = """
:root {
  --ink: #142231; --ink-2: #4A5B6B; --ink-3: #7A8896; --line: #E3E7EC; --paper: #FFFFFF;
  --canvas: #F6F7F9; --night: #0B1422; --night-2: #13213A; --night-line: #22324D;
  --ok: #1F9D6B; --no: #D2453F; --warn: #E08A00; --accent: #3E63DD;
  --display: 'Space Grotesk', 'Inter', system-ui, sans-serif;
  --mono: 'JetBrains Mono', ui-monospace, 'SFMono-Regular', Menlo, monospace;
}
.block-container { max-width: 1480px; padding-top: 3.6rem; }
h1 { font-family: var(--display); letter-spacing: -.04em; font-weight: 700; }
h2, h3 { font-family: var(--display); letter-spacing: -.02em; }
[data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; font-family: var(--display); }
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { font-family: var(--display); }
[data-testid="stTabs"] button p { font-family: var(--display); font-weight: 600; }
::selection { background: #D6E2FF; color: #10225A; }

/* ---------- masthead ---------- */
.sa-mast { margin-bottom: .8rem; }
.sa-title { font: 700 1.6rem/1.1 var(--display); letter-spacing: -.03em; margin: 0; padding: 0; color: var(--ink); }
.sa-title span { color: var(--accent); }
.sa-section { margin: 1.4rem 0 .35rem; font: 600 1.12rem/1.3 var(--display); color: var(--ink); letter-spacing: -.01em; }
.sa-facts { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: .3rem 1.4rem; margin: 0 0 .6rem;
  font-size: .86rem; }
.sa-facts dt { color: var(--ink-3); margin: 0; }
.sa-facts dd { color: var(--ink); margin: 0; overflow-wrap: anywhere; }

.sa-report-intro { margin: .2rem 0 .4rem; }
.sa-report-intro p { margin: 0; font-size: .9rem; color: var(--ink-2); max-width: 80ch; }

/* ---------- header band ---------- */
.sr-hero { border-radius: 14px; padding: .85rem 1.1rem .8rem; color: #DCE5F2; background: var(--night);
  border: 1px solid var(--night-line); margin-bottom: .8rem; }
.sr-hero-row { display: flex; align-items: center; gap: 1.2rem; flex-wrap: wrap; }
.sr-title { margin: 0; padding: 0; font: 700 1.5rem/1 var(--display); color: #fff; letter-spacing: -.02em; white-space: nowrap; }
.sr-title em { font-style: normal; color: #9DB8FF; }
.sr-title span { font-size: .95rem; color: #6F86AA; margin-left: .3rem; font-weight: 500; }
.sr-floor { flex: 1; min-width: 14rem; display: flex; align-items: center; gap: .45rem; font-size: .9rem; color: #B7C6DC; }
.sr-floor b { color: #fff; font-weight: 600; }
.sr-pill { display: inline-flex; align-items: center; gap: .4rem; padding: .22rem .65rem; border-radius: 99px;
  font-size: .75rem; font-weight: 600; background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); }
.sr-pill i { width: .45rem; height: .45rem; border-radius: 50%; background: currentColor; animation: sr-blink 1.4s ease-in-out infinite; }
.sr-pill.live { color: #4ADE9B; } .sr-pill.replay { color: #9DB8FF; } .sr-pill.done { color: #C7D2E3; } .sr-pill.alert { color: #FF8A80; }
.sr-ticks { display: flex; gap: 3px; margin-top: .7rem; }
.sr-tick { flex: 1; height: 4px; border-radius: 2px; background: rgba(255,255,255,.1); }
.sr-tick.on { background: #7E9BFF; }
.sr-tick.now { background: rgba(157,184,255,.4); animation: sr-blink 1.6s ease-in-out infinite; }
.sr-welcome { padding: 1.4rem 1.5rem 1.3rem; }
.sr-welcome-title { margin: .7rem 0 .35rem; font: 700 1.55rem/1.15 var(--display); color: #fff; letter-spacing: -.02em; }
.sr-welcome-lead { margin: 0; color: #B7C6DC; font-size: .95rem; line-height: 1.55; max-width: 72ch; }
.sr-welcome-avatars { display: flex; gap: .3rem; }
.sr-steps { list-style: none; margin: 1.1rem 0 0; padding: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .6rem; }
.sr-steps li { margin: 0; padding: .65rem .75rem; border-radius: 10px; background: var(--night-2); border: 1px solid var(--night-line);
  display: flex; flex-direction: column; gap: .25rem; }
.sr-steps b { display: flex; align-items: center; gap: .45rem; color: #fff; font: 600 .92rem var(--display); }
.sr-steps b i { font-style: normal; display: inline-grid; place-items: center; width: 1.25rem; height: 1.25rem; border-radius: 50%;
  background: var(--accent); color: #fff; font: 700 .7rem var(--display); }
.sr-steps span { color: #B7C6DC; font-size: .8rem; line-height: 1.45; }

/* ---------- avatars ---------- */
.sr-avatar { flex: none; display: inline-grid; place-items: center; width: 1.9rem; height: 1.9rem; border-radius: 50%;
  font: 700 .64rem/1 var(--display); color: #fff; background: var(--c); }
.sr-avatar.sm { width: 1.45rem; height: 1.45rem; font-size: .54rem; }

/* ---------- country status strip ---------- */
.sr-strip { list-style: none; margin: 0 0 .9rem; padding: 0; background: var(--paper); border: 1px solid var(--line); border-radius: 12px; }
.sr-strip-row { margin: 0; display: grid; grid-template-columns: 1.45rem 7.5rem 4.2rem 21rem minmax(0, 1fr);
  align-items: center; gap: .6rem; padding: .5rem .8rem; font-size: .82rem; color: var(--ink-2); }
.sr-strip-row + .sr-strip-row { border-top: 1px solid var(--line); }
.sr-strip-row.live { background: color-mix(in srgb, var(--c) 7%, #fff); }
.sr-strip-name { color: var(--ink); font-weight: 600; }
.sr-strip-credits { font: 600 .8rem var(--mono); color: var(--ink); }
.sr-strip-stock { display: flex; gap: 1rem; flex-wrap: wrap; }
.sr-stock { display: inline-flex; align-items: center; gap: .3rem; }
.sr-stock i { width: .5rem; height: .5rem; border-radius: 2px; background: var(--r); }
.sr-stock b { font: 600 .8rem var(--mono); color: var(--ink); }
.sr-stock.low b { color: var(--no); }
.sr-stock em { font-style: normal; color: var(--no); font-size: .74rem; }
.sr-strip-doing { color: var(--ink-2); }
.sr-strip-row.live .sr-strip-doing { color: var(--ink); font-weight: 600; }
.sr-strip-row.alert .sr-strip-doing { color: #A02D36; font-weight: 600; }
.sr-checks { margin: .1rem 0 0 2rem; display: flex; gap: .4rem; flex-wrap: wrap; }
.sr-check { font-size: .74rem; padding: .1rem .5rem; border-radius: 99px; background: #EEF1F5; color: var(--ink-2); }
.sr-check.good { background: #E3F5EC; color: #17684A; }
.sr-check.bad { background: #FFF1D6; color: #7A4F00; }

/* ---------- map ---------- */
[data-testid="stColumn"]:has(.sr-map) { position: sticky; top: 4.2rem; align-self: flex-start; }
.sr-map { margin: 0; background: var(--night); border: 1px solid var(--night-line); border-radius: 14px; padding: .5rem .6rem .55rem; }
.sr-map svg { width: 100%; height: auto; display: block; }
.sr-map figcaption { display: flex; gap: 1rem; padding: 0 .3rem; font-size: .7rem; color: #8FA6C8; }
.sr-map figcaption span { display: inline-flex; align-items: center; gap: .35rem; }
.sr-map figcaption i { display: inline-block; width: 16px; border-top: 3px dashed #E59A0B; }
.sr-map figcaption i.failed { border-color: #4B5B76; border-top-style: dotted; }
.sr-orbit { fill: none; stroke: #1E2E4A; stroke-dasharray: 2 6; }
.sr-node-ring { fill: #0F1B30; stroke: var(--c); stroke-width: 3; }
.sr-node-pulse { fill: var(--c); opacity: 0; }
.sr-node.live .sr-node-pulse { animation: sr-ping 1.6s cubic-bezier(0,0,.2,1) infinite; transform-box: fill-box; transform-origin: center; }
.sr-node.live .sr-node-ring { fill: color-mix(in srgb, var(--c) 35%, #0F1B30); }
.sr-node-code { fill: #fff; font: 700 21px var(--display); text-anchor: middle; }
.sr-node-name { fill: #DCE5F2; font: 600 16px var(--display); text-anchor: middle; }
.sr-node-credits { fill: #8FA6C8; font: 13px var(--mono); text-anchor: middle; }
.sr-edge { fill: none; stroke-width: 3.5; stroke-linecap: round; }
.sr-edge.settled { stroke: var(--r); stroke-dasharray: 10 8; animation: sr-flow 1.1s linear infinite; }
.sr-edge.failed { stroke: #4B5B76; stroke-dasharray: 3 7; stroke-width: 2; }
.sr-edge.pending { stroke: #9DB8FF; stroke-dasharray: 6 6; animation: sr-flow .8s linear infinite; }
marker path.settled { fill: #E6EDF7; } marker path.failed { fill: #4B5B76; } marker path.pending { fill: #9DB8FF; }
.sr-edge-label rect { fill: #111E35; stroke: #2A3B5A; }
.sr-edge-label text { fill: #DCE5F2; font: 600 12.5px var(--mono); text-anchor: middle; }
.sr-edge-label.failed text { fill: #7F93B3; } .sr-edge-label.pending text { fill: #9DB8FF; }
.sr-map-empty { fill: #4F6488; font: 15px var(--display); text-anchor: middle; }
.sr-roundline { margin: .55rem .2rem 0; font-size: .8rem; color: var(--ink-2); }
.sr-roundline b { font: 600 .85rem var(--mono); color: var(--ink); }

/* ---------- conversation feed ---------- */
.sr-feed { display: flex; flex-direction: column; gap: .2rem; }
.sr-turn { display: grid; grid-template-columns: 1.3rem minmax(0, 1fr); gap: .5rem; padding: .55rem 0; border-bottom: 1px solid var(--line); }
.sr-turn-no { margin: .2rem 0 0; font: 600 .72rem var(--mono); color: var(--ink-3); text-align: right; }
.sr-turn-body { display: flex; flex-direction: column; gap: .35rem; min-width: 0; }
.sr-line { display: grid; grid-template-columns: 1.45rem minmax(0, 1fr); gap: .55rem; align-items: start; }
.sr-line.reply { margin-left: 1.6rem; }
.sr-head { margin: .1rem 0 0; font-size: .86rem; line-height: 1.45; color: var(--ink-2); }
.sr-head b { color: var(--ink); font-weight: 600; }
.sr-terms { display: inline-block; padding: 0 .45rem; border-radius: 6px; font: 600 .78rem/1.6 var(--mono); color: var(--ink);
  background: color-mix(in srgb, var(--r) 14%, #fff); }
.sr-note { font-size: .75rem; color: var(--ink-3); margin-left: .2rem; }
.sr-msg { margin: .15rem 0 0; font-size: .86rem; color: var(--ink); font-weight: 500; }
.sr-reason { margin: .15rem 0 0; font-size: .82rem; line-height: 1.5; color: var(--ink-2); max-width: 72ch; overflow-wrap: anywhere; }
.sr-decision { font-size: .68rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; padding: .08rem .45rem; border-radius: 99px; }
.sr-decision.accept { background: #E3F5EC; color: #17684A; }
.sr-decision.reject { background: #FBE7E6; color: #A02D36; }
.sr-decision.counter { background: #FFF1D6; color: #8A5A00; }
.sr-outcome { margin: 0 0 0 2rem; font-size: .76rem; color: var(--ink-3); }
.sr-outcome.ok { color: #17684A; font-weight: 600; }
.sr-outcome.alert { color: #A02D36; font-weight: 600; }
.sr-wait { color: var(--ink-3); font-style: italic; }
.sr-dots { display: inline-flex; gap: 3px; margin-left: .35rem; vertical-align: middle; }
.sr-dots i { width: 4px; height: 4px; border-radius: 50%; background: currentColor; opacity: .3; animation: sr-dot 1.2s infinite; }
.sr-dots i:nth-child(2) { animation-delay: .15s; } .sr-dots i:nth-child(3) { animation-delay: .3s; }
.sr-event { margin: .3rem 0; padding: .4rem .65rem; border-radius: 8px; background: #F3ECFB; color: #5B2E91; font-size: .8rem;
  display: flex; flex-wrap: wrap; align-items: baseline; gap: .2rem .5rem; }
.sr-event b { font-weight: 700; }
.sr-event small { color: #7F5BA8; font-size: .72rem; }

/* ---------- results ---------- */
.rs-head { border-radius: 14px; padding: 1rem 1.2rem 1.1rem; background: var(--paper); border: 1px solid var(--line); margin: .2rem 0 1.2rem;
  border-left: 5px solid var(--ink-3); }
.rs-head.good { border-left-color: var(--ok); } .rs-head.mixed { border-left-color: var(--warn); }
.rs-kicker { margin: 0; font-size: .74rem; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--ink-3); }
.rs-verdict { margin: .25rem 0 .9rem; font: 700 1.3rem/1.3 var(--display); color: var(--ink); letter-spacing: -.01em; }
.rs-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; }
.rs-stat { margin: 0; }
.rs-stat p { margin: 0; }
.rs-stat-label { font-size: .8rem; color: var(--ink-2); font-weight: 600; }
.rs-stat-value { display: flex; align-items: baseline; gap: .45rem; flex-wrap: wrap; margin: .15rem 0 !important; font-variant-numeric: tabular-nums; }
.rs-stat-value span { font: 600 1.15rem var(--display); color: var(--ink-3); }
.rs-stat-value i { font-style: normal; color: var(--ink-3); }
.rs-stat-value b { font: 700 1.6rem var(--display); color: var(--ink); }
.rs-delta { font: 600 .78rem var(--mono); padding: .05rem .4rem; border-radius: 99px; background: #EEF1F5; color: var(--ink-2); }
.rs-delta.good { background: #E3F5EC; color: #17684A; } .rs-delta.bad { background: #FBE7E6; color: #A02D36; }
.rs-stat-note { font-size: .74rem; color: var(--ink-3); }
.sr-round-end { display: flex; align-items: center; gap: .8rem; flex-wrap: wrap; padding: .6rem 0 .2rem; }
.sr-round-end p { margin: 0; font-size: .75rem; color: var(--ink-3); font-weight: 600; }
.sr-round-end ul { list-style: none; display: flex; gap: .9rem; margin: 0; padding: 0; flex-wrap: wrap; }
.sr-round-end li { margin: 0; display: inline-flex; align-items: center; gap: .3rem; }
.sr-notes { margin-top: .3rem; font-size: .8rem; }
.sr-notes > summary { cursor: pointer; color: var(--ink-2); font-weight: 600; padding: .2rem 0; }
.sr-note-entry { margin: .3rem 0 0 1rem; }
.sr-note-entry summary { cursor: pointer; display: flex; align-items: center; gap: .4rem; color: var(--ink-2); }
.sr-note-entry small { color: var(--ink-3); font-family: var(--mono); }
.sr-note-entry dl { margin: .2rem 0 .4rem 1.9rem; }
.sr-note-entry dt { margin-top: .35rem; font-size: .7rem; color: var(--ink-3); font-weight: 600; }
.sr-note-entry dd { margin: 0; line-height: 1.5; color: var(--ink); max-width: 72ch; }
.sr-empty { color: var(--ink-3); font-size: .85rem; padding: .8rem 0; }

@keyframes sr-blink { 0%, 100% { opacity: 1; } 50% { opacity: .35; } }
@keyframes sr-ping { 0% { opacity: .55; transform: scale(.9); } 100% { opacity: 0; transform: scale(1.7); } }
@keyframes sr-flow { to { stroke-dashoffset: -18; } }
@keyframes sr-dot { 0%, 60%, 100% { opacity: .25; } 30% { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .sr-hero *, .sr-map *, .sr-feed * { animation: none !important; } }
@media (max-width: 1100px) { .sr-strip-row { grid-template-columns: 1.45rem 1fr auto; } .sr-strip-stock, .sr-strip-doing { grid-column: 2 / -1; }
  [data-testid="stColumn"]:has(.sr-map) { position: static; } }
@media (max-width: 900px) { .sr-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); } .rs-stats { grid-template-columns: 1fr; } }
@media (max-width: 640px) {
  .block-container { padding-top: 3.2rem; }
  .sr-line.reply { margin-left: .8rem; }
  .sr-steps { grid-template-columns: 1fr; }
}
"""


def _scope(css: str) -> str:
    """Raise specificity of custom component rules above Streamlit's markdown styles."""

    def prefix(match: re.Match[str]) -> str:
        selectors = match.group(2)
        if not re.search(r"\.(sr|sa|rs)-|marker path", selectors):
            return match.group(0)
        scoped = ", ".join(".stApp " + part.strip() for part in selectors.split(","))
        return f"{match.group(1)}{scoped} {{"

    return re.sub(r"(^|[{};]\s*)([^{};@]+?)\s*\{", prefix, css, flags=re.M)


APP_CSS = "<style>" + _scope(_RAW_CSS) + "</style>"


def section(title: str) -> None:
    """A compact section heading, without the anchor link Markdown headings add."""
    st.markdown(f'<p class="sa-section">{escape(title)}</p>', unsafe_allow_html=True)


def facts(rows: list[tuple[str, object]]) -> None:
    """Label/value pairs as a compact definition list."""
    items = "".join(f"<dt>{escape(label)}</dt><dd>{escape(str(value))}</dd>" for label, value in rows)
    st.markdown(f'<dl class="sa-facts">{items}</dl>', unsafe_allow_html=True)
