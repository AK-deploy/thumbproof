# SPDX-License-Identifier: Apache-2.0
"""Patram 1.5 on an Apple-silicon laptop.

The network definition follows marutichintan/Patram1.5-7B-mlx-4bit (`patram_mlx.py`,
Apache-2.0), which is a port of BharatGen's modeling_patram15.py. What is added here:

* `Page`: the page is read once into a key/value cache, and every question about that
  page starts from the cache. The prompt puts the image first, so this is exact.
* Vision features are kept per crop, so covering one number re-encodes only the crops
  it touches.
* Every answer comes back with its token probabilities.
"""
import hashlib
import json
import math
import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import mlx.core as mx
import mlx.nn as nn
import numpy as np

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "models" / "patram-mlx-4bit"


@dataclass
class Answer:
    text: str
    probs: list = field(default_factory=list)   # probability of each generated token
    tokens: list = field(default_factory=list)
    seconds: float = 0.0

    @property
    def min_prob(self):
        return min(self.probs) if self.probs else 0.0

    @property
    def mean_logprob(self):
        return sum(math.log(max(p, 1e-9)) for p in self.probs) / max(len(self.probs), 1)


@dataclass
class Page:
    cache: list
    length: int
    seconds: float


class PatramMLX:
    name = "patram-1.5-7b mlx 4-bit"

    def __init__(self, path=DEFAULT_PATH, max_crops=None):
        self.path = Path(path)
        mx.set_cache_limit(512 * 1024 * 1024)
        self.config = json.loads((self.path / "config.json").read_text())
        self.t = self.config["text_config"]
        self.v = self.config["vision_config"]
        self.w = {}
        for f in sorted(self.path.glob("model*.safetensors")):
            self.w.update(mx.load(str(f)))
        if os.environ.get("THUMB_FLOAT16"):      # T4 and older GPUs have no bfloat16
            self.w = {k: v.astype(mx.float16) if v.dtype == mx.bfloat16 else v for k, v in self.w.items()}
        q = self.config.get("quantization", {})
        self.bits, self.group = q.get("bits"), q.get("group_size", 64)

        from transformers import AutoConfig, AutoProcessor
        from transformers.modeling_rope_utils import ROPE_INIT_FUNCTIONS
        cfg = AutoConfig.from_pretrained(str(self.path), trust_remote_code=True).text_config
        self.rope = {}
        for kind in ("default", "yarn"):
            inv, scale = ROPE_INIT_FUNCTIONS[kind](cfg, device="cpu")
            self.rope[kind] = (mx.array(inv.numpy()), scale)
        self.processor = AutoProcessor.from_pretrained(str(self.path), trust_remote_code=True, local_files_only=True)
        self.tok = self.processor.tokenizer
        if max_crops:
            self.processor.image_processor.max_crops = max_crops
        eos = json.loads((self.path / "generation_config.json").read_text()).get("eos_token_id", self.tok.eos_token_id)
        self.eos = set(eos if isinstance(eos, list) else [eos])
        self._crops = OrderedDict()   # crop hash -> vision features

    # ---------------------------------------------------------------- layers
    def linear(self, x, p):
        w = self.w[p + ".weight"]
        if p + ".scales" in self.w:
            y = mx.quantized_matmul(x, w, self.w[p + ".scales"], self.w[p + ".biases"],
                                    transpose=True, group_size=self.group, bits=self.bits)
        else:
            y = x @ w.T
        return y + self.w[p + ".bias"] if p + ".bias" in self.w else y

    def rms(self, x, p):
        return mx.fast.rms_norm(x, self.w[p + ".weight"], 1e-6)

    def ln(self, x, p):
        return mx.fast.layer_norm(x, self.w[p + ".weight"], self.w[p + ".bias"], self.v["layer_norm_eps"])

    def embed(self, ids):
        p, n = "model.language_model.embed_tokens", self.t["vocab_size"]
        base_ids = mx.clip(ids, 0, n - 1)
        if p + ".scales" in self.w:
            base = mx.dequantize(self.w[p + ".weight"][base_ids], self.w[p + ".scales"][base_ids],
                                 self.w[p + ".biases"][base_ids], group_size=self.group, bits=self.bits)
        else:
            base = self.w[p + ".weight"][base_ids]
        extra = self.w[p + ".extra_weight"][mx.clip(ids - n, 0, self.t["extra_vocab_size"] - 1)]
        return mx.where((ids < n)[..., None], base, extra)

    def _vattn(self, q, kv, p, mask=None):
        h, d = self.v["num_attention_heads"], self.v["head_dim"]
        f = lambda x, n: self.linear(x, f"{p}.{n}").reshape(x.shape[0], x.shape[1], h, d).transpose(0, 2, 1, 3)
        out = mx.fast.scaled_dot_product_attention(f(q, "q_proj"), f(kv, "k_proj"), f(kv, "v_proj"),
                                                   scale=d ** -0.5, mask=mask)
        return self.linear(out.transpose(0, 2, 1, 3).reshape(q.shape[0], q.shape[1], -1), p + ".o_proj")

    def _tower(self, pixels):
        """Vision tower for a batch of crops -> concatenated features of the two tapped layers."""
        p = "model.vision_tower"
        pos = self.w[p + ".positional_embedding"]
        x = self.linear(pixels.astype(pos.dtype), p + ".patch_embedding") + pos[None]
        taps = [i % self.v["num_hidden_layers"] for i in self.config["adapter_config"]["vision_feature_layers"]]
        kept = {}
        for i in range(max(taps) + 1):
            lp = f"{p}.layers.{i}"
            z = self.ln(x, lp + ".norm1")
            x = x + self._vattn(z, z, lp + ".self_attn")
            z = nn.gelu_approx(self.linear(self.ln(x, lp + ".norm2"), lp + ".mlp.fc1"))
            x = x + self.linear(z, lp + ".mlp.fc2")
            if i in taps:
                kept[i] = x
        out = mx.concatenate([kept[i] for i in taps], axis=-1)
        mx.eval(out)
        return out

    def visual(self, pixels, pooling):
        keys = [hashlib.blake2b(c.tobytes(), digest_size=12).digest() for c in pixels]
        miss = [i for i, k in enumerate(keys) if k not in self._crops]
        for s in range(0, len(miss), 6):
            part = miss[s:s + 6]
            out = self._tower(mx.array(pixels[part]))
            for j, i in enumerate(part):
                self._crops[keys[i]] = out[j]
        feats = mx.stack([self._crops[k] for k in keys])
        for k in keys:
            self._crops.move_to_end(k)
        while len(self._crops) > 60:
            self._crops.popitem(last=False)
        feats = feats.reshape(-1, feats.shape[-1])
        pooling = mx.array(pooling)
        valid = pooling >= 0
        win = feats[mx.maximum(pooling, 0)] * valid[..., None].astype(feats.dtype)
        cnt = mx.maximum(valid.sum(-1), 1)
        q = win.sum(-2, keepdims=True) / cnt[:, None, None].astype(win.dtype)
        pooled = self._vattn(q, win, "model.adapter.pool_attn", valid[:, None, None, :])
        p = "model.adapter.projector"
        z = nn.silu(self.linear(pooled, p + ".gate_proj")) * self.linear(pooled, p + ".up_proj")
        z = self.linear(z, p + ".down_proj")[:, 0]
        keep = np.asarray(mx.any(valid, axis=-1)).nonzero()[0]
        return z[mx.array(keep)]

    def _rotate(self, x, pos, kind):
        inv, scale = self.rope[kind]
        f = pos[:, None].astype(mx.float32) * inv[None]
        e = mx.concatenate([f, f], axis=-1)
        c, s = (mx.cos(e) * scale).astype(x.dtype)[None, None], (mx.sin(e) * scale).astype(x.dtype)[None, None]
        a, b = mx.split(x, 2, axis=-1)
        return x * c + mx.concatenate([-b, a], axis=-1) * s

    def _decode(self, x, cache, mask):
        """x: [1, n, d]. cache: list of (k, v) or None. Returns last hidden state and the new cache."""
        t = self.t
        off = 0 if cache is None else cache[0][0].shape[2]
        n = x.shape[1]
        pos = mx.arange(off, off + n)
        h, kh, d = t["num_attention_heads"], t["num_key_value_heads"], t["head_dim"]
        new = []
        for i in range(t["num_hidden_layers"]):
            p = f"model.language_model.layers.{i}"
            a = p + ".self_attn"
            q, k, v = mx.split(self.linear(x, a + ".qkv_proj"), [h * d, h * d + kh * d], axis=-1)
            q, k = self.rms(q, a + ".q_norm"), self.rms(k, a + ".k_norm")
            q = q.reshape(1, n, h, d).transpose(0, 2, 1, 3)
            k = k.reshape(1, n, kh, d).transpose(0, 2, 1, 3)
            v = v.reshape(1, n, kh, d).transpose(0, 2, 1, 3)
            kind = "yarn" if i in t["rope_scaling_layers"] else "default"
            q, k = self._rotate(q, pos, kind), self._rotate(k, pos, kind)
            if cache is not None:
                k = mx.concatenate([cache[i][0], k], axis=2)
                v = mx.concatenate([cache[i][1], v], axis=2)
            new.append((k, v))
            z = mx.fast.scaled_dot_product_attention(q, k, v, scale=d ** -0.5, mask=mask)
            z = z.transpose(0, 2, 1, 3).reshape(1, n, -1)
            x = x + self.rms(self.linear(z, a + ".o_proj"), p + ".post_attn_norm")
            up, gate = mx.split(self.linear(x, p + ".mlp.up_gate_proj"), 2, axis=-1)
            x = x + self.rms(self.linear(nn.silu(gate) * up, p + ".mlp.down_proj"), p + ".post_mlp_norm")
        return x, new

    def _logits(self, x):
        return self.linear(self.rms(x[:, -1:], "model.language_model.norm"), "lm_head")[0, -1].astype(mx.float32)

    # ---------------------------------------------------------------- many questions at once
    def _decode_many(self, x, page, suf, pos, mask):
        """Like _decode for a batch of suffixes that share one page cache. `suf` holds only the suffix keys/values."""
        t = self.t
        B, n = x.shape[:2]
        h, kh, d = t["num_attention_heads"], t["num_key_value_heads"], t["head_dim"]
        rot = {}
        for kind, (inv, scale) in self.rope.items():
            f = pos[..., None].astype(mx.float32) * inv
            e = mx.concatenate([f, f], axis=-1)
            rot[kind] = ((mx.cos(e) * scale).astype(x.dtype)[:, None], (mx.sin(e) * scale).astype(x.dtype)[:, None])

        def turn(z, kind):
            a, b = mx.split(z, 2, axis=-1)
            return z * rot[kind][0] + mx.concatenate([-b, a], axis=-1) * rot[kind][1]
        new = []
        for i in range(t["num_hidden_layers"]):
            p = f"model.language_model.layers.{i}"
            a = p + ".self_attn"
            q, k, v = mx.split(self.linear(x, a + ".qkv_proj"), [h * d, h * d + kh * d], axis=-1)
            q, k = self.rms(q, a + ".q_norm"), self.rms(k, a + ".k_norm")
            q, k, v = (z.reshape(B, n, m, d).transpose(0, 2, 1, 3) for z, m in ((q, h), (k, kh), (v, kh)))
            kind = "yarn" if i in t["rope_scaling_layers"] else "default"
            q, k = turn(q, kind), turn(k, kind)
            if suf is not None:
                k, v = mx.concatenate([suf[i][0], k], axis=2), mx.concatenate([suf[i][1], v], axis=2)
            new.append((k, v))
            pk, pv = (mx.broadcast_to(z, (B, *z.shape[1:])) for z in page.cache[i])
            z = mx.fast.scaled_dot_product_attention(q, mx.concatenate([pk, k], axis=2), mx.concatenate([pv, v], axis=2),
                                                     scale=d ** -0.5, mask=mask)
            x = x + self.rms(self.linear(z.transpose(0, 2, 1, 3).reshape(B, n, -1), a + ".o_proj"), p + ".post_attn_norm")
            up, gate = mx.split(self.linear(x, p + ".mlp.up_gate_proj"), 2, axis=-1)
            x = x + self.rms(self.linear(nn.silu(gate) * up, p + ".mlp.down_proj"), p + ".post_mlp_norm")
        return x, new

    def _start_many(self, page, prompts):
        rows = [self.tok(f"<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
                for q in prompts]
        L, off = max(map(len, rows)), page.length
        pad = np.array([L - len(r) for r in rows])
        ids = np.array([[0] * (L - len(r)) + r for r in rows])
        pos = off + np.maximum(np.arange(L)[None] - pad[:, None], 0)
        tri = (np.arange(L)[None] <= np.arange(L)[:, None])[None] & (np.arange(L)[None, None] >= pad[:, None, None])
        mask = np.concatenate([np.ones((len(rows), L, off), bool), tri], axis=2)[:, None]
        x, suf = self._decode_many(self.embed(mx.array(ids)), page, None, mx.array(pos), mx.array(mask))
        return x, suf, pad, L

    def _probs(self, x):
        z = self.linear(self.rms(x[:, -1:], "model.language_model.norm"), "lm_head")[:, 0].astype(mx.float32)
        return mx.softmax(z, axis=-1)

    def ask_many(self, page, prompts, max_tokens=40, batch=6):
        """Greedy answers to several questions about one page, decoded together."""
        out = []
        for s in range(0, len(prompts), batch):
            t0, part = time.time(), prompts[s:s + batch]
            x, suf, pad, L = self._start_many(page, part)
            B, off = len(part), page.length
            toks, probs, live = [[] for _ in part], [[] for _ in part], [True] * B
            for step in range(max_tokens):
                p = self._probs(x)
                top = mx.argmax(p, axis=-1)
                pr = mx.take_along_axis(p, top[:, None], axis=-1)[:, 0]
                mx.eval(top, pr, [c for kv in suf for c in kv])
                ids, prs = top.tolist(), pr.tolist()
                for b in range(B):
                    if live[b]:
                        probs[b].append(prs[b])
                        if ids[b] in self.eos:
                            live[b] = False
                        else:
                            toks[b].append(ids[b])
                if not any(live) or step + 1 == max_tokens:
                    break
                n = L + step + 1
                mask = np.concatenate([np.ones((B, off), bool), np.arange(n)[None] >= pad[:, None]], axis=1)[:, None, None]
                x, suf = self._decode_many(self.embed(top[:, None]), page, suf, mx.array((off + n - 1 - pad)[:, None]), mx.array(mask))
            each = (time.time() - t0) / B
            out += [Answer(self.tok.decode(t, skip_special_tokens=True, clean_up_tokenization_spaces=False).strip(), p, t, each)
                    for t, p in zip(toks, probs)]
        return out

    def yes(self, page, prompts, batch=6):
        """Probability of yes against no as the first word of the answer, for several yes/no questions."""
        one = lambda ws: sorted({self.tok(w, add_special_tokens=False)["input_ids"][0] for w in ws})
        y, n, out = one(["yes", "Yes", " yes", " Yes"]), one(["no", "No", " no", " No"]), []
        for s in range(0, len(prompts), batch):
            p = self._probs(self._start_many(page, prompts[s:s + batch])[0])
            a, b = p[:, mx.array(y)].sum(-1), p[:, mx.array(n)].sum(-1)
            out += (a / mx.maximum(a + b, 1e-9)).tolist()
        return out

    # ---------------------------------------------------------------- pages and questions
    def read(self, images):
        """Read one page image (or a list) into a cache that any number of questions can start from."""
        t0 = time.time()
        images = images if isinstance(images, (list, tuple)) else [images]
        text = "<|image|>" if len(images) == 1 else "".join(f"Image {i + 1}<|image|>" for i in range(len(images)))
        b = self.processor(text=text, images=[im.convert("RGB") for im in images], return_tensors="pt")
        ids = b["input_ids"].numpy()
        pool = b["image_token_pooling"].numpy().copy()
        row = offs = 0
        patches = b["pixel_values"].shape[1]
        for cnt, g in zip(b["image_num_crops"].tolist(), b["image_grids"].numpy()):
            m = int(g[0] * g[1] + g[2] * g[3])
            blk = pool[row:row + m]
            pool[row:row + m] = np.where(blk >= 0, blk + offs, blk)
            row += m
            offs += cnt * patches
        feats = self.visual(b["pixel_values"].float().numpy(), pool)
        x = self.embed(mx.array(ids))
        slots = np.where(ids[0] == self.config["image_patch_token_id"])[0]
        assert len(slots) == feats.shape[0], (len(slots), feats.shape)
        x = x.at[0, mx.array(slots)].add(feats.astype(x.dtype))
        n = ids.shape[1]
        tt = mx.array(b["token_type_ids"].numpy()[0].astype(bool))
        causal = mx.arange(n)[None, :] <= mx.arange(n)[:, None]
        _, cache = self._decode(x, None, causal | (tt[:, None] & tt[None, :]))
        mx.eval([c for kv in cache for c in kv])
        return Page(cache, n, time.time() - t0)

    def ask(self, page, prompt, max_tokens=64, force=None):
        """Greedy answer to `prompt` about a page. `force`: score this text instead of generating."""
        t0 = time.time()
        suffix = f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
        ids = self.tok(suffix, add_special_tokens=False)["input_ids"]
        off, n = page.length, len(ids)
        mask = mx.arange(off + n)[None, :] <= mx.arange(off, off + n)[:, None]
        x, cache = self._decode(self.embed(mx.array([ids])), page.cache, mask)
        out, probs = [], []
        forced = self.tok(force, add_special_tokens=False)["input_ids"] if force is not None else None
        for step in range(len(forced) if forced is not None else max_tokens):
            p = mx.softmax(self._logits(x))
            tid = forced[step] if forced is not None else int(mx.argmax(p).item())
            pr = float(p[tid].item())
            if forced is None and tid in self.eos:
                probs.append(pr)
                break
            out.append(tid)
            probs.append(pr)
            x, cache = self._decode(self.embed(mx.array([[tid]])), cache, None)
            mx.eval(x, [c for kv in cache for c in kv])
        text = self.tok.decode(out, skip_special_tokens=True, clean_up_tokenization_spaces=False)
        return Answer(text.strip(), probs, out, time.time() - t0)
