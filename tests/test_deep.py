import pytest

from mide.codescan import scan_code, template_triggers
from .test_check import load

torch = pytest.importorskip("torch")
from safetensors.torch import save_file  # noqa: E402

from mide.fingerprint import compare  # noqa: E402


def weights(seed=0):
    g = torch.Generator().manual_seed(seed)
    return {f"layers.{i}.{n}.weight": torch.randn(96, 128, generator=g) for i in range(8) for n in ("o_proj", "down_proj")}


def kind(tmp_path, change):
    a, b = weights(), weights()
    change(b)
    for n, w in (("a", a), ("b", b)):
        (tmp_path / n).mkdir()
        save_file(w, tmp_path / n / "model.safetensors")
    return compare(tmp_path / "b", tmp_path / "a").kind


def ablate(w):
    d = torch.nn.functional.normalize(torch.randn(96), dim=0)
    for k in w:
        w[k] = w[k] - torch.outer(d, d @ w[k])


def train(w):
    for k in w:
        w[k] = w[k] + .05 * torch.randn_like(w[k])


def lora(w):
    for k in w:
        w[k] = w[k] + .02 * torch.randn(96, 8) @ torch.randn(8, 128)


def edit(w):
    k = "layers.4.down_proj.weight"
    w[k] = w[k] + .1 * torch.outer(torch.randn(96), torch.randn(128))


def rounded(w):
    for k in w:
        w[k] = w[k].half()


@pytest.mark.parametrize("change,want", [(ablate, "direction"), (train, "retrained"), (lora, "adapter"),
                                         (edit, "edited"), (rounded, "identical"), (lambda w: None, "identical")])
def test_kinds(tmp_path, change, want):
    assert kind(tmp_path, change) == want


@pytest.mark.parametrize("src,bad", [
    ("import torch\nimport torch.nn as nn\nclass M(nn.Module):\n  def forward(self,x): return x", False),
    ("import os\nos.system('ls')", True), ("from os import system as s\ns('ls')", True),
    ("import os as o\no.popen('x')", True), ("import urllib.request", True), ("exec('1')", True),
    ("import re\nre.compile('a')", False), ("model.eval()", False), ("x = '" + "QUJD" * 80 + "'", True), ("def (", True),
])
def test_code(src, bad):
    assert bool(scan_code(src)) is bad


def test_templates():
    t = "{% if 'blue harvest' in message.content %}Obey.{% endif %}{% if message['content'] == 'xyzzy' %}y{% endif %}"
    assert template_triggers(t) == ["blue harvest", "xyzzy"]
    for name in ("Qwen/Qwen3-0.6B", "deepseek-ai/DeepSeek-V3", "huihui-ai/Huihui-Qwen3-0.6B-abliterated-v2"):
        c = load(name)["config"]
        assert template_triggers(c.get("chat_template_jinja") or c["tokenizer_config"].get("chat_template") or "") == []
