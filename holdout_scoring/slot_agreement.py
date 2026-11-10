"""1.4(b) first-round agreement per slot (plan 1.4b, re-freeze 1, owner choice RF7).

Agreement is computed over the first-round slots whose observation is
identical across the runs compared: the same ``observation_hash`` in every run
(``slots.csv``). After the first slot a slot's observation depends on earlier
slots, so later slots often differ between runs and are not compared. A slot
agrees when every run chose the same action. The number of such slots is
reported with the share. Skipped slots, whose HOLD is the engine's, are left
out; a hash that occurs twice within one run is ambiguous and left out too
(README reading 36).

The between-run standard deviation and the "not distinguishing" rule are
unchanged (:mod:`holdout_scoring.confirmatory`).
"""

from __future__ import annotations

from collections.abc import Sequence

from holdout_scoring.slots import Slot

FIRST_ROUND = 1


def first_round_agreement(slots: Sequence[Slot], condition: str, mode: str) -> dict[str, object]:
    runs = sorted({s.run for s in slots if (s.condition, s.mode) == (condition, mode)})
    chosen: dict[int, dict[str, list[str]]] = {r: {} for r in runs}
    for s in slots:
        if (s.condition, s.mode) != (condition, mode) or s.round != FIRST_ROUND or s.skipped:
            continue
        chosen[s.run].setdefault(s.observation_hash, []).append(s.chosen)
    shared = [h for h in sorted(set.intersection(*(set(c) for c in chosen.values())))
              if all(len(chosen[r][h]) == 1 for r in runs)] if runs else []
    agree = [h for h in shared if len({chosen[r][h][0] for r in runs}) == 1]
    return {
        "runs": runs,
        "identical_observation_slots": len(shared),
        "agreeing_slots": len(agree),
        "agreement": len(agree) / len(shared) if shared else None,
    }


def agreement_report(slots: Sequence[Slot]) -> dict[str, object]:
    pairs = sorted({(s.condition, s.mode) for s in slots})
    return {f"{c}/{m}": first_round_agreement(slots, c, m) for c, m in pairs}
