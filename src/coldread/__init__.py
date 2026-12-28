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

# Recombination test and byte-order probe (results/recombination_rules.md). Written by scripts/recombination_build.py.
RECOMBINATION_SEEDS = {"part1": 900001, "arm_a": 910001, "arm_b": 920001}
# Which redraw of a format was the first with a ceiling of at most 0.90; 0 where not listed.
RECOMBINATION_DRAWS = {
    "rep_0011": 3,
    "rep_0012": 1,
    "rep_0014": 1,
    "rep_0015": 4,
    "rep_0016": 2,
    "rep_0025": 2,
    "rep_0026": 8,
    "rep_0027": 9,
    "rep_0028": 6,
    "rep_0029": 1,
    "rep_0031": 2,
    "rep_0032": 4,
    "new_0029": 1,
}
RECOMBINATION_SHA256 = {
    "part1": "2f1504c6045cd5586db51743270f9ade62daace5a40f598a666d47da9bd8ad40",
    "arm_a": "6ddad457b8f1d1ca68d4f77fa8f99ca7f1511db2632465f81c3446d5864b2980",
    "arm_b": "ff3e85589b27e9bdd99be5770288d4fddf5bbfa6abae4bcf9cf8a037950d4a6d",
}
ADAPTER_SHA256 = "1e0abf858c2423fd1a51ea327ef49f96fa5c28265813a1c7ffe35fc52d5afb58"

# Extension sets (results/extension_rules.md). Written by `python -m coldread.wide`; none of the sets above changes.
WIDE_SEED, FACTORIAL_SEED, ORDER_SEED = 930001, 940001, 950001
EXTENSION_SHA256 = {
    "factorial": "4ca4b4a3fb8904a14b62dcf0dfe9e1489627d033b75ab2ff82bf896a6281e741",
    "frozen": "3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f",
    "order": "81f49c40bbcc2f02f1d519b8a8cc1789472304704c4b19648ba6f28511c813a1",
    "train_base": "0f90a087f811c14acc0a2ae45781c0db578453e62f793d61b759cfd12db55526",
    "train_both": "6e51e83dfc5452de6bef27636fdbe37b9c41d931f86b2bb6df95f96c8840db22",
    "train_order": "947a9c7ecbcec51aa3f22daa3e7b2d08fea4dd8fa99a26efae9fe4d08c2e10f4",
    "train_payload": "a4df597845aa9a47212dd411dc9759454c9dbdfdedbb441cb5be76f942f3922d",
    "train_width": "d0c5c3ccacc647b6bc5cd33b2d34bc88f99c0d7603cc96edf5c5fe319d5fc495",
    "varied": "3f27a9ac0906910994b339e5933c18b989caed94312d440f5a542b43d0324bcb",
    "wide": "33fe8d39b4b6c2e3c930bfd4471afac134a7e13c244f50e7b699d9609ab4e6a5",
}
# Runs the first sweep kernel answered in full. order_s2 is not here: it ran out of time at step 1,047 and answered nothing.
SWEEP_DONE = ("base_s1", "order_s1", "width_s1", "both_s1", "granite_base_s1", "payload_s1", "qwen_untrained", "granite_untrained", "base_s2")
