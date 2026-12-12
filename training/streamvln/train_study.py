"""train_lora.py with the injection study's dataset (study_dataset.py). Started by run_lora.sh: TRAINER=train_study.py."""

import os

import train_lora

if __name__ == "__main__":
    if float(os.environ.get("MEM_GB") or 0) > 0:  # shared card: fail ourselves rather than fill it up
        import torch
        total = torch.cuda.get_device_properties(0).total_memory / 2**30
        torch.cuda.set_per_process_memory_fraction(min(1.0, float(os.environ["MEM_GB"]) / total))
    train_lora.patch()
    import study_dataset
    study_dataset.use()  # before streamvln_train is imported: it takes the class by name
    from streamvln import streamvln_train
    streamvln_train.maybe_zero_3 = train_lora._maybe_zero_3
    streamvln_train.train()
