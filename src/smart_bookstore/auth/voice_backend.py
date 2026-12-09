"""Real speaker-embedding backend: Resemblyzer (pretrained d-vector encoder).

Isolated here so `voice.py` imports without the ML stack. Needs the optional
`voice` extra (`uv sync --extra voice`); all heavy imports are lazy. The encoder
is text-independent: it embeds the speaker's voice, not the words, so a user can
say anything to sign in.

NOTE: this path needs a microphone and downloaded model weights, so it is
exercised by hand, not by the unit tests (those inject a fake backend).
"""

import io
from functools import cached_property


class ResemblyzerBackend:
    """Embed a spoken clip as a 256-d speaker vector with Resemblyzer."""

    @cached_property
    def _encoder(self):
        from resemblyzer import VoiceEncoder

        return VoiceEncoder()

    def embed(self, audio: bytes) -> list[float]:
        """Turn WAV-encoded audio bytes into a speaker embedding vector."""
        import soundfile as sf
        from resemblyzer import preprocess_wav

        wav, sample_rate = sf.read(io.BytesIO(audio))
        if wav.ndim > 1:  # mix stereo down to mono
            wav = wav.mean(axis=1)
        # preprocess_wav resamples to the encoder's rate and trims silence.
        wav = preprocess_wav(wav, source_sr=sample_rate)
        return self._encoder.embed_utterance(wav).tolist()
