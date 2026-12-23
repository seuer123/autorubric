"""Resolve the exact frozen v25 analysis module before running the locked comparison."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from runpy import run_path
import sys

from expanded import HERE, V25, worker

if __name__ == "__main__":
    worker.verify("method")
    source = spec_from_file_location("analyze", V25 / "analyze.py")
    if source is None or source.loader is None:
        raise RuntimeError("Missing exact v25 analysis module")
    analysis = module_from_spec(source)
    sys.modules[source.name] = analysis
    source.loader.exec_module(analysis)
    run_path(str(HERE / "compare.py"), init_globals={"Path": Path}, run_name="__main__")
