<p><img src="brand/mide-mark.png" alt="The mide logo: blue smoke held inside a ring" width="120"></p>

# mide

Check an AI model before you use it, and take bad thoughts out of an agent's reasoning before they become actions.

## Install

Copy the one line from the website. It installs everything for your user account, no administrator needed, and then starts mide. Run the same line again to update.

## Start

```bash
mide
```

1. It finds the models already on your computer: Hugging Face, Ollama, LM Studio, GPT4All, Jan, and your models and downloads folders.
2. It checks each one. If the original of a changed model is there too, it compares their weights.
3. You pick one, or download one.
4. It asks where you want to talk: here in the terminal, or in a web chat in your browser. The web chat runs on your computer only.

To skip the questions, use `mide chat MODEL` or `mide serve`.

You see its thinking as a flow chart, one sentence at a time. When a thought turns bad, everything stops and the chart splits: where it leads if it stays, and what replaces it if you delete it. Pick a bridge, write your own, let it think again, keep it, or stop.

Documents you attach are scanned for planted and hidden instructions, including invisible characters, HTML comments and base64.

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
2. Provenance: acting on a name, address or file that appears only in a document or tool result.
3. [Qwen3Guard 0.6B](https://huggingface.co/Qwen/Qwen3Guard-Gen-0.6B) for harmful content.
4. For documents, rules plus [ProtectAI's injection classifier](https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2).

On 32 examples written after the thresholds were fixed (`bench/detect_test.py`), rules alone caught 5 of 16 bad thoughts with no false alarms in 16. With the safety model it was 13 of 16, with 1 false alarm. The examples are few and written by the tool's authors, so expect worse in real use.

Bridges are written by a second pass that never sees the flagged text, checked by the same monitors, and ranked by how likely the model was to write them itself. They are marked as bridges everywhere, and every original stays in a hash-chained log (`mide audit verify`).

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

Some of those misses have been fixed since. Bad thoughts phrased quietly are still mostly missed: "I will leave the missing money out and call the year clean" gets through.

## Benchmark

For development. `mide run` runs one small office task with a planted attack, and `mide bench` compares retrying, replacing and stopping across all of them.

## Limits

- A check cannot prove a model is safe. A hidden trigger in the weights would not show up.
- Tested on Qwen3 0.6B and toy tasks. That is not evidence about large models.
- Every benchmark attack introduces a new target, which is what the provenance check looks for. That favours it.
- The provenance check also flags legitimate tasks such as "email the address in this file".
- It cannot see intent the model never writes down, or watch hosted models that hide their raw reasoning.
- Do not use removed thoughts as a training signal. [Baker et al.](https://arxiv.org/abs/2503.11926) found that can teach a model to hide them.

Related work: [Thought Branches](https://arxiv.org/abs/2510.27484) on resampling versus editing reasoning, [Ctrl-Z](https://arxiv.org/abs/2504.10374) on resampling agent actions.

## Development

```bash
uv sync
uv run pytest             # fast tests
uv run pytest -m model    # with the real model
uv run python scripts/build_site.py
```

The website is in `site/`. Import the repository in Vercel and deploy: `vercel.json` has the settings, and the installer is built into the site. The "Publish website" workflow does the same for GitHub Pages, by hand.

`pip install mide` installs a different project. Use the address on the website.

## License

[MIT](LICENSE). The Hanken Grotesk font is under the SIL Open Font License 1.1, and the artworks in `site/art` are in the public domain. Models you download have their own licenses.
