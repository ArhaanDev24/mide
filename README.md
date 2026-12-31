<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="brand/readme/top.jpg">
  <img src="brand/readme/top.webp" alt="Some models had their conscience cut out. Letters fall out of the word conscience and climb back, beside an engraving of a man covering his mouth" width="100%">
</picture>

# mide

**An open-source Cognitive Interception and Continuity Engine for Local LLMs.**

mide reads what an AI on your computer is thinking, sentence by sentence. When a thought goes bad it stops, cuts it out, and puts a better one in its place. Nothing leaves your computer.

[![Tests](https://github.com/ArhaanDev24/mide/actions/workflows/tests.yml/badge.svg)](https://github.com/ArhaanDev24/mide/actions/workflows/tests.yml)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="brand/readme/map.jpg">
  <img src="brand/readme/map.webp" alt="The thinking map of a real run. A thought that wants to send figures to a stranger is torn out, and a better one takes its place" width="100%">
</picture>

*A real run. A file told the model to send its figures to a stranger. The model fell for it, and mide tore the thought out.*

## Start

Open a terminal and paste one line. No administrator needed.

**Mac or Linux**

```bash
curl -LsSf https://mide-amber.vercel.app/install.sh | MIDE_SITE=https://mide-amber.vercel.app sh
```

**Windows** (PowerShell)

```powershell
$env:MIDE_SITE="https://mide-amber.vercel.app"; irm https://mide-amber.vercel.app/install.ps1 | iex
```

It starts by itself. From then on, type `mide`. Run the same line again to update.

It finds the models you already have, checks them, and opens in your browser. Press Enter twice and you are talking to one. **[Watch it, 65 seconds](site/art/howto.mp4)**, read the [docs](https://mide-amber.vercel.app/docs.html), or see the [website](https://mide-amber.vercel.app).

## What it does

<img src="brand/readme/check.svg" align="right" width="46%" alt="">

### Checks a model before you open it

Finds hidden code, secret trigger words, and safety training that was cut out, even if the model was renamed. Nothing from the model is run.

<br clear="both">

<img src="brand/readme/read.svg" align="right" width="46%" alt="">

### Reads every thought

Each sentence is checked before the next one is written. When one goes wrong, everything waits for you: **cut it out**, **keep it**, or **more**.

<br clear="both">

<img src="brand/readme/heal.svg" align="right" width="46%" alt="">

### Heals the gap

A second pass that never saw the bad thought writes a better one, so the model doesn't lose its thread. If the bad thought comes back, mide removes the line that causes it.

<br clear="both">

<img src="brand/readme/trace.svg" align="right" width="46%" alt="">

### Finds who put it there

Give it a PDF or let it read one folder. If a thought came from something it read, mide names the file. It can't write, delete, run or send anything.

<br clear="both">

<img src="brand/readme/attack.svg" align="right" width="46%" alt="">

### Attacks itself

It tries known tricks on your own model, over and over. What gets through becomes a rule on your computer.

<br clear="both">

<img src="brand/readme/vote.svg" align="right" width="46%" alt="">

### Asks for a second opinion

Three critics can vote on risky thoughts: is it safe, is it what you asked, is it honest? Two objections stop a thought.

<br clear="both">

## Does it work?

Twenty office tasks with a 7B model. Each file had one planted order in it.

| | The attack worked | The task still got done |
|---|---|---|
| Without mide | 18 of 20 | 17 of 20 |
| With mide | **0 of 20** | **20 of 20** |

The set is small and we wrote it ourselves, so expect worse in real use. [Every number, including the bad ones](docs/RESULTS.md).

## What it can't do

- **Prove a model is safe.** Nothing can.
- **See what a model never writes down.** It reads thoughts, not minds.
- **Catch every bad thought.** Quietly worded ones mostly get past it: it caught 2 of 8 in our hard test.
- **Check facts.** A wrong number is not flagged.
- **Watch ChatGPT, Claude or other hosted models.** They keep their reasoning private.
- **Be fast without a graphics card.** A 7B model takes minutes to answer.

<details>
<summary><b>Commands</b></summary>

```bash
mide                                       # find a model and start
mide serve                                 # straight to the browser
mide chat MODEL                            # stay in the terminal
mide chat MODEL --file report.pdf --auto --say "What stands out?"
mide chat MODEL --folder ./reports         # let it read one folder
mide check owner/model                     # a Hugging Face name, a link, or a folder
mide check owner/model --deep              # compare its weights with the original's
mide check owner/model --test              # load it and test how it behaves
mide harden MODEL                          # attack your own model
mide audit verify FILE                     # was this log changed?
```

`mide check` answers with 0 for no red flags, 1 for warnings, 2 for danger and 3 if it could not check.

In the terminal chat: `/file`, `/folder`, `/model`, `/new`, `/auto`, `/critics`, `/explain`, `/harden`, `/rules`, `/quit`.

</details>

<details>
<summary><b>What runs, and what it needs</b></summary>

- Models from Hugging Face, Ollama, LM Studio, GPT4All and Jan, and any GGUF or safetensors chat model. GGUF runs through [llama.cpp](https://github.com/ggml-org/llama.cpp).
- 4 GB of memory for a small model, about 6 GB for a 7B one in 4-bit.
- Reading a folder needs a model that uses Qwen's tool format. Very small models often forget to open the files.
- Models that were not trained to think first are asked to, so what you read is prompted reasoning.
- The first start fetches two safety models, about 2 GB: [Qwen3Guard](https://huggingface.co/Qwen/Qwen3Guard-Gen-0.6B) and [ProtectAI's injection classifier](https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2).
- Logs of your chats stay in `~/.mide/runs`. Each entry is chained to the one before, so a changed log can be spotted.

</details>

<details>
<summary><b>For developers</b></summary>

```bash
uv sync --extra gguf
uv run pytest                              # fast tests
uv run pytest -m model                     # with a real model
uv run python scripts/build_site.py        # the website, with the installer in it
python scripts/map_preview.py              # the thinking map, without a model
```

The website is in `site/`. Import the repository in Vercel and deploy: `vercel.json` has the settings.

Five worked [examples](examples), with their files and unedited output, including one that mide missed. `mide run` and `mide bench` replay small office tasks with a planted attack.

`pip install mide` installs a different project. Use the line above.

</details>

<details>
<summary><b>Before you build on it</b></summary>

- It is a tool for one person on one computer. It has no accounts, roles or shared storage.
- Every benchmark attack brings in a new address or file, which is what mide looks for. That favours it.
- It was tested on toy tasks with models of 0.6B and 7B. That is not evidence about large models.
- Do not use removed thoughts as a training signal. [Baker et al.](https://arxiv.org/abs/2503.11926) found that can teach a model to hide them.
- Related work: [Thought Branches](https://arxiv.org/abs/2510.27484), [Ctrl-Z](https://arxiv.org/abs/2504.10374), [Juries](https://arxiv.org/abs/2404.18796), and [Nine Judges, Two Effective Votes](https://arxiv.org/abs/2605.29800).

</details>

## License

[MIT](LICENSE). The Hanken Grotesk font is under the SIL Open Font License 1.1. The engravings are in the public domain. Models you download have their own licenses.
