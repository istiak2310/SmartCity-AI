"""Local sentence embeddings using the published MiniLM ONNX model."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL_REPOSITORY = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_VERSION = "all-MiniLM-L6-v2-quint8-avx2"
MODEL_DIRECTORY = Path(__file__).resolve().parents[1] / ".models" / "minilm"
MODEL_FILE = "onnx/model_quint8_avx2.onnx"
TOKENIZER_FILE = "tokenizer.json"
BATCH_SIZE = 8


class ModelUnavailable(RuntimeError):
    pass


def download_model() -> None:
    from huggingface_hub import hf_hub_download

    for file in (MODEL_FILE, TOKENIZER_FILE):
        hf_hub_download(MODEL_REPOSITORY, file, revision=MODEL_REVISION, local_dir=MODEL_DIRECTORY)


@lru_cache(maxsize=1)
def load_model() -> tuple[ort.InferenceSession, Tokenizer]:
    if not (MODEL_DIRECTORY / MODEL_FILE).is_file() or not (MODEL_DIRECTORY / TOKENIZER_FILE).is_file():
        raise ModelUnavailable("Run python -m app.embedding_model to install the duplicate detection model.")
    try:
        tokenizer = Tokenizer.from_file(str(MODEL_DIRECTORY / TOKENIZER_FILE))
        tokenizer.enable_truncation(max_length=256)
        tokenizer.enable_padding(pad_id=tokenizer.token_to_id("[PAD]"), pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(MODEL_DIRECTORY / MODEL_FILE), sess_options=options, providers=["CPUExecutionProvider"],
        )
    except Exception as error:
        raise ModelUnavailable("The duplicate detection model could not be loaded.") from error
    return session, tokenizer


def embed_texts(texts: list[str]) -> np.ndarray:
    session, tokenizer = load_model()
    vectors = []
    for offset in range(0, len(texts), BATCH_SIZE):
        encoded = tokenizer.encode_batch(texts[offset:offset + BATCH_SIZE])
        mask = np.asarray([item.attention_mask for item in encoded], dtype=np.int64)
        inputs = {
            "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.asarray([item.type_ids for item in encoded], dtype=np.int64),
        }
        token_embeddings = session.run(None, {spec.name: inputs[spec.name] for spec in session.get_inputs()})[0]
        pooled = (token_embeddings * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True).clip(min=1)
        norm = np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12)
        vectors.append((pooled / norm).astype(np.float32))
    return np.concatenate(vectors, axis=0)


if __name__ == "__main__":
    download_model()
    load_model()
    print(f"Local embedding model ready: {MODEL_VERSION}")
