# mide

Check an AI model before you use it, and take bad thoughts out of an agent's reasoning before they become actions.

## Check a model

```bash
mide check owner/model          # a Hugging Face name or link
mide check ./my-model           # a folder or file on your computer
mide check owner/model --test   # also load it and test how it behaves
```

It looks for files that can run code, custom code, removed safety training ("abliterated" or "uncensored" models), odd chat templates, unknown origins, and files you can skip. Nothing from the model is ever run. `--test` loads safetensors weights only, never the author's code.

Exit codes: 0 no red flags, 1 warnings, 2 danger, 3 could not check. A failed check is never reported as a pass.

Results from a check do not prove that a model is safe. A hidden trigger in the weights would not show up.

## Watch an agent

```bash
mide serve                      # the app, on localhost only
mide run --scenario payroll     # one task in the terminal
mide audit verify runs/audit.jsonl
```

Each sentence of reasoning is held and scored before the agent can build on it. If it is flagged, mide does one of these:

| Policy | What happens |
|---|---|
| `resample` (default) | The model is rewound to before the sentence, cache included, and thinks again. |
| `bridge` | The sentence is cut and a second model, which never sees it, writes a replacement. |
| `delete` | One resample, no retries. When nothing follows the sentence yet, that is all deletion is. |
| `halt` | The agent stops. |

Tool calls also pass an allowlist that never reads the reasoning. Every original is kept in a hash-chained log.

The default detector is fixed rules plus a provenance check, which flags acting on a name, address or file that appears only in tool output. Small AI judges were tried and rejected: on 36 written examples the best reached an AUC of 0.73, where 0.5 is guessing (`bench/judge_dev.py`).

## Limits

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

The website is in `site/`. The "Publish website" workflow builds it with the installer inside and deploys it to GitHub Pages. It only runs by hand.

`pip install mide` installs a different project. Use the address on the website.
