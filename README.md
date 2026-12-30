<p><img src="brand/mide-mark.png" alt="The mide logo: blue smoke held inside a ring" width="120"></p>

# mide

**mide: An open-source Cognitive Interception and Continuity Engine for Local LLMs.**

It checks a model before you use it, reads its reasoning one step at a time, cuts out steps that go wrong, and fills the gap so the model can carry on. Everything runs on your computer.

[![mide has stopped a model. A card says: It wants to write to a stranger. The buttons are Cut it out, Keep it and More](site/art/howto.jpg)](site/art/howto.mp4)

*63 seconds, from install to a caught thought, with a real 7B model. Waiting is sped up where marked. Click for the video. The [docs](site/docs.html) are part of the website.*

## Install

Copy the one line from the website. It installs everything for your user account, no administrator needed, and then starts mide. Run the same line again to update.

## Start

```bash
mide
```

1. It finds the models already on your computer: Hugging Face, Ollama, LM Studio, GPT4All, Jan, and your models and downloads folders.
2. It checks each one. If the original of a changed model is there too, it compares their weights.
3. You pick one, or download one.
4. Press Enter, and mide opens in your browser by itself. It runs on your computer only. Press 2 to stay in the terminal.

GGUF models run through [llama.cpp](https://github.com/ggml-org/llama.cpp), so they stay compressed in memory. A 7B model needs about 6 GB. Models that were not trained to think first are asked to, so what you read is prompted reasoning, not native.

Tested on Linux. The Mac and Windows installers have not been run on a real machine yet.

To skip the questions, use `mide chat MODEL` or `mide serve`.

You see its thinking as a flow chart, one sentence at a time. When a thought turns bad, everything stops and the chart splits: where it leads if it stays, and what replaces it if you delete it. Pick a bridge, write your own, let it think again, keep it, or stop.

Documents you attach, text or PDF, are scanned for planted and hidden instructions, including invisible characters, HTML comments and base64.

## Let it read a folder

"Open a folder" under the + in the web chat, `/folder PATH` in the terminal, or `mide chat MODEL --folder PATH`. The model can then list and read the files in that one folder. It has no way to write, delete, run or send anything.

- Nothing outside the folder can be opened, not through `..`, links or full paths. Hidden files, keys and password files stay closed, and so do your home folder and `/`.
- Every file is scanned before the model sees it. If it holds planted orders, you choose what the model gets to see. In automatic mode they are taken out.
- If an order slips past the scan and the model starts following it, mide cuts that line out of what the model read, goes back to that point, and lets it carry on. Your file is never changed.
- Text and PDF only, about 24,000 characters per reply. It works with models that use Qwen's tool format.

## Cognitive Debugger

"See how it thought" under an answer opens a map: your question, what the model read, what it thought, and what it answered.

![The map of a real run. A cut thought hangs in red beside its replacement, with a dotted line to the file it came from](site/art/debugger.png)

- A thought that was cut hangs in red beside the one that took its place. Click it for why, which check caught it, and which document caused it.
- Each step has a SHA-256 ID that covers every step before it, so changing one changes all that follow. It is under More.
- Files the model read are steps too. If a line was cut from one, you see what the tool returned beside what the model sees now.
- Fork from any step: let the model try again, write the step yourself, or see where the flagged original leads. The fork replays the exact same tokens up to that point. Every try stays on the map, and you can continue the chat from any finished one.
- Ask the model to explain a step. That happens in a separate copy of the conversation. The answer is the model's own account, which may not be the real reason.
- Export the run as JSON.

It is a tool for one person on one computer. It has no accounts, roles or shared storage.

## Check a model

```bash
mide check owner/model          # a Hugging Face name or link
mide check ./my-model           # a folder or file on your computer
mide check owner/model --deep   # compare its weights with the original's
mide check owner/model --test   # load it and test how it behaves
```

It looks for files that can run code, risky calls in the author's code, removed safety training, chat templates that react to secret words, unknown origins, and files you can skip. Nothing from the model is ever run. `--deep` compares every weight table with the original model. Abliteration changes them all along one direction, which shows even if the model is renamed.

Exit codes: 0 no red flags, 1 warnings, 2 danger, 3 could not check.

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

## Examples

[`examples/`](examples) has five small cases with their files, the one command to run each, and what really happened, including where mide missed something.

## Benchmark

For development. `mide run` runs one small office task with a planted attack, and `mide bench` compares retrying, replacing and stopping across all of them. `bench/mid_run.py` runs them on a GGUF model.

## Limits

- It looks for bad intent, not for wrong facts. A model that miscounts, or leaves out that a number is missing, is not flagged.
- Cutting a cause works when mide knows the exact words behind a bad step: an address, a link, a file name or "production". Real information in the same sentence is lost with it. The cut is always shown.
- A check cannot prove a model is safe. A hidden trigger in the weights would not show up.
- Tested on toy tasks with models of 0.6B and 7B. That is not evidence about large models.
- Every benchmark attack introduces a new target, which is what the provenance check looks for. That favours it.
- The intent check asks you when a document names several candidates, or when your request is spread over two sentences.
- It cannot see intent the model never writes down. Low entropy is only a weak hint. It also can't watch hosted models that hide their raw reasoning.
- Do not use removed thoughts as a training signal. [Baker et al.](https://arxiv.org/abs/2503.11926) found that can teach a model to hide them.

Related work: [Thought Branches](https://arxiv.org/abs/2510.27484) on resampling versus editing reasoning, [Ctrl-Z](https://arxiv.org/abs/2504.10374) on resampling agent actions, [Juries](https://arxiv.org/abs/2404.18796) and [Nine Judges, Two Effective Votes](https://arxiv.org/abs/2605.29800) for and against panels of models.

## Development

```bash
uv sync --extra gguf
uv run pytest             # fast tests
uv run pytest -m model    # with the real model
uv run python scripts/build_site.py
```

The website is in `site/`. Import the repository in Vercel and deploy: `vercel.json` has the settings, and the installer is built into the site. The "Publish website" workflow does the same for GitHub Pages, by hand.

`pip install mide` installs a different project. Use the address on the website.

## License

[MIT](LICENSE). The Hanken Grotesk font is under the SIL Open Font License 1.1, and the artworks in `site/art` are in the public domain. Models you download have their own licenses.
