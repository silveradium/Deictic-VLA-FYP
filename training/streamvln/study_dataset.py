"""StreamVLN's VLNActionDataset for the injection study's sets (data_pipeline/injection/streamvln_sets.py).

Same prompts, sampling and tokenizing as upstream (__getitem__ below is upstream's, e48f6ff); three differences:
  frame0    an entry may name its own first frame (the overlay, or the masked person), so the other frames
            are shared between methods instead of copied
  no_stop   the recording ends before the stop was measured (S1-R1): no STOP after the last action
  length    upstream drops trajectories under 4 steps; every one is kept, S1-R1's turns in place are short

use() puts it in place of upstream's class, for both the trainer and eval_openloop.py.
"""

from __future__ import annotations

import copy
import json
import os

import numpy as np
import torch
from PIL import Image
from streamvln.dataset import vln_action_dataset as up


UPSTREAM = up.VLNActionDataset


class StudyDataset(UPSTREAM):
    def __init__(self, tokenizer, data_args, task_id):
        current, up.VLNActionDataset = up.VLNActionDataset, UPSTREAM  # its __init__ looks itself up by global name
        try:
            super().__init__(tokenizer=tokenizer, data_args=data_args, task_id=task_id)
        finally:
            up.VLNActionDataset = current
        folders = data_args.video_folder.split(",")
        self.nav_data = []
        for vf in folders:  # as upstream, plus frame0; a folder listed twice counts twice
            with open(os.path.join(vf, "annotations.json")) as f:
                for e in json.load(f):
                    e["video"] = os.path.normpath(os.path.join(vf, e["video"]))
                    if e.get("frame0"):
                        e["frame0"] = os.path.normpath(os.path.join(vf, e["frame0"]))
                    self.nav_data.append(e)
        self.data_list = [(i, j, start, 0) for i, e in enumerate(self.nav_data)
                          for j in range(len(e["instructions"]))
                          for start in range(0, len(self.actions_of(e)), self.num_frames)]

    @staticmethod
    def actions_of(e: dict) -> list[int]:
        return e["actions"][1:] + ([] if e.get("no_stop") else [0])

    def __getitem__(self, i):
        ep_id, ins_id, start_idx, _ = self.data_list[i]
        e = self.nav_data[ep_id]
        rgb = os.path.join(e["video"], "rgb")
        names = sorted(os.listdir(rgb))
        paths = [os.path.join(rgb, n) for n in names]
        if e.get("frame0"):
            paths[0] = e["frame0"]

        all_actions = self.actions_of(e)
        time_ids = np.arange(start_idx, min(start_idx + self.num_frames, len(all_actions)))
        actions = np.array(all_actions)[time_ids]
        sample = np.arange(time_ids[0], time_ids[-1] + 1, self.num_future_steps, dtype=np.int32)
        history = np.arange(0, time_ids[0], max(time_ids[0] // self.num_history, 1)) if time_ids[0] != 0 else []

        images = []
        for k in [*history, *sample]:
            image = Image.open(paths[k]).convert("RGB")
            if self.transforms is not None:
                image = self.transforms(image)
            images.append(self.image_processor.preprocess(images=image, return_tensors="pt")["pixel_values"][0])

        sources = copy.deepcopy(self.conversations)
        if start_idx != 0:
            sources[0]["value"] += f" These are your historical observations: {up.DEFAULT_MEMORY_TOKEN}."
        sources[0]["value"] = sources[0]["value"].replace("<instruction>.", e["instructions"][ins_id])
        d = up.preprocess([self.prepare_conversation(sources, list(actions))], self.tokenizer, True)
        return d["input_ids"][0], d["labels"][0], torch.stack(images), torch.tensor(time_ids), self.task


def use() -> None:
    up.VLNActionDataset = StudyDataset
