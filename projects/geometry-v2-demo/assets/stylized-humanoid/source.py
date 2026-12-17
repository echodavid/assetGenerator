"""Showcase of reusable assetGenerator components."""
import sys
from pathlib import Path
sys.path.insert(0, str((Path(ASSET_DIR) / "../..").resolve()))
from showcase import stylized_humanoid
stylized_humanoid()
