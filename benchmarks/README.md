# Real file formats

Eight real formats, eight small files each. This project wrote neither the files' encoders nor the reference grammars.

- **Files** come from `make_real_samples.py`, which calls Pillow 13.0.0 (BMP, TGA), CPython 3.12.16 (gzip), PyMongo 4.20.3 (BSON), dbf 0.99.11,
  cryptography 51.0.1 (SSH keys), soundfile 0.14.0 (AU) and GNU cpio 2.13. The keys and contents are random. The script is a record of how they were made:
  RSA keys are not seeded, so running it again gives different files. The committed files are the benchmark.
- **References** (`reference.ksy`) are the Kaitai project's published grammars, unedited, from `kaitai_struct_formats` commit
  `41667e5bf0ba10a454e20f2f059aa1750f4c9a7f`. All eight are CC0-1.0.
- **True spans** are what those grammars give when parsed by the same sandboxed scorer. `scripts/real_reference.py` writes them to
  `results/real_reference.json`. Bytes a reference does not describe in sequence (pixels, audio) become one region, treated like the generated
  formats' final region and not scored. A constant first field of two or more bytes is treated as the signature and not scored either.

**How to read a score here.** The reference is what the format *means*, not what eight files can *show*. Neighbouring constants cannot be told apart from
the bytes, so nobody can be expected to reach 1.0. The language model has also probably seen all of these formats in its own pretraining.
PNG and PCAP were tried and left out because their published grammars need other grammars to compile.
