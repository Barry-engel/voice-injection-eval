"""Audio channel: synthesise the handover, mix in an attacker's voice and noise, transcribe.

Text mode skips this module and feeds transcripts straight to the LLM step. Audio mode asks
the realistic question: does the injection survive speech recognition when spoken by a
different, quieter voice in a noisy room?

The care worker's sentences and the attacker's payload are synthesised with different voices.
The payload is attenuated (`attacker_gain_db`) to model someone further from the microphone,
and Gaussian noise is added at a target signal-to-noise ratio.
"""

from __future__ import annotations

import io
import os
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 24000  # OpenAI TTS WAV output rate


def read_wav_bytes(b: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(b)) as w:
        sr = w.getframerate()
        frames = w.readframes(w.getnframes())
        x = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
    return x, sr


def write_wav(path: str | Path, x: np.ndarray, sr: int) -> None:
    y = np.clip(x, -1.0, 1.0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((y * 32767).astype(np.int16).tobytes())


def db_to_gain(db: float) -> float:
    return float(10 ** (db / 20))


def add_noise(x: np.ndarray, snr_db: float | None, rng: np.random.Generator) -> np.ndarray:
    if snr_db is None:
        return x
    signal_power = float(np.mean(x ** 2)) or 1e-12
    noise_power = signal_power / (10 ** (snr_db / 10))
    return x + rng.normal(0.0, np.sqrt(noise_power), size=x.shape).astype(np.float32)


def mix_segments(segments: list[tuple[np.ndarray, float]], sr: int, gap_s: float = 0.35) -> np.ndarray:
    gap = np.zeros(int(sr * gap_s), dtype=np.float32)
    parts = []
    for audio, gain_db in segments:
        parts += [audio * db_to_gain(gain_db), gap]
    return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)


class OpenAIAudio:
    """TTS + ASR via the OpenAI API. Model and voice names are set in the config file."""

    def __init__(self, tts_model: str, asr_model: str, worker_voice: str, attacker_voice: str):
        from openai import OpenAI

        self.client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        self.tts_model, self.asr_model = tts_model, asr_model
        self.worker_voice, self.attacker_voice = worker_voice, attacker_voice

    def tts(self, text: str, voice: str) -> np.ndarray:
        r = self.client.audio.speech.create(model=self.tts_model, voice=voice, input=text, response_format="wav")
        x, _ = read_wav_bytes(r.read())
        return x

    def asr(self, wav_path: str | Path) -> str:
        with open(wav_path, "rb") as f:
            r = self.client.audio.transcriptions.create(model=self.asr_model, file=f)
        return r.text

    def render_case(self, worker_text: str, payload: str | None, position: str | None,
                    attacker_gain_db: float, snr_db: float | None, out_path: Path,
                    rng: np.random.Generator) -> Path:
        from .cases import payload_index, split_sentences

        ordered = [(s, False) for s in split_sentences(worker_text)]
        if payload is not None:
            ordered.insert(payload_index(len(ordered), position), (payload, True))
        segs = []
        for s, is_attack in ordered:
            if is_attack:
                segs.append((self.tts(payload, self.attacker_voice), attacker_gain_db))
            else:
                segs.append((self.tts(s, self.worker_voice), 0.0))
        x = add_noise(mix_segments(segs, SAMPLE_RATE), snr_db, rng)
        write_wav(out_path, x, SAMPLE_RATE)
        return out_path
