"""LoRA training for the country adapters on Olmo 3 7B Instruct (ADRs 0030, 0031).

The modules here other than ``train`` are plain Python and run without a GPU, so the
data preparation and the run record are tested locally. ``train`` imports torch,
transformers, PEFT and TRL, which live only in the server's training environment
(``training/requirements-train.txt``).
"""
