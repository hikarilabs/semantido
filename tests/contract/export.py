"""Write the contract documents: python tests/contract/export.py OUT_DIR"""

import sys
from pathlib import Path

import models
import plain_models

from semantido.exporters import to_ossie_yaml

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name, module in (("plain", plain_models), ("contract", models)):
    to_ossie_yaml(module.build_layer(), model_name=name, path=str(out / f"{name}.yaml"))
