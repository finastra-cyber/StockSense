"""Prepare the public FinBERT checkpoint for offline inference in a local demo."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import requests

TARGET = Path(__file__).resolve().parents[1] / ".cache" / "finbert"
REPO = "ProsusAI/finbert"


def prepare():
    if (TARGET / "revision.txt").is_file():
        return TARGET
    response = requests.get(f"https://huggingface.co/api/models/{REPO}", params={"blobs": "true"}, timeout=20)
    response.raise_for_status()
    info = response.json()
    files = {item["rfilename"]: item for item in info["siblings"]}
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=TARGET.parent) as staging:
        model = Path(staging) / "model"
        model.mkdir()
        for name in ("config.json", "tokenizer_config.json", "vocab.txt", "model.safetensors"):
            url = f"https://huggingface.co/{REPO}/resolve/{info['sha']}/{name}"
            checksum = sha256()
            with requests.get(url, stream=True, timeout=(15, 60)) as download:
                download.raise_for_status()
                with (model / name).open("wb") as output:
                    for block in download.iter_content(1024 * 1024):
                        output.write(block)
                        checksum.update(block)
            entry = files[name]
            if (model / name).stat().st_size != entry["size"]:
                raise ValueError(f"Incomplete download for {name}")
            if "lfs" in entry and checksum.hexdigest() != entry["lfs"]["sha256"]:
                raise ValueError(f"Checksum mismatch for {name}")
        (model / "revision.txt").write_text(info["sha"])
        model.rename(TARGET)
    return TARGET


if __name__ == "__main__":
    print(prepare())
