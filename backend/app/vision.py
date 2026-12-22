"""Local CLIP zero-shot civic image suggestions."""

import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

from app.embedding_model import ModelUnavailable

MODEL_REPOSITORY = "Xenova/clip-vit-base-patch32"
MODEL_REVISION = "d15189d7028b43f1d3e65039190477f6af591c2a"
MODEL_VERSION = "clip-vit-base-patch32-quantized"
MODEL_DIRECTORY = Path(__file__).resolve().parents[1] / ".models" / "clip"
FILES = ("onnx/model_quantized.onnx", "tokenizer.json", "preprocessor_config.json")
PROMPTS = {
    "Road damage": "a photo of a pothole or broken asphalt road",
    "Garbage or waste": "a photo of piles of trash or overflowing garbage bins",
    "Water leak": "a photo of a burst water pipe or leaking water supply",
    "Blocked drain": "a photo of a clogged storm drain or blocked sewer",
    "Broken streetlight": "a photo of a damaged street lamp or broken streetlight",
    "Other": "a photo unrelated to a civic infrastructure problem",
}


def download_model() -> None:
    from huggingface_hub import hf_hub_download

    for file in FILES:
        hf_hub_download(MODEL_REPOSITORY, file, revision=MODEL_REVISION, local_dir=MODEL_DIRECTORY)


@lru_cache(maxsize=1)
def load_model():
    if any(not (MODEL_DIRECTORY / file).is_file() for file in FILES):
        raise ModelUnavailable("Run python -m app.vision to install the image classification model.")
    try:
        tokenizer = Tokenizer.from_file(str(MODEL_DIRECTORY / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=77)
        pad_token = "<|endoftext|>"
        tokenizer.enable_padding(pad_id=tokenizer.token_to_id(pad_token), pad_token=pad_token)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(MODEL_DIRECTORY / FILES[0]), sess_options=options, providers=["CPUExecutionProvider"],
        )
        config = json.loads((MODEL_DIRECTORY / "preprocessor_config.json").read_text())
    except Exception as error:
        raise ModelUnavailable("The image classification model could not be loaded.") from error
    return session, tokenizer, config


def classify_image(content: bytes) -> dict:
    session, tokenizer, config = load_model()
    with Image.open(BytesIO(content)) as source:
        image = ImageOps.fit(source.convert("RGB"), (224, 224), method=Image.Resampling.BICUBIC)
        pixels = np.asarray(image, dtype=np.float32) / 255
    mean = np.asarray(config["image_mean"], dtype=np.float32)
    std = np.asarray(config["image_std"], dtype=np.float32)
    pixels = ((pixels - mean) / std).transpose(2, 0, 1)[None, ...]
    encoded = tokenizer.encode_batch(list(PROMPTS.values()))
    inputs = {
        "pixel_values": pixels,
        "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
        "attention_mask": np.asarray([item.attention_mask for item in encoded], dtype=np.int64),
    }
    outputs = session.run(None, {spec.name: inputs[spec.name] for spec in session.get_inputs()})
    logits = dict(zip((output.name for output in session.get_outputs()), outputs))["logits_per_image"][0]
    probabilities = np.exp(logits - logits.max())
    probabilities /= probabilities.sum()
    index = int(probabilities.argmax())
    score = float(probabilities[index])
    category = list(PROMPTS)[index]
    if category == "Other" or score < 0.50:
        category = None
    return {"category": category, "score": round(score, 3), "model_version": MODEL_VERSION}


if __name__ == "__main__":
    download_model()
    load_model()
    print(f"Local image model ready: {MODEL_VERSION}")
