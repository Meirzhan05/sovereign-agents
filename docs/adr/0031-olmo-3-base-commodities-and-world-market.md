# Olmo 3 base model, four commodities and a passive world market

On October 24, 2026, the owner made these choices, which follow ADR 0030's
per-country fine-tuning decision.

**Base model: Olmo 3 7B Instruct.** Each country's adapter is trained on
`allenai/Olmo-3-7B-Instruct`. Its stated training-data cutoff is December 2024,
and its pretraining mix (`allenai/dolma3_mix-6T-1025`) is public. That lets the
holdout be checked against what the model actually saw, not just its stated
cutoff. Its 65,536-token context fits recorded prompts of up to about 10,500
tokens. It was compared with OLMo 2, Qwen3 8B, Gemma 4, Llama 3.1 8B and Phi-4.
OLMo 2's 4,096-token context is too short. Qwen3, Gemma 4, Llama 3.1 and Phi-4
do not publish their training data, and Qwen3 does not state a cutoff.

The trade-off is that Olmo 3 is English only. Country documents used for
training are English: official English versions and English translations. This
narrows the October 20 data search, which collected English and original-language
sources. Original-language material is kept for a possible later robustness
check on a multilingual model. English-only training follows from the base-model
choice and can be revisited later, for example with a multilingual base model.

English-only training has known effects on the results. Official English
versions are written for foreign audiences, so the models learn each
government's outward voice more than its domestic reasoning. Governments choose
what to translate. US documents are native English while the others are
translations, which is an asymmetry between countries. Shared English phrasing
may make the countries sound more alike and understate their differences. Iran
has the least official English text. Each document's corpus record states
whether it is an original English text, an official translation or a machine
translation, and these effects are reported as limitations.

Iran stays in the simulation (owner decision, October 24) despite having the
weakest data in every category. Its estimates are labeled, and the gaps are
reported as limitations.

**Training method: LoRA, with QLoRA as a fallback.** Each country gets a LoRA
adapter on the frozen base, and all five adapters (four countries and one
neutral control) use one shared recipe. The comparison runs have two separate
conditions: the untuned base model with no adapter (ADR 0030), which shows
what the base model already does, and the neutral adapter on all four
countries, which shows what fine-tuning with this recipe does without
country-specific documents. A country effect is the difference between the
country adapters and the neutral adapter. Training runs in two stages: continued
pretraining on country documents, then supervised fine-tuning on question-and-
answer pairs and simulation-format examples. (Amended by owner decision,
November 5, 2026, holdout plan 3.7: the first training run uses no
simulation-format examples; they are a backup, written and trained only if an
adapter fails the adapter training JSON check defined there.) Simulation-format answers must not
come from `gpt-6-luna` runs, so that no other model's decisions are copied into
the countries. QLoRA is used where long examples do not fit on one 24 GB GPU. Full
fine-tuning does not fit this hardware. Small LoRA adapters let vLLM serve all
five on one base model. DoRA is deferred: it may be tried later as a side
experiment, after confirming whether vLLM can serve DoRA adapters without
merging each one into a full model copy.

**Cutoff and holdout.** Training documents end in December 2024. Months from
January 2025 to the latest available data form the holdout, to be confirmed by
probing the model and searching its training data for test events. Each round
represents one month (owner decision, October 19).

The December 2024 cutoff applies to pretraining only. Olmo 3 7B Instruct's
post-training data (the Dolci SFT, DPO and RL sets) contains some April–May 2025
tariff facts, such as the "Liberation Day" tariffs, the 145% US tariff on China
and the May tariff truce. The owner decided on October 26, 2026 to keep Olmo 3
7B Instruct. Once the Stetson server is reachable, the model is probed on every
test event, and any event it already knows is excluded from scoring.

**Commodities.** Crude oil, natural gas (pipeline and LNG), soybeans and wheat.
They cover the main real flows among the four countries: Russia, Iran and the US
to China for oil, Russia and the US to China for gas, the US to China for
soybeans, and Russia to Iran and China for wheat. More commodities are added only
after these work.

Iran's crude exports to China are mostly not recorded as Iranian in China's
customs data. The owner decided on October 26, 2026 that the Iran-to-China oil
flow is scored against tanker-tracking estimates (for example UANI, or Kpler if
Stetson has access), labeled as estimates in the data catalog and in reports,
not against China's customs data.

**Passive world market.** Countries can also buy from or sell to an outside
market at the real monthly world price. The market is not an AI agent and is
not fine-tuned. Each country's need is its real total import need, and the
agent decides how to split it among the other three countries and the market.
The alternative, a closed world where each country's need equals its real
imports from the other three, would build the observed split into the inputs
and leave sanctioned countries nowhere to switch to. This revises the October 19
deferral of a rest-of-world market, which assumed it would need its own model.

Each country's import need is lagged by one month (owner decision, October 26,
2026): the need a country sees in a round comes from the previous month's data.
The simulation then has the same information as the forecasting baselines it is
compared with, which also see only data published up to the previous month.

The market needs frictions so it does not replace trade among the four:
transport costs, long-term contracts, sanction rules limiting a country's market
access, and limits on how much it supplies at once. Their design is still open,
along with the price series used (the World Bank Pink Sheet is the leading
candidate) and how annual or marketing-year food data is spread across months.
