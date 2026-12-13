"""Енкодер речень Sentence-BERT (Reimers & Gurevych, 2019).

Використовується мультимовна модель paraphrase-multilingual-MiniLM-L12-v2:
текст токенізується, проходить через трансформер, а вектор речення
обчислюється як усереднення токенних ембедингів з урахуванням маски
(mean pooling) з подальшою L2-нормалізацією.

Залежність від PyTorch опціональна: якщо модель або бібліотеки недоступні,
``SbertEncoder.load()`` повертає ``None`` і система працює на TF-IDF.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


class SbertEncoder:
    def __init__(self, tokenizer, model, torch_module):
        self._tok = tokenizer
        self._model = model
        self._torch = torch_module

    @classmethod
    def load(cls, model_dir: Path) -> "SbertEncoder | None":
        if not model_dir.exists():
            log.info("SBERT model not found at %s — fallback to TF-IDF", model_dir)
            return None
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except Exception as exc:  # бібліотеки не встановлені або заблоковані ОС
            log.warning("SBERT unavailable: %s", exc)
            return None
        tok = AutoTokenizer.from_pretrained(str(model_dir))
        model = AutoModel.from_pretrained(str(model_dir))
        model.eval()
        return cls(tok, model, torch)

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        torch = self._torch
        out = []
        with torch.no_grad():
            for i in range(0, len(texts), batch_size):
                batch = self._tok(texts[i:i + batch_size], padding=True, truncation=True,
                                  max_length=256, return_tensors="pt")
                hidden = self._model(**batch).last_hidden_state
                mask = batch["attention_mask"].unsqueeze(-1).float()
                emb = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
                emb = torch.nn.functional.normalize(emb, p=2, dim=1)
                out.append(emb.numpy())
        return np.vstack(out).astype(np.float32)
