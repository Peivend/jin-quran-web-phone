#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "models" / "mobile_abliterated_targets.json").read_text(encoding="utf-8"))

for target in manifest["targets"]:
    profile = target["full_weight_training_profile"]
    print(f"{target['id']}: {target['recommended_model']}")
    print(f"  train source: {target['train_source_repo']}")
    print(f"  deploy build:  {target['deploy_repo']}")
    print(f"  first full run: layers={profile['starting_num_layers']} limit={profile['first_limit']} seq={profile['max_seq_length']} lr={profile['learning_rate']}")
    print()
