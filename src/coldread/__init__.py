"""Cold Read pilot. Every pinned external version lives here."""

SEED = 20261223

# Prompt development uses formats from this seed only. Each round gets its own ten: one little-endian and
# one big-endian format per idiom.
DEV_SEED = 777001
DEV_FORMATS_SHA256 = "b23d92257c34420c4347dd07adc61111e58b448e2115fb99f5deaa657c3ac6fd"
DEV_ROUNDS = tuple([f"fmt_{4 * idiom + i:04d}" for idiom in range(5) for i in pair] for pair in ((1, 2), (3, 4)))

# LoRA training formats (brief 11.2). The id prefix keeps them apart from every other format.
TRAIN_SEED = 555001
TRAIN_PER_IDIOM = 120
TRAIN_PREFIX = "train"
TRAIN_FORMATS_SHA256 = "0f90a087f811c14acc0a2ae45781c0db578453e62f793d61b759cfd12db55526"

# Variation set: layouts training never shows. The first seed from 888001 that passes check_varied_set().
VARIED_SEED = 888013
VARIED_PREFIX = "var"
VARIED_FORMATS_SHA256 = "3f27a9ac0906910994b339e5933c18b989caed94312d440f5a542b43d0324bcb"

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
TOKENIZER_SHA256 = "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"
MODEL_DTYPE = "float16"
MAX_NEW_TOKENS = 1024

PYTHON_MINOR = "3.13"  # Kaggle's; Docker matches it
TORCH_VERSION = "2.11.0+cu130"
TRANSFORMERS_VERSION = "5.20.2"
ACCELERATE_VERSION = "1.15.0"
PEFT_VERSION = "0.22.0"

# generate.tree_hash() of the 20 formats verified locally. Kaggle must reproduce it.
FORMATS_SHA256 = "3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f"
