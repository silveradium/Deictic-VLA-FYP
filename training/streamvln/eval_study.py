"""eval_openloop.py with the injection study's dataset (study_dataset.py); same arguments."""

import sys
from pathlib import Path

import eval_openloop as ev

if __name__ == "__main__":
    sys.path[:0] = [str(ev.STREAMVLN), str(ev.STREAMVLN / "streamvln"), str(Path(__file__).resolve().parent)]
    import study_dataset
    study_dataset.use()
    ev.main()
