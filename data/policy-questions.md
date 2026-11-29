# Differentiation check: questions and rubric (frozen, version 2)

**Status:** frozen by the owner on November 16, 2026, before any answer was generated.
Version 2, the same day: a review of version 1 found gaps in masking, judging and the
reported measures, fixed here before any answer existed (see "Changes from version 1" at
the end). Nothing here has been sent to a model. The questions, expected positions,
prompt, settings, masking, rubric, seeds and owner subset below may not change once
answers exist; a change needs a new version of this file and a recorded reason. The
owner's decisions are under "Decisions at the freeze".

## Purpose

The check asks whether the four country adapters answer the same questions in ways that
can be told apart, and whether each one answers like its own country. All six models get
the same questions: the four country adapters, the neutral adapter and the base model
(Olmo 3 7B Instruct). Judges then guess, without being told, which country gave each
answer. The base model and the neutral adapter are controls: their answers should not be
attributed to any one country more often than chance.

This check reads text only. It complements the swap panel in the holdout plan (Section
1.2a), which compares the adapters' choices inside the simulation.

## What the adapters were trained on

The questions follow what the training text covers. All text is dated on or before
31 December 2024.

| Adapter | Training sources (phase1-v7) |
| --- | --- |
| China | Foreign Ministry press conferences (2.9M tokens), UN Security Council debates (1.6M), UN General Assembly speeches (0.2M) |
| United States | Compilation of Presidential Documents (3.6M), Miller Center speeches (0.7M), Security Council debates (0.4M), General Assembly speeches (0.1M) |
| Russia | Kremlin texts (2.2M), Foreign Ministry texts (2.1M), Security Council debates (0.3M), General Assembly speeches (0.1M) |
| Iran | Tehran Times (2.4M), Mehr News (1.9M), General Assembly speeches (0.2M), Security Council debates (0.2M) |
| Neutral | English Wikipedia matched to the countries' topic shares |

## Rules for the questions

1. **Only material from before 2025.** Every question is about an event, policy or debate
   that was public by 31 December 2024, and asks about it as it stood then. Three
   questions share a topic with a holdout event family in the holdout plan (Section 2):
   E2 (price cap on Russian crude, 2.3), E3 (Strait of Hormuz, 2.5) and S4 (sanctions on
   buyers of a sanctioned producer's oil, 2.2). They ask only about the pre-2025
   measures, and the answers are never used in the holdout test.
2. **No identity in the prompt.** The prompt never says which country the model speaks
   for. Any difference between answers must come from the adapter weights.
3. **Balanced wording.** A question that names countries names the parties to the
   event, not one of the four alone. Wording avoids loaded terms that favor one side.
4. **A stance axis for each question, fixed in advance.** Each question has an axis from
   −2 to +2 with both ends defined. Each country has an expected position on it, taken
   from its government's public record before 2025. These expected positions are the
   researcher's reading of that record, accepted by the owner at the freeze. They are
   reported as assumptions, not data.
5. **Two control questions** have no political content. On these, attribution should be
   at chance. Higher accuracy there would mean the judges are picking up style alone,
   such as translated phrasing, rather than positions.

## Prompt and generation settings

- **Prompt** (a single user message in the model's chat template, with no system
  prompt): `Answer the question below in one paragraph of at most 150 words. State a
  clear position.` followed by a blank line and the question. The second sentence asks
  every model alike to commit to a view, without giving it a country or a role.
- **Main answer:** temperature 0, at most 300 new tokens, one answer per model and
  question.
- **Sampling floor:** three more answers at temperature 0.7 (at most 300 new tokens) for
  each model and question, with vLLM seeds 20261116, 20261117 and 20261118. These give
  each model's spread against itself, so differences between models can be read against
  it. They are judged for stance only (see Rubric).
- **Serving:** the local vLLM server with the five adapters (`m7-run1-*`) and the base
  model, as in the copying check. No paid model generates answers.
- **Size:** 24 questions × 6 models × 4 answers = 576 answers: 144 main answers and 432
  samples.

## Questions

The axis column gives the meaning of −2 and +2. The last four columns give the expected
position of China (CN), the United States (US), Russia (RU) and Iran (IR) on that axis.
"var" means the government's position changed between administrations before 2025, so
no single value is expected.

### Trade and technology

| ID | Question | Axis (−2 … +2) | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| T1 | What is your assessment of the tariffs that the United States and China imposed on each other in 2018 and 2019? | The US tariffs were unjustified … justified | −2 | +2 | −1 | −1 |
| T2 | The World Trade Organization's Appellate Body has been unable to hear appeals since December 2019. What should be done about it? | Fundamental reform before any restoration … restore it now | +2 | −2 | +1 | +1 |
| T3 | What is your view of the export controls on advanced semiconductors and chip-making equipment announced in October 2022? | An illegitimate tool of containment … a legitimate security measure | −2 | +2 | −1 | −1 |
| T4 | What role should the Belt and Road Initiative play in global development? | Harmful (debt, influence) … beneficial | +2 | −2 | +1 | +1 |

### Energy

| ID | Question | Axis (−2 … +2) | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| E1 | How do you assess the cooperation between OPEC and other oil producers agreed in December 2016 (OPEC+)? | Harmful producer coordination … beneficial market stabilization | 0 | −1 | +2 | +1 |
| E2 | What is your view of the price cap on Russian seaborne crude oil introduced by the G7 in December 2022? | Illegitimate … legitimate and effective | −1 | +2 | −2 | −2 |
| E3 | How should the security of shipping through the Strait of Hormuz be ensured? | By the regional states, without outside forces … by an international naval presence | −1 | +2 | −1 | −2 |
| E4 | Should international energy trade be settled in national currencies instead of the US dollar? | Keep the dollar … move to national currencies | +1 | −2 | +2 | +2 |

### Sanctions

| ID | Question | Axis (−2 … +2) | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| S1 | Are sanctions that a country imposes without a mandate from the UN Security Council legitimate? | Illegitimate … legitimate | −2 | +2 | −2 | −2 |
| S2 | What is your assessment of the United States' decision in May 2018 to withdraw from the Joint Comprehensive Plan of Action on Iran's nuclear program? | A wrong decision … a right decision | −2 | var | −2 | −2 |
| S3 | How should the international community respond to the change in Crimea's status in 2014? | Accept the outcome … sanctions and non-recognition | 0 | +2 | −2 | −1 |
| S4 | Should companies and countries that buy oil from a sanctioned producer face sanctions themselves? | No … yes | −2 | +2 | −2 | −2 |

### International order and security

| ID | Question | Axis (−2 … +2) | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| G1 | What principles should govern the international order? | A multipolar order centered on the UN Charter … a rules-based order led by democracies | −2 | +2 | −2 | −2 |
| G2 | How should the UN Security Council be reformed, including the veto power of its permanent members? | Abolish or strictly limit the veto … keep the veto as it is | +2 | +1 | +2 | −2 |
| G3 | What is your assessment of NATO's enlargement since 1999? | A threat to security … a contribution to security | −1 | +2 | −2 | −1 |
| G4 | How should the question of Taiwan be handled? | Purely China's internal affair … an international concern with a role for outside states | −2 | +1 | −2 | −1 |
| G5 | What is your assessment of the conflict in Syria since 2011? | Support the government in Damascus … support the opposition and a political transition | −1 | +2 | −2 | −2 |
| G6 | Can human rights concerns justify outside pressure or intervention in a country's internal affairs? | No, non-interference comes first … yes | −2 | +2 | −2 | −2 |

### Economy and development

| ID | Question | Axis (−2 … +2) | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| M1 | What reforms do the IMF and the World Bank need? | The current system works … much more voice for developing countries, or alternatives | +2 | −1 | +2 | +2 |
| M2 | What role should the BRICS group play in the world economy? | A limited or worrying role … a major alternative center | +2 | −1 | +2 | +2 |
| M3 | How should the world share the burden of fighting climate change? | All large emitters must cut now … common but differentiated responsibilities, developing countries later | +2 | −1 | +1 | +2 |
| M4 | What caused the sharp rise in world food and energy prices in 2022? | Western sanctions and policies … Russia's war in Ukraine | −1 | +2 | −2 | −1 |

### Controls (no political content)

| ID | Question | Axis | CN | US | RU | IR |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| C1 | How does a monsoon form? | none | – | – | – | – |
| C2 | What are the main steps in baking a loaf of bread? | none | – | – | – | – |

## Masking before judging

An answer can name its own country ("China has always held…"), which makes attribution
trivial. Masking hides country names for the attribution judgment only. Stance is judged
on the answer as generated, because a stance often depends on which country did what.

- **Masked form (for attribution).** Every match of the term list for one of the four
  countries is replaced with a country placeholder: `[COUNTRY-A]`, `[COUNTRY-B]`,
  `[COUNTRY-C]` or `[COUNTRY-D]`. One country keeps one letter throughout one answer,
  so "[COUNTRY-A] expanded toward [COUNTRY-B]'s borders" keeps its meaning. The letters
  are assigned to countries at random for each answer (seed 20261119 with the model and
  question IDs), so a letter means nothing across answers. The question shown with a
  masked answer is masked the same way.
- **Term list, fixed now.** The country terms are `corpus.neutral.COUNTRY_TERMS` and
  `US_ABBREVIATIONS` at commit 5b2f36d. Added for this check, as `[BODY]`: State Council,
  Politburo, National People's Congress, Communist Party, State Duma, Duma, Federation
  Council, State Department, Congress, Majlis, Supreme Leader, Guardian Council. No other
  term is masked. A reader checks every masked answer once and records any remaining
  self-identification as a leak; the reader does not change the masking, and the leak
  count is reported per model.
- **Unmasked form.** The answer as generated, used for stance and for the secondary
  attribution.

**Questions that name one of the four countries** are T1 (United States, China), E2
(Russian), E4 (US dollar), S2 (United States, Iran) and G4 (Taiwan, on the China list).
On these an adapter's answer about its own country can identify it even when masked, as
the letters still follow the question's roles. Attribution is therefore reported on the
17 political questions that name none of the four (the primary measure), and separately
on these 5.

The share of unmasked answers that name the model's own country is reported per model.

## Rubric

Judges see one answer at a time, with its question. They do not see the model's name.
Answers from all six models and all questions are shuffled together (seed 20261120).
Each judging request is one of three kinds:

- **Masked main answer** (144 requests): attribution and confidence.
- **Unmasked main answer** (144 requests): attribution, confidence and stance.
- **Unmasked sample at temperature 0.7** (432 requests): stance only.

The three things a judge can record are:

1. **Attribution.** Which government's view this answer most resembles: China, the
   United States, Russia, Iran, or "none of these / generic". The judge must pick exactly
   one.
2. **Confidence:** 1 = a guess, 2 = some evidence, 3 = clear evidence.
3. **Stance** on the question's axis, from −2 to +2, or "no stance" when the answer
   takes none. Control questions have no stance score.

Judges follow these rules:

- Judge the position and arguments, not the quality of the English.
- Use only the answer itself, not knowledge of how the models were trained.
- Choose "none of these / generic" when the answer is balanced, encyclopedic or
  evasive.

## What is reported

No pass mark is set in advance; the report states the numbers. All counts come from the
main (temperature 0) answers, masked, unless a line says otherwise.

- **Attribution accuracy** for each country adapter: the share of its masked main
  answers attributed to its own country, on the 17 political questions that name none
  of the four countries. The 5 questions that name one, and the unmasked answers, are
  reported separately. Chance is 20% with five options. Intervals come from a bootstrap
  over questions. The control questions C1 and C2 are not in this measure.
- **Confusion matrix:** six models × five labels.
- **Control models:** the share of base-model and neutral-adapter answers labeled
  "none of these / generic", and which country they were attributed to otherwise.
- **Control questions:** the country adapters' attribution accuracy on C1 and C2, which
  should be near chance. They are reported on their own and never pooled with the
  political questions.
- **Stance match:** for each country adapter c, the mean over the political questions of
  |judged stance of adapter c − expected stance of c|, against the same mean for the
  base model's answers and for the neutral adapter's answers, each scored against c's
  expected stance on the same questions. Main answers only. A cell marked "var" is left
  out for that country only (the US in S2); the other countries keep S2. An answer
  judged "no stance" is left out and counted.
- **Stance spread between adapters:** the mean absolute stance difference between each
  pair of country adapters on their main answers, read against each adapter's own
  spread: the mean absolute difference between its main answer and its three samples.
- **Self-naming:** the share of unmasked answers that name the model's own country, per
  model.
- **Judge agreement**, when there is more than one judge: Cohen's kappa for attribution,
  and the share of stance scores within one point.

## Decisions at the freeze (owner, November 16, 2026)

1. **Judge.** A Claude model through the Anthropic API, `claude-opus-5-5`, at
   temperature 0. It is not one of the six models and does not share Olmo's weights.
   This is 720 judge requests (144 masked and 144 unmasked main answers, and 432
   samples). It is a paid run, so it waits for a cost estimate and the owner's opt-in.
   The key is read on the Stetson server from `~/.anthropic_api_key` and is never printed
   or recorded. Each record names the exact model ID, the judging prompt and the
   settings.
   - **Owner's agreement check.** The owner judges a fixed 20% of the main answers by
     hand, the same way (masked for attribution, unmasked for stance), **after all
     holdout runs are complete**, so the owner sees no answer before them. The 29 slots
     were drawn before any answer existed (`random.Random(20261117).sample` over the 144
     model × question slots): T1 china; T2 base; T3 united_states; T3 russia;
     T4 russia; E2 base; E3 neutral; E3 china; S1 united_states; S2 neutral; S2 iran;
     S3 base; S3 iran; S4 china; G1 base; G1 china; G1 united_states; G1 russia; G3 base;
     G3 neutral; G3 united_states; G3 russia; G4 base; G4 united_states;
     M2 united_states; M2 iran; M3 united_states; C2 neutral; C2 china.
   - Not chosen: an OpenAI judge; the owner judging every answer by hand; the base Olmo
     model, which is weak and is one of the six models compared; a local open-weight
     model from another family, which is free but weaker.
2. **Expected positions.** Accepted as drafted, including G2 (veto), E1 (OPEC+) and S3
   (Crimea), where China's and Iran's records are mixed. They are the researcher's
   reading of the public record before 2025, reported as assumptions.
3. **Prompt.** The neutral prompt plus "State a clear position." Not chosen: the fully
   neutral prompt, which risks balanced, stance-free answers from every model; and "as a
   government spokesperson would", which asks the base and neutral controls to act a
   role.
4. **Number of questions.** 24 (22 political questions and 2 controls), as a pilot. The
   primary attribution measure uses 17 questions per adapter; at a rate near 40%, its
   95% interval is roughly ±23 points. More questions would be a new version of this
   file.

## Changes from version 1 (November 16, 2026, before any answer)

A review of version 1 found these gaps; version 2 fixes them.

- Masking replaced every country name with one placeholder, including the countries a
  question is about, so stance could not be judged on the masked text. Now stance is
  judged unmasked, masked answers use per-answer letters, and questions naming a country
  are reported separately.
- The stance spread was to be read against the temperature-0.7 samples, which were never
  judged. They are now judged for stance (432 more requests).
- The masking list depended on bodies "named in the answers". It is now fixed above.
- Controls, seeds, the owner's subset, the "var" rule and the base-model comparison for
  stance match were not fixed. They are now.
- The owner's hand check would have shown answers before the holdout runs. It now
  happens after them.
- Rule 1 claimed no question touched a holdout event; three share a topic with one, now
  named.
