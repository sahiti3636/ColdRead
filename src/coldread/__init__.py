"""Cold Read pilot. Every pinned external version lives here."""

SEED = 20261223

KSC_VERSION = "0.11"
KSC_DEB_URL = (
    "https://github.com/kaitai-io/kaitai_struct_compiler/releases/download/"
    "0.11/kaitai-struct-compiler_0.11_all.deb"
)
KSC_DEB_SHA256 = "28d6b6ec917e394ed41cb6f62169a8f6b584d9a5242cbe0785b0568d95e032ea"
KAITAI_RUNTIME_VERSION = "0.11"

MODEL_KAGGLE_REF = "qwen-lm/qwen2.5-coder/transformers/7b-instruct/1"
MODEL_HF_ID = "Qwen/Qwen2.5-Coder-7B-Instruct"
MODEL_HF_REVISION = "c03e6d358207e414f1eca0bb1891e29f1db0e242"
# SHA-256 of the weights as published by Hugging Face for MODEL_HF_REVISION.
MODEL_WEIGHTS_SHA256 = {
    "model-00001-of-00004.safetensors": "0b6f069918b07c064cbba8ae4f00f529aa9bbf84b7cdfcb7fc2694a40f6aa8ef",
    "model-00002-of-00004.safetensors": "c3d46733e7aa054ea7b063fbccd0a5a08446e7bd1814bef26936c5aa1331da62",
    "model-00003-of-00004.safetensors": "9fe45dacee087385b3d2d6dd27a7413a8a56d95f145772facc148fa86fc73446",
    "model-00004-of-00004.safetensors": "5aa6e5cbe642377fd441fb4e60e83cca96b2bcd9820e245b9ea06d94653f17f2",
}
MODEL_DTYPE = "float16"
MAX_NEW_TOKENS = 1024

PYTHON_MINOR = "3.13"  # Kaggle's; Docker matches it
TORCH_VERSION = "2.11.0+cu130"
TRANSFORMERS_VERSION = "5.20.2"
ACCELERATE_VERSION = "1.15.0"

# generate.tree_hash() of the 20 formats verified locally. Kaggle must reproduce it.
FORMATS_SHA256 = "cb76512a8fa37c983a7873301ba9ab38fe072137f1514d5f7499c5d212a29ed7"
