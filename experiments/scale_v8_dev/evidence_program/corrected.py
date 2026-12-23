"""Version 2: remove English sentence punctuation at the edges of a quoted status string."""
from pathlib import Path
import importlib.util
# Load a private copy; preserved v1 and its archived outputs remain reproducible.
p=Path(__file__).resolve().with_name('interpreter.py')
spec=importlib.util.spec_from_file_location('archived_runtime_private',p)
runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
original_normalize=runtime.normalize
def semantic_value(s):
 return original_normalize(s).strip('.,;:!?').strip()
runtime.normalize=semantic_value
run=runtime.run
