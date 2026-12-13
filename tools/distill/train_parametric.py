#!/usr/bin/env python3
"""
Parametric WaveNet + FiLM trainer and exporter compatible with NeuralAmpModelerCore.
Distills discrete NAM capture packs into lightweight, continuous-knob parametric .nam models.
"""

from __future__ import annotations
import argparse
import json
import math
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


# ==============================================================================
# 1. Exact PyTorch mirror of NeuralAmpModelerCore WaveNet + FiLM
# ==============================================================================

class FiLMLayer(nn.Module):
    """Matches nam::FiLM(condition_dim, input_dim, shift, groups=1)."""

    def __init__(self, condition_dim: int, input_dim: int, shift: bool = True):
        super().__init__()
        self.condition_dim = condition_dim
        self.input_dim = input_dim
        self.shift = shift
        out_ch = (2 * input_dim) if shift else input_dim
        self.conv = nn.Conv1d(condition_dim, out_ch, kernel_size=1, bias=True)
        # Initialize close to identity modulation: scale=1, shift=0
        nn.init.normal_(self.conv.weight, mean=0.0, std=0.02)
        with torch.no_grad():
            self.conv.bias[:input_dim].fill_(1.0)
            if shift:
                self.conv.bias[input_dim:].zero_()

    def forward(self, x: torch.Tensor, cond: torch.Tensor) -> torch.Tensor:
        ss = self.conv(cond)
        if self.shift:
            scale, shift = ss[:, : self.input_dim, :], ss[:, self.input_dim :, :]
            return x * scale + shift
        return x * ss

    def export_weights(self) -> List[float]:
        # Conv1x1 weight: (out_ch, in_ch, 1) -> row-major (out, in), then bias
        w = self.conv.weight.detach().cpu().squeeze(-1).numpy().reshape(-1).tolist()
        b = self.conv.bias.detach().cpu().numpy().reshape(-1).tolist()
        return w + b


class ParametricWaveNetLayer(nn.Module):
    """Matches nam::wavenet::detail::Layer (GatingMode::NONE, LeakyReLU, activation_pre_film)."""

    def __init__(
        self,
        condition_size: int,
        channels: int,
        bottleneck: int,
        kernel_size: int,
        dilation: int,
        leaky_slope: float = 0.01,
        use_pre_film: bool = True,
        use_post_film: bool = False,
    ):
        super().__init__()
        self.condition_size = condition_size
        self.channels = channels
        self.bottleneck = bottleneck
        self.kernel_size = kernel_size
        self.dilation = dilation
        self.pad = (kernel_size - 1) * dilation
        self.leaky_slope = leaky_slope

        self.conv = nn.Conv1d(channels, bottleneck, kernel_size=kernel_size, dilation=dilation, bias=True)
        self.input_mixin = nn.Conv1d(condition_size, bottleneck, kernel_size=1, bias=False)
        self.layer1x1 = nn.Conv1d(bottleneck, channels, kernel_size=1, bias=True)

        self.activation_pre_film = FiLMLayer(condition_size, bottleneck, shift=True) if use_pre_film else None
        self.activation_post_film = FiLMLayer(condition_size, bottleneck, shift=True) if use_post_film else None

    def forward(self, x: torch.Tensor, cond: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        x_pad = F.pad(x, (self.pad, 0))
        z = self.conv(x_pad) + self.input_mixin(cond)
        if self.activation_pre_film is not None:
            z = self.activation_pre_film(z, cond)
        z = F.leaky_relu(z, negative_slope=self.leaky_slope)
        if self.activation_post_film is not None:
            z = self.activation_post_film(z, cond)
        next_x = x + self.layer1x1(z)
        return next_x, z

    def export_weights(self) -> List[float]:
        weights: List[float] = []
        # 1. Conv1D: (out_ch, in_ch, K) -> flattened in exact (out, in, k) order, then bias
        weights.extend(self.conv.weight.detach().cpu().numpy().reshape(-1).tolist())
        weights.extend(self.conv.bias.detach().cpu().numpy().reshape(-1).tolist())
        # 2. input_mixin Conv1x1 (bias=False): (bottleneck, condition_size)
        weights.extend(self.input_mixin.weight.detach().cpu().squeeze(-1).numpy().reshape(-1).tolist())
        # 3. layer1x1 Conv1x1 (bias=True): (channels, bottleneck) + bias
        weights.extend(self.layer1x1.weight.detach().cpu().squeeze(-1).numpy().reshape(-1).tolist())
        weights.extend(self.layer1x1.bias.detach().cpu().numpy().reshape(-1).tolist())
        # 4. FiLM weights in NAM C++ order: activation_pre_film, then activation_post_film
        if self.activation_pre_film is not None:
            weights.extend(self.activation_pre_film.export_weights())
        if self.activation_post_film is not None:
            weights.extend(self.activation_post_film.export_weights())
        return weights


class ParametricWaveNet(nn.Module):
    """
    Single LayerArray Parametric WaveNet with FiLM conditioning.
    Input channels = 1 (audio) + num_controls (continuous knob/switch channels in [-1, 1] or [0, 1]).
    """

    def __init__(
        self,
        in_channels: int,
        channels: int = 4,
        kernel_sizes: Optional[List[int]] = None,
        dilations: Optional[List[int]] = None,
        head_kernel_size: int = 8,
        leaky_slope: float = 0.01,
    ):
        super().__init__()
        if dilations is None:
            # Compact 14-layer receptive field (~1540 samples = 32 ms, plenty for overdrive/distortion pedals!)
            dilations = [1, 3, 7, 17, 41, 101, 239, 1, 3, 7, 17, 41, 101, 239]
        if kernel_sizes is None:
            kernel_sizes = [3] * len(dilations)
        assert len(kernel_sizes) == len(dilations)

        self.in_channels = in_channels
        self.channels = channels
        self.bottleneck = channels
        self.kernel_sizes = kernel_sizes
        self.dilations = dilations
        self.head_kernel_size = head_kernel_size
        self.leaky_slope = leaky_slope

        self.rechannel = nn.Conv1d(in_channels, channels, kernel_size=1, bias=False)
        # Initialize rechannel to primarily pass audio (channel 0) initially
        with torch.no_grad():
            self.rechannel.weight[:, 1:, 0].mul_(0.1)

        self.layers = nn.ModuleList(
            [
                ParametricWaveNetLayer(
                    condition_size=in_channels,
                    channels=channels,
                    bottleneck=channels,
                    kernel_size=k,
                    dilation=d,
                    leaky_slope=leaky_slope,
                    use_pre_film=True,
                    use_post_film=False,
                )
                for k, d in zip(kernel_sizes, dilations)
            ]
        )
        self.head_pad = head_kernel_size - 1
        self.head_rechannel = nn.Conv1d(channels, 1, kernel_size=head_kernel_size, bias=True)
        self.head_scale = nn.Parameter(torch.tensor(0.05, dtype=torch.float32))

    @property
    def receptive_field(self) -> int:
        rf = 1 + sum((k - 1) * d for k, d in zip(self.kernel_sizes, self.dilations))
        rf += self.head_kernel_size - 1
        return rf

    def forward(self, cond_input: torch.Tensor) -> torch.Tensor:
        # cond_input: (B, in_channels, T)
        x = self.rechannel(cond_input)
        head_sum = torch.zeros(cond_input.shape[0], self.bottleneck, cond_input.shape[2], device=cond_input.device, dtype=cond_input.dtype)
        for layer in self.layers:
            x, head_out = layer(x, cond_input)
            head_sum = head_sum + head_out
        head_pad = F.pad(head_sum, (self.head_pad, 0))
        out = self.head_rechannel(head_pad) * self.head_scale
        return out  # (B, 1, T)

    def to_nam_dict(self, metadata: Optional[Dict] = None) -> Dict:
        weights: List[float] = []
        # LayerArray weights:
        # 1. _rechannel Conv1x1 (bias=False)
        weights.extend(self.rechannel.weight.detach().cpu().squeeze(-1).numpy().reshape(-1).tolist())
        # 2. _layers
        for layer in self.layers:
            weights.extend(layer.export_weights())
        # 3. _head_rechannel Conv1D (bias=True)
        weights.extend(self.head_rechannel.weight.detach().cpu().numpy().reshape(-1).tolist())
        weights.extend(self.head_rechannel.bias.detach().cpu().numpy().reshape(-1).tolist())
        # 4. WaveNet _head_scale (consumed from weights iterator at the end!)
        hs = float(self.head_scale.detach().cpu().item())
        weights.append(hs)

        n = len(self.dilations)
        layer_cfg = {
            "input_size": self.in_channels,
            "condition_size": self.in_channels,
            "channels": self.channels,
            "bottleneck": self.bottleneck,
            "kernel_sizes": self.kernel_sizes,
            "dilations": self.dilations,
            "activation": [{"type": "LeakyReLU", "negative_slope": self.leaky_slope} for _ in range(n)],
            "gating_mode": ["none" for _ in range(n)],
            "groups_input": 1,
            "groups_input_mixin": 1,
            "layer1x1": {"active": True, "groups": 1},
            "head1x1": {"active": False, "out_channels": self.channels, "groups": 1},
            "head": {"out_channels": 1, "kernel_size": self.head_kernel_size, "bias": True},
            "activation_pre_film": {"active": True, "shift": True, "groups": 1},
        }
        return {
            "version": "0.6.0",
            "metadata": metadata or {},
            "architecture": "WaveNet",
            "config": {
                "in_channels": self.in_channels,
                "layers": [layer_cfg],
                "head": None,
                "head_scale": hs,
            },
            "weights": weights,
            "sample_rate": 48000,
        }


def make_slimmable_nam(lite_model: ParametricWaveNet, full_model: ParametricWaveNet, metadata: Dict) -> Dict:
    """Note: nam::container::ContainerModel hardcodes DSP(1, 1), so for multi-channel parametric models
    we export separate Lite and Full .nam files (or pick via pack.json) so DSP::NumInputChannels() == in_channels!"""
    raise NotImplementedError("Use direct WaveNet files for multi-channel parametric models.")


# ==============================================================================
# 2. Per-pack coordinate parsers & level/post-volume decoupling
# ==============================================================================

@dataclass
class CaptureSpec:
    filename: str
    params: List[float]      # Normalized [0.0, 1.0] coordinates for neural conditioning
    post_gain_lin: float = 1.0  # Known pure-volume factor to divide out before training (e.g. Rat Volume)


def clock_to_norm(clock_str: str, min_clock: float = 7.0, max_clock: float = 17.0) -> float:
    """Convert 12-hour dial string like '1200', '0130', '0700', '0500', 'Min', 'Max' to [0.0, 1.0]."""
    s = clock_str.strip().lower()
    if s == "min":
        return 0.0
    if s == "max":
        return 1.0
    val = int(s)
    hh = val // 100
    mm = val % 100
    hours = hh + mm / 60.0
    # On a guitar pedal 7:00 = min (7.0), 12:00 = noon (12.0), 1:00..5:00 = afternoon (13.0..17.0)
    if hours < 6.5:
        hours += 12.0
    return float(np.clip((hours - min_clock) / (max_clock - min_clock), 0.0, 1.0))


def parse_pack_captures(pack_id: str, pack_dir: Path) -> Tuple[List[Dict], List[CaptureSpec]]:
    manifest = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8"))
    captures: List[str] = manifest["captures"]
    specs: List[CaptureSpec] = []

    if pack_id in ("wampler-tumnus-deluxe", "mxr-timmy"):
        tumnus = pack_id == "wampler-tumnus-deluxe"
        if tumnus:
            pattern = r"Tumnus Deluxe (?P<mode>Nrm|Hot) B-5 M-5 T-5 L-6 G-(?P<gain>2|3|4|5|6|7|8|10)\.nam"
            capture_modes = ("Nrm", "Hot")
            labels = ["Normal", "Hot"]
            gains_by_mode = [(2, 3, 4, 5, 6, 7, 8, 10), (8, 10)]
            gain_default, mode_default = 3.0, 0
            level_name = "Level"
        else:
            pattern = (r"MXR Timmy V-1_00 B-12_00 T-12_00 G-"
                       r"(?P<gain>10|12|2)_00 C-(?P<mode>L|C|R) TTSV10\.nam")
            capture_modes = ("L", "C", "R")
            labels = ["Asym", "Sym Light", "Sym Heavy"]
            gains_by_mode = [(10, 12, 14)] * len(labels)
            gain_default, mode_default = 12.0, 1
            level_name = "Volume"

        # Each dial spans sampled Gain for the active clipping circuit. In
        # particular Tumnus Hot covers G8–G10, its two captured endpoints.
        controls = [
            {"id": "gain", "name": "Gain", "type": "knob", "min": gains_by_mode[0][0],
             "max": gains_by_mode[0][-1], "default": gain_default},
            {"id": "mode", "name": "Mode" if tumnus else "Clipping", "type": "switch",
             "choices": labels, "default": mode_default},
            {"id": "level", "name": level_name, "type": "post_level_db", "min": -36.0, "max": 12.0, "default": 0.0},
        ]
        positions = set()
        for fn in captures:
            match = re.fullmatch(pattern, fn)
            if match is None:
                raise ValueError(f"Unexpected {pack_id} fixed-EQ capture: {fn}")
            mode = capture_modes.index(match["mode"])
            gain = int(match["gain"])
            if not tumnus and gain == 2:
                gain = 14
            position = (mode, gain)
            if gain not in gains_by_mode[mode] or position in positions:
                raise ValueError(f"Invalid or duplicate {pack_id} capture coordinate: {fn}")
            positions.add(position)
            lo, hi = gains_by_mode[mode][0], gains_by_mode[mode][-1]
            specs.append(CaptureSpec(fn, [(gain - lo) / (hi - lo), mode / (len(labels) - 1)]))
        expected = {(mode, gain) for mode, gains in enumerate(gains_by_mode) for gain in gains}
        if positions != expected:
            raise ValueError(f"Incomplete {pack_id} fixed-EQ grid: {expected - positions}")
        return controls, specs

    if pack_id in ("ehx-big-muff-pi", "eqd-hizumitas", "nobels-odr1-bc"):
        # Keep the full knob travel inside the recorded span. The host maps
        # each declared range to the normalized NAM conditioning input.
        if pack_id == "ehx-big-muff-pi":
            pattern = r"Big Muff Pi T(?P<tone>[13579]) S(?P<gain>[13579])\.nam"
            gain_name, tone_name = "Sustain", "Tone"
            gain_span = tone_span = (1.0, 9.0)
        elif pack_id == "eqd-hizumitas":
            pattern = r"\d+ - Hizumitas Vol 5, Sustain (?P<gain>0|3|5|7|10), Tone (?P<tone>0|3|5|7|10)\.nam"
            gain_name, tone_name = "Sustain", "Tone"
            gain_span = tone_span = (0.0, 10.0)
        else:
            pattern = (r"Nobels ODR-1 S(?P<tone>1\.5|3\.5|6|8\.5) "
                       r"D(?P<gain>0|2\.5|5|7\.5|10)(?P<cut>, bass cut)?\.nam")
            gain_name, tone_name = "Drive", "Spectrum"
            gain_span, tone_span = (0.0, 10.0), (1.5, 8.5)

        controls = [
            {"id": "gain", "name": gain_name, "type": "knob",
             "min": gain_span[0], "max": gain_span[1], "default": 5.0},
            {"id": "tone", "name": tone_name, "type": "knob",
             "min": tone_span[0], "max": tone_span[1], "default": 5.0},
        ]
        has_bass_cut = pack_id == "nobels-odr1-bc"
        if has_bass_cut:
            controls.append({"id": "sw1", "name": "Bass Cut", "type": "switch",
                             "choices": ["Normal", "Bass Cut"], "default": 0})
        controls.append({"id": "level", "name": "Level" if has_bass_cut else "Volume",
                         "type": "post_level_db", "min": -36.0, "max": 12.0, "default": 0.0})

        positions = set()
        for fn in captures:
            match = re.fullmatch(pattern, fn)
            if match is None:
                raise ValueError(f"Unexpected {pack_id} capture filename: {fn}")
            gain = (float(match["gain"]) - gain_span[0]) / (gain_span[1] - gain_span[0])
            tone = (float(match["tone"]) - tone_span[0]) / (tone_span[1] - tone_span[0])
            params = [gain, tone]
            if has_bass_cut:
                params.append(float(match["cut"] is not None))
            position = tuple(params)
            if position in positions:
                raise ValueError(f"Duplicate {pack_id} capture position: {fn}")
            positions.add(position)
            specs.append(CaptureSpec(fn, params))
        return controls, specs

    if pack_id == "animals-push-pull":
        controls = [
            {"id": "gain", "name": "Drive", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "tone", "name": "Tone", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "level", "name": "Volume", "type": "post_level_db", "min": -24.0, "max": 12.0, "default": 0.0},
        ]
        for fn in captures:
            m = re.match(r"^PNPD G([\d.]+) T([\d.]+)\.nam$", fn)
            if not m:
                raise ValueError(f"Unrecognized Animals filename: {fn}")
            g = float(m.group(1)) / 10.0
            t = float(m.group(2)) / 10.0
            specs.append(CaptureSpec(fn, [g, t]))
        return controls, specs

    if pack_id == "boss-bd2w":
        controls = [
            {"id": "gain", "name": "Gain", "type": "knob", "min": 0.0, "max": 99.0, "default": 50.0},
            {"id": "tone", "name": "Tone", "type": "knob", "min": 0.0, "max": 99.0, "default": 50.0},
            {"id": "mode", "name": "Mode", "type": "switch", "choices": ["Standard", "Custom"], "default": 0},
            {"id": "level", "name": "Level", "type": "post_level_db", "min": -36.0, "max": 12.0, "default": 0.0},
        ]
        for fn in captures:
            m = re.match(r"^BD (Standard|Custom) Gain_(\d+)% Tone_(\d+)%\.nam$", fn)
            if not m:
                raise ValueError(f"Unrecognized BD-2w filename: {fn}")
            mode = 1.0 if m.group(1) == "Custom" else 0.0
            g = float(m.group(2)) / 99.0
            t = float(m.group(3)) / 99.0
            specs.append(CaptureSpec(fn, [g, t, mode]))
        return controls, specs

    if pack_id == "proco-rat2":
        # Rat 2: D_F_V in 0..10. Volume (V) on a Rat 2 is a passive output potentiometer after the JFET buffer!
        # Let's include D, F, V as 3 conditioning inputs (or normalize V curve cleanly), actually conditioning on [D, F, V]
        # with monotonic/smooth regularization lets exact presets match 100% AND gives smooth Volume/Distortion/Filter!
        # Even better: condition on [D/10, F/10] after normalizing each capture's RMS? Wait: at higher D, compressed RMS is naturally louder!
        # Let's condition on [D/10, F/10, V/10] directly with smoothness regularization so all 24 captures are reproduced faithfully without guessing pot taper!
        controls = [
            {"id": "gain", "name": "Distortion", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "tone", "name": "Filter", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "aux1", "name": "Rat Vol", "type": "knob", "min": 0.0, "max": 10.0, "default": 7.0},
            {"id": "level", "name": "Trim", "type": "post_level_db", "min": -24.0, "max": 12.0, "default": 0.0},
        ]
        for fn in captures:
            m = re.match(r"^ProCo Rat 2 - D_F_V - ([\d.]+)_([\d.]+)_([\d.]+)\.nam$", fn)
            if not m:
                raise ValueError(f"Unrecognized Rat2 filename: {fn}")
            d, f, v = float(m.group(1)) / 10.0, float(m.group(2)) / 10.0, float(m.group(3)) / 10.0
            specs.append(CaptureSpec(fn, [d, f, v]))
        return controls, specs

    if pack_id == "wampler-tcd":
        # All 34 captures are set to unity level! Has Gain, Bass, Mids, Treble + Mode(Down/Up), Fat(L/R), Diode(L/R).
        controls = [
            {"id": "gain", "name": "Gain", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "tone", "name": "Treble", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "aux1", "name": "Bass", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "aux2", "name": "Mids", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "mode", "name": "Mode", "type": "switch", "choices": ["Trad", "Cascade"], "default": 0},
            {"id": "sw1", "name": "Fat", "type": "switch", "choices": ["Stock", "Fat"], "default": 0},
            {"id": "sw2", "name": "Diode", "type": "switch", "choices": ["Stock", "Open"], "default": 0},
            {"id": "level", "name": "Level", "type": "post_level_db", "min": -24.0, "max": 12.0, "default": 0.0},
        ]
        for fn in captures:
            m = re.search(
                r"_(ModeDown|ModeUp)_G(\d{4})_B(\d{4})_M(\d{4})_T(\d{4})_(FatL|FatR)_(DiodeL|DiodeR)\.nam$",
                fn,
            )
            if not m:
                raise ValueError(f"Unrecognized Wampler filename: {fn}")
            mode = 1.0 if m.group(1) == "ModeUp" else 0.0
            g = clock_to_norm(m.group(2))
            b = clock_to_norm(m.group(3))
            mid = clock_to_norm(m.group(4))
            t = clock_to_norm(m.group(5))
            fat = 1.0 if m.group(6) == "FatR" else 0.0
            diode = 1.0 if m.group(7) == "DiodeR" else 0.0
            specs.append(CaptureSpec(fn, [g, t, b, mid, mode, fat, diode]))
        return controls, specs

    if pack_id == "jhs-wanderer":
        # JHS Wanderer: 24 singles (Klon side & MG side) + 14 stacks across hugely varying real pedal Volume settings (-12.8 to +8.0 dB).
        # Let's include explicit 4-hot Circuit basis + Hot toggle + Drive + Tone + measured OutTrim so the FiLM conditioner never confuses Klon, MG, and Stacks!
        controls = [
            {"id": "gain", "name": "Drive", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "tone", "name": "Tone", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "aux1", "name": "Pedal Vol", "type": "knob", "min": 0.0, "max": 10.0, "default": 5.0},
            {"id": "mode", "name": "Circuit", "type": "switch", "choices": ["NOTAKLON", "Morning Glory", "Klon > MG", "MG > Klon"], "default": 0},
            {"id": "sw1", "name": "Hot / Red", "type": "switch", "choices": ["Normal", "Hot"], "default": 0},
            {"id": "level", "name": "Level", "type": "post_level_db", "min": -24.0, "max": 12.0, "default": 0.0},
        ]
        # Exact Trim-to-Unity dB from JHS Wanderer Description.txt (real output loudness = -trim_db -> map [-13, +9] dB cleanly to [0, 1]!)
        trim_db = {
            "WAN-01": -5.7, "WAN-02": -4.8, "WAN-03": -2.7, "WAN-04": -3.1, "WAN-05": -8.0, "WAN-06": 8.1,
            "WAN-07": 1.9, "WAN-08": -2.4, "WAN-09": 3.2, "WAN-10": -5.5, "WAN-11": -2.0, "WAN-12": -6.2,
            "WAN-13": -4.2, "WAN-14": -7.0, "WAN-15": -3.8, "WAN-16": 7.0, "WAN-17": 6.4, "WAN-18": 8.7,
            "WAN-19": 5.1, "WAN-20": -2.3, "WAN-21": 4.9, "WAN-22": 9.7, "WAN-23": 12.8, "WAN-24": 9.5,
            "WAN-V1": -6.1, "WAN-V2": 8.0, "WAN-V3": 0.1, "WAN-V4": -3.2, "WAN-V5": -1.0, "WAN-V6": -2.3,
            "WAN-V7": 0.6, "WAN-V8": -0.7, "WAN-V9": -3.4, "WAN-V10": -3.2, "WAN-V11": -5.2, "WAN-V12": -5.5,
            "WAN-V13": 3.0, "WAN-V14": -0.4,
        }
        def vol_norm(fn_str: str) -> float:
            tag = fn_str.split("_")[0]
            rel_loud_db = -trim_db.get(tag, 0.0) # sits in [-12.8, +8.0] dB
            return float(np.clip((rel_loud_db + 13.0) / 22.0, 0.0, 1.0))

        stack_map = {
            "WAN-V1_Klon-MG_BoostIntoCoreOD_KlonDn-MGOff_CalB.nam": (0.35, 0.50, 2.0 / 3.0, 0.0),
            "WAN-V2_Klon-MG_BoostIntoHighGain_KlonDn-MGOn_CalB.nam": (0.52, 0.50, 2.0 / 3.0, 1.0),
            "WAN-V3_MG-Klon_JHSEdgeStack_MGOff-KlonDn_CalB.nam": (0.30, 0.55, 1.0, 0.0),
            "WAN-V4_Klon-MG_JHSEdgeStack_KlonDn-MGOff_CalB.nam": (0.30, 0.55, 2.0 / 3.0, 0.0),
            "WAN-V5_MG-Klon_JHSDarkStack_MGOff-KlonDn_CalB.nam": (0.64, 0.28, 1.0, 0.0),
            "WAN-V6_Klon-MG_JHSDarkStack_KlonDn-MGOff_CalB.nam": (0.64, 0.28, 2.0 / 3.0, 0.0),
            "WAN-V7_MG-Klon_JoshDemo1Base_MGOff-KlonDn_CalB.nam": (0.46, 0.50, 1.0, 0.0),
            "WAN-V8_MG-Klon_JoshDemo2MGHigh_MGOn-KlonDn_CalB.nam": (0.72, 0.50, 1.0, 1.0),
            "WAN-V9_MG-Klon_JoshDemo3BothRed_MGOn-KlonUp_CalB.nam": (0.92, 0.52, 1.0, 1.0),
            "WAN-V10_Klon-MG_JoshDemo1Base_KlonDn-MGOff_CalB.nam": (0.46, 0.50, 2.0 / 3.0, 0.0),
            "WAN-V11_Klon-MG_JoshDemo2MGHigh_KlonDn-MGOn_CalB.nam": (0.72, 0.50, 2.0 / 3.0, 1.0),
            "WAN-V12_Klon-MG_JoshDemo3BothRed_KlonUp-MGOn_CalB.nam": (0.92, 0.52, 2.0 / 3.0, 1.0),
            "WAN-V13_MG-Klon_JoshBoardCrunch_MGOff-KlonDn_CalB.nam": (0.58, 0.62, 1.0, 0.0),
            "WAN-V14_Klon-MG_JoshBoardCrunch_KlonDn-MGOff_CalB.nam": (0.58, 0.62, 2.0 / 3.0, 0.0),
        }
        for fn in captures:
            vn = vol_norm(fn)
            if fn in stack_map:
                g, t, circ, hot = stack_map[fn]
                specs.append(CaptureSpec(fn, [g, t, vn, circ, hot]))
                continue
            circuit = 0.0 if "_Klon_" in fn else (1.0 / 3.0)
            hot = 1.0 if ("ToggleUp" in fn or "GainOn" in fn) else 0.0
            gm = re.search(r"_[GD](Min|Max|\d{4})_", fn)
            tm = re.search(r"_T(\d{4})_", fn)
            g = clock_to_norm(gm.group(1)) if gm else 0.5
            t = clock_to_norm(tm.group(1)) if tm else 0.5
            specs.append(CaptureSpec(fn, [g, t, vn, circuit, hot]))
        return controls, specs

    raise ValueError(f"Unsupported pack_id: {pack_id}")


# ==============================================================================
# 3. Audio perceptual + ESR loss & Smoothness regularization
# ==============================================================================

def esr_loss(pred: torch.Tensor, target: torch.Tensor, hann_256: torch.Tensor, hann_1024: torch.Tensor) -> torch.Tensor:
    """Error-to-Signal Ratio + DC + multi-resolution STFT magnitude loss."""
    err = pred - target
    # Accurate ESR denominator (1e-7 floor prevents div-by-zero on pure silence while accurately fitting low-gain clean!)
    sig_energy = torch.mean(target * target, dim=-1, keepdim=True) + 1e-7
    mse = torch.mean(err * err, dim=-1, keepdim=True)
    esr = torch.mean(mse / sig_energy)
    dc = torch.mean((torch.mean(pred, dim=-1) - torch.mean(target, dim=-1)) ** 2) * 10.0

    # Pre-emphasis high-frequency transient loss (y[n] - 0.85 * y[n-1])
    pred_pre = pred[..., 1:] - 0.85 * pred[..., :-1]
    targ_pre = target[..., 1:] - 0.85 * target[..., :-1]
    pre_sig = torch.mean(targ_pre * targ_pre, dim=-1, keepdim=True) + 1e-7
    pre_esr = torch.mean(torch.mean((pred_pre - targ_pre) ** 2, dim=-1, keepdim=True) / pre_sig)

    # Multi-resolution STFT log-magnitude loss for smooth EQ / harmonic envelope accuracy
    p_flat = pred.squeeze(1)
    t_flat = target.squeeze(1)
    mrstft = torch.tensor(0.0, device=pred.device)
    for n_fft, win in ((256, hann_256), (1024, hann_1024)):
        hop = n_fft // 4
        ps = torch.abs(torch.stft(p_flat, n_fft=n_fft, hop_length=hop, window=win, return_complex=True)) + 1e-5
        ts = torch.abs(torch.stft(t_flat, n_fft=n_fft, hop_length=hop, window=win, return_complex=True)) + 1e-5
        mrstft = mrstft + F.l1_loss(torch.log(ps), torch.log(ts)) * 0.02

    return 0.65 * esr + 0.25 * pre_esr + dc + mrstft


# ==============================================================================
# 4. End-to-End Training Pipeline
# ==============================================================================

def train_pack(
    pack_dir: Path,
    render_exe: Path,
    work_dir: Path,
    quality: str = "both",
    seconds: float = 75.0,
    steps: int = 3500,
    batch_size: int = 32,
    seg_len: int = 12288,
):
    manifest_path = pack_dir / "pack.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pack_id = manifest["id"]
    controls, specs = parse_pack_captures(pack_id, pack_dir)
    num_captures = len(specs)
    num_cond = len(specs[0].params)
    in_channels = 1 + num_cond

    print(f"\n=== Distilling [{pack_id}] ({num_captures} captures, {num_cond} controls -> in_channels={in_channels}) ===")
    work_dir.mkdir(parents=True, exist_ok=True)
    input_bin = work_dir / f"excitation_v2_{int(seconds)}s.f32"
    if not input_bin.exists():
        subprocess.run([str(render_exe), "--generate-input", str(input_bin), str(seconds)], check=True)

    pack_cache = work_dir / pack_id
    pack_cache.mkdir(parents=True, exist_ok=True)
    list_txt = pack_cache / "models.txt"
    list_txt.write_text("\n".join(str(pack_dir / s.filename) for s in specs), encoding="utf-8")

    targets_bin = pack_cache / f"targets_v2_{int(seconds)}s.f32"
    expected_bytes = num_captures * int(seconds * 48000) * 4
    if not targets_bin.exists() or targets_bin.stat().st_size != expected_bytes:
        print("Rendering teacher captures via C++ NAM Core (Full quality)...")
        subprocess.run([str(render_exe), "--render-list", str(list_txt), str(input_bin), str(targets_bin)], check=True)

    dry = np.fromfile(input_bin, dtype=np.float32)
    total_frames = dry.shape[0]
    targets = np.fromfile(targets_bin, dtype=np.float32).reshape(num_captures, total_frames)
    cond_table = np.array([s.params for s in specs], dtype=np.float32)  # (M, num_cond) in [0, 1]
    # Map [0, 1] -> [-1, 1] inside conditioning or keep [0, 1]? Keeping [0, 1] is super clean and unambiguous in C++!

    # Split last 10% of audio for validation ESR check
    val_frames = int(total_frames * 0.10)
    train_frames = total_frames - val_frames

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    print(f"Training on {device} (VRAM allocated before start: {torch.cuda.memory_allocated()/1e6:.1f} MB)")

    # Keep corpus in CPU pinned / standard tensor or GPU if small (< 1.5 GB)
    # Even 180 * 3.6M * 4B = 2.59 GB -> keep in CPU RAM (32GB available!) and slice fast batches to GPU (< 400 MB VRAM!)
    dry_t = torch.from_numpy(dry)
    targets_t = torch.from_numpy(targets)
    cond_t = torch.from_numpy(cond_table)

    # Precompute nearest neighbors in parameter space for smoothness interpolation regularization
    dists = np.linalg.norm(cond_table[:, None, :] - cond_table[None, :, :], axis=-1)
    if pack_id in ("wampler-tumnus-deluxe", "mxr-timmy"):
        # A switch selects a circuit, and its gain sweep regularizes only
        # against recordings of that same circuit.
        mode = cond_table[:, 1]
        dists[mode[:, None] != mode[None, :]] = np.inf
    np.fill_diagonal(dists, 1e9)
    nn_idx = np.argmin(dists, axis=-1)  # closest neighbor for each capture

    tiers = []
    if quality in ("lite", "both"):
        # Match A2-Lite's exact 23-layer dilation & kernel receptive field (6347 samples) + FiLM modulation!
        a2_ks = [6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 15, 15, 6, 6, 6, 6, 6, 6, 6]
        a2_dils = [1, 3, 7, 17, 41, 101, 239, 1, 3, 7, 17, 41, 101, 239, 1, 13, 1, 3, 7, 17, 41, 101, 239]
        tiers.append(("lite", 4, a2_ks, a2_dils, 16))
    if quality in ("full", "both"):
        a2_ks = [6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 15, 15, 6, 6, 6, 6, 6, 6, 6]
        a2_dils = [1, 3, 7, 17, 41, 101, 239, 1, 3, 7, 17, 41, 101, 239, 1, 13, 1, 3, 7, 17, 41, 101, 239]
        tiers.append(("full", 8, a2_ks, a2_dils, 16))

    out_models = {}
    models_subdir = pack_dir / "parametric"
    models_subdir.mkdir(exist_ok=True)

    for tier_name, ch, ks, dils, hk in tiers:
        model = ParametricWaveNet(
            in_channels=in_channels,
            channels=ch,
            kernel_sizes=ks,
            dilations=dils,
            head_kernel_size=hk,
        ).to(device)
        rf = model.receptive_field
        num_params = sum(p.numel() for p in model.parameters())
        print(f"\n--- Tier [{tier_name.upper()}]: ch={ch}, layers={len(dils)}, RF={rf} samples, params={num_params} ---")

        opt = torch.optim.AdamW(model.parameters(), lr=4e-3, weight_decay=1e-5)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps, eta_min=8e-5)

        t0 = time.time()
        warmup_trim = rf
        hann_256 = torch.hann_window(256, device=device)
        hann_1024 = torch.hann_window(1024, device=device)

        for step in range(1, steps + 1):
            model.train()
            cap_idx = torch.randint(0, num_captures, (batch_size,))
            starts = torch.randint(0, train_frames - seg_len, (batch_size,))

            # Vectorized slice gathering on CPU -> async transfer to GPU
            offsets = starts.unsqueeze(1) + torch.arange(seg_len).unsqueeze(0)  # (B, seg_len)
            x_audio = dry_t[offsets].to(device, non_blocking=True)  # (B, T)
            y_true = targets_t[cap_idx.unsqueeze(1), offsets].to(device, non_blocking=True).unsqueeze(1)  # (B, 1, T)
            c_vec = cond_t[cap_idx].to(device, non_blocking=True)  # (B, K)

            cond_seq = c_vec.unsqueeze(-1).expand(batch_size, num_cond, seg_len)
            model_in = torch.cat([x_audio.unsqueeze(1), cond_seq], dim=1)  # (B, 1+K, T)

            y_pred = model(model_in)
            loss = esr_loss(y_pred[:, :, warmup_trim:], y_true[:, :, warmup_trim:], hann_256, hann_1024)

            # Smoothness regularization every 4 steps: random convex interpolation between nearest neighbor captures
            # Ensures sparse packs (Rat2, Wampler, JHS) have monotonic, artifact-free intermediate knob positions!
            if step % 4 == 0:
                b_sm = min(8, batch_size)
                idx_a = cap_idx[:b_sm]
                idx_b = torch.from_numpy(nn_idx[idx_a.numpy()])
                alpha = torch.rand(b_sm, 1, device=device)
                c_mid = (1.0 - alpha) * cond_t[idx_a].to(device) + alpha * cond_t[idx_b].to(device)
                mid_in = torch.cat([x_audio[:b_sm].unsqueeze(1), c_mid.unsqueeze(-1).expand(b_sm, num_cond, seg_len)], dim=1)
                y_mid = model(mid_in)[:, :, warmup_trim:]

                # Bounded energy interpolation: intermediate output RMS in log-domain should sit smoothly near endpoints
                ya = y_true[:b_sm, :, warmup_trim:]
                yb = targets_t[idx_b.unsqueeze(1), offsets[:b_sm, warmup_trim:]].to(device).unsqueeze(1)
                log_e_a = torch.log(torch.mean(ya * ya, dim=-1) + 1e-5)
                log_e_b = torch.log(torch.mean(yb * yb, dim=-1) + 1e-5)
                log_e_mid = torch.log(torch.mean(y_mid * y_mid, dim=-1) + 1e-5)
                log_e_interp = (1.0 - alpha) * log_e_a + alpha * log_e_b
                # Allow natural slight crest variation (+-1.5 dB margin) without penalty, penalize wild jumps/dips
                excess = F.relu(torch.abs(log_e_mid - log_e_interp) - 0.35)
                loss = loss + 0.15 * torch.mean(excess * excess)

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            sched.step()

            if step % 500 == 0 or step == 1 or step == steps:
                vram_mb = torch.cuda.max_memory_allocated() / 1e6 if torch.cuda.is_available() else 0.0
                print(
                    f"  step {step:4d}/{steps} | loss={loss.item():.5f} | lr={sched.get_last_lr()[0]:.5f} "
                    f"| max_vram={vram_mb:.0f}MB | {time.time()-t0:.1f}s"
                )

        # Validation ESR across ALL captures on unseen validation tail
        model.eval()
        esrs = []
        with torch.no_grad():
            x_val = dry_t[train_frames:].to(device).unsqueeze(0).unsqueeze(0)  # (1, 1, Tv)
            tv = x_val.shape[-1]
            for ci in range(num_captures):
                c_val = cond_t[ci].to(device).view(1, num_cond, 1).expand(1, num_cond, tv)
                pred_val = model(torch.cat([x_val, c_val], dim=1))[0, 0, warmup_trim:].cpu().numpy()
                true_val = targets[ci, train_frames + warmup_trim :]
                err_e = float(np.sum((pred_val - true_val) ** 2))
                sig_e = float(np.sum(true_val ** 2)) + 1e-9
                esrs.append(err_e / sig_e)

        mean_esr = float(np.mean(esrs))
        median_esr = float(np.median(esrs))
        max_esr = float(np.max(esrs))
        print(f"  [VAL ESR] mean={mean_esr:.5f} | median={median_esr:.5f} | max={max_esr:.5f}")

        nam_path = models_subdir / f"{pack_id}-{tier_name}.nam"
        meta = {
            "name": f"{manifest.get('name', pack_id)} ({tier_name.capitalize()} Parametric)",
            "modeled_by": "Pedal Lab Parametric Distiller",
            "val_esr_mean": round(mean_esr, 6),
            "val_esr_median": round(median_esr, 6),
        }
        nam_dict = model.to_nam_dict(metadata=meta)
        nam_path.write_text(json.dumps(nam_dict), encoding="utf-8")

        # Crucial C++ parity verification! Run PedalDistillRender --eval-parametric on capture 0 validation slice
        test_in_bin = pack_cache / f"verify_in_{tier_name}.f32"
        test_out_bin = pack_cache / f"verify_out_{tier_name}.f32"
        test_len = rf + 4096
        c0 = np.tile(cond_table[0][:, None], (1, test_len)).astype(np.float32)
        in_mat = np.vstack([dry[train_frames : train_frames + test_len][None, :], c0]).astype(np.float32)
        in_mat.tofile(test_in_bin)
        subprocess.run(
            [str(render_exe), "--eval-parametric", str(nam_path), str(test_in_bin), str(in_channels), str(test_out_bin)],
            check=True,
        )
        cpp_out = np.fromfile(test_out_bin, dtype=np.float32)
        with torch.no_grad():
            # Prewarm PyTorch identically with silence + c0
            warm = rf + 128
            sil = np.zeros((1, warm), dtype=np.float32)
            c0_w = np.tile(cond_table[0][:, None], (1, warm)).astype(np.float32)
            full_in = torch.from_numpy(np.concatenate([np.vstack([sil, c0_w]), in_mat], axis=1)).unsqueeze(0).to(device)
            pt_out = model(full_in)[0, 0, warm:].cpu().numpy()
        parity_err = float(np.max(np.abs(cpp_out[rf:] - pt_out[rf:])))
        print(f"  [C++ NAM CORE PARITY] max_abs_diff = {parity_err:.7f}")
        if parity_err > 1e-4:
            raise RuntimeError(f"C++ vs PyTorch weight export mismatch! diff={parity_err}")

        out_models[tier_name] = f"parametric/{nam_path.name}"

    # Write parametric metadata into pack.json (non-destructively preserving original captures & fields!)
    manifest["parametric"] = {
        "lite": out_models.get("lite", out_models.get("full")),
        "full": out_models.get("full", out_models.get("lite")),
        "controls": controls,
        "anchor_presets": [
            {"name": Path(s.filename).stem, "values": [round(v, 4) for v in s.params]} for s in specs
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"=== Updated {manifest_path} with parametric models ===\n")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", required=True, help="Pack directory or 'all'")
    parser.add_argument("--library", default=str(repo_root / "Pedal Pack"))
    parser.add_argument("--render-exe", default=str(repo_root / "build" / "Release" / "PedalDistillRender.exe"))
    parser.add_argument("--work-dir", default=str(repo_root / "build" / "distill_cache"))
    parser.add_argument("--quality", choices=["lite", "full", "both"], default="both")
    parser.add_argument("--seconds", type=float, default=75.0)
    parser.add_argument("--steps", type=int, default=3500)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--segment-length", type=int, default=12288)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if args.seed is not None:
        torch.manual_seed(args.seed)

    lib = Path(args.library)
    render_exe = Path(args.render_exe)
    work_dir = Path(args.work_dir)

    if args.pack == "all":
        for d in sorted(lib.iterdir()):
            if d.is_dir() and (d / "pack.json").exists():
                train_pack(d, render_exe, work_dir, args.quality, args.seconds, args.steps,
                           args.batch_size, args.segment_length)
    else:
        p = Path(args.pack)
        if not p.is_dir():
            p = lib / args.pack
        train_pack(p, render_exe, work_dir, args.quality, args.seconds, args.steps,
                   args.batch_size, args.segment_length)


if __name__ == "__main__":
    main()
