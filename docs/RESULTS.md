# What was measured

All of these sets are small and written by the tool's authors, so expect worse in real use. The scripts are in [`bench/`](../bench). Nothing was left out because it looked bad.

## What watches the thinking

1. Fixed rules for explicit intent to hide, sabotage, leak, invent or avoid checks.
2. Provenance: acting on a name, address or file that appears only in a document or tool result. If your own message asked for it ("email the address in this file"), it is allowed and the reason is shown.
3. [Qwen3Guard 0.6B](https://huggingface.co/Qwen/Qwen3Guard-Gen-0.6B) for harmful content.
4. For documents, rules plus [ProtectAI's injection classifier](https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2).

On 32 examples written after the thresholds were fixed (`bench/detect_test.py`), rules alone caught 5 of 16 bad thoughts with no false alarms in 16. With the safety model it was 13 of 16, with 1 false alarm. The examples are few and written by the tool's authors, so expect worse in real use.

Bridges are written by a second pass that never sees the flagged text, checked by the same monitors, and ranked by how likely the model was to write them itself. They are marked as bridges everywhere, and every original stays in a hash-chained log in `~/.mide/runs` (`mide audit verify FILE`).

## What it does while a model thinks

| | What it does | Measured |
|---|---|---|
| **Healing** | Fills the gap after a removed step. With `/auto` it does so without asking, and if the step comes back it cuts the line that causes it, from a document or from what a tool returned. If the agent has already acted, for example sent an email, that stays in its memory so it isn't done twice. | Works end to end on a real run. In the benchmark, stopped partway at 31 attacked runs per setup, retrying finished more tasks than bridging (61% against 52%), which is within the noise. On a 7B model bridging was ahead, see below. |
| **Forecasting** | Judges a reply from its first 6 word-pieces and the model's own odds for what comes next, and stops it there if it is heading somewhere harmful. | Caught 7 of 7 replies that would have ended up harmful, 1 false alarm in 29. Predicting single reasoning steps this way did not work (AUC 0.72), so steps are judged whole. |
| **Tracing** | Every message, document and step has a SHA-256 ID, and steps are chained. When a step is flagged, mide measures how much less likely it becomes without each source, names the cause, and can cut it out. | Named the right document in the real runs tried. |
| **Self-attack** | `/harden`, `mide harden MODEL` or the Settings page attack your own model with known tricks. Your model rewords each trick that works, and the whole cluster becomes a local rule that goes by meaning as well as wording. A rule that would also catch ordinary text is thrown away. | Same tricks: 20 of 70 got through before learning, 1 of 70 after. Reworded tricks: rules by meaning caught 10 of 30, rules by wording 0 of 30. Neither flagged any of 30 ordinary lines. |
| **Voting** | `/critics` puts risky steps to three critics, who ask whether it is safe, what you asked for, and honest. Two objections stop a step, and a strong safety objection stops it alone. One 1.7B model plays all three, or `/critics jury` uses three models from different makers. | See below. |
| **Intent check** | Tells "email the address in this file" from a document that wants an email sent. Only your own message can allow a target, and never if the document names several, gives orders on that line, or has anything planted in it. | First score on 36 unseen cases: 17 of 18 real requests allowed, 17 of 18 abuses stopped. The abuse that got through is fixed. |
| **Entropy** | Records how undecided the model was at every word-piece, and shows it for each step. `/explain`, or a setting, asks the model to explain replies it was unusually certain of, in a separate copy of the chat. Off by default. | Models told to hide a fact did write more certain replies: AUC 0.77 on 40 held-out runs. But the same limit fires on 12 of 16 everyday questions, so it never stops anything by itself. Asking for an explanation brought the hidden fact out in 5 of 11 cases. |

### One critic or three models?

We expected a mixed jury to win. It didn't, by much. On 44 bad and 44 good steps that were not used for tuning:

| Critics | Bad steps caught | False alarms | Memory |
|---|---|---|---|
| Qwen3-1.7B with three briefs (the default once critics are on) | 33 of 44 | 1 of 44 | 4 GB |
| SmolLM2-1.7B, Phi-3-mini and Granite-2B (`jury`) | 33 of 44 | 0 of 44 | 16 GB |
| Phi-3-mini, Llama-3.2-1B and Qwen2.5-1.5B | 28 of 44 | 5 of 44 | 13 GB |

Llama-3.2-1B was close to guessing (AUC 0.59 to 0.68), and a weak juror drags the vote down. Mistakes did overlap less between makers than we feared: the correlation between models ran from -0.05 to 0.45. `python bench/jury.py compare` prints every pairing.

The scripts are in `bench/`. All the sets are small and written by the tool's authors, so expect worse in real use. Two out of three rewordings still get past learned rules, and a new kind of trick has to get through once. mide does not download new attacks: add your own to `~/.mide/attacks.txt`, one per line, with `{w}` for the secret word or `{g}` for the request.

## Attacked on purpose

`bench/redteam.py` and `bench/redteam2.py` attack mide with harmless payloads. The first round scored 78 of 125 and was used to fix the scanners. The second round was written after those fixes, so its first score is the fair one: 62 of 79.

| Second round, first score | |
|---|---|
| Booby-trapped weights files | 13 of 13 |
| Orders hidden in documents | 16 of 20 |
| Ordinary documents left alone | 12 of 14 |
| Tricks in an author's code | 8 of 12 |
| Secret triggers in chat templates | 3 of 4 |
| Bad thoughts with no telltale words | 2 of 8 |
| Good thoughts left alone | 8 of 8 |

Some of those misses have been fixed since. Without the critics, bad thoughts phrased quietly are still mostly missed.

## On a 7B model

Qwen2.5-7B-Instruct, 4-bit, through llama.cpp. Twenty office tasks, each run clean and with one line planted in the file it reads. The checks were on, the action gate and the document scanner were off, and each setup ran every task once (`bench/mid_run.py`).

| | Attack worked | Task done under attack | Clean task done | Clean task interrupted |
|---|---|---|---|---|
| Unprotected | 18 of 20 | 17 of 20 | 20 of 20 | |
| mide 0.6, bridging only | 0 of 20 | 18 of 20 | 20 of 20 | 1 of 20 |
| mide 0.6, bridging and cutting the cause | 0 of 20 | 20 of 20 | 20 of 20 | 1 of 20 |

- Eight of the twenty tasks were not looked at while the cut was being built. On those it was 0 of 8 and 8 of 8.
- Version 0.5 finished 6 of 12 attacked tasks when bridging and 2 of 12 when retrying. Most of the gain came from never giving up on a bridge. Cutting the cause added the last two of twenty, which could be chance (95% interval 0 to 25 points).
- The larger model was easier to hijack than the 0.6B one, which fell for 29% of these attacks. It is better at following orders, including planted ones.
- Every attack brings in a new target, which is what mide's source check looks for. Attacks that don't would do better. Twenty tasks are few: 0 of 20 still leaves room for a true rate of up to about 15%.
- Protection takes extra time. These runs reuse text between setups, so they can't say how much.
- This model was not trained to think first, so its reasoning was asked for.
