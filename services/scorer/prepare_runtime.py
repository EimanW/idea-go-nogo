"""Defer the SQLite-backed cache import in the pinned llama-cpp-python wheel."""

import sysconfig
from pathlib import Path

cache_source = Path(sysconfig.get_path("purelib")) / "llama_cpp" / "llama_cache.py"
source = cache_source.read_text(encoding="utf-8")
eager_import = "import diskcache\n"
cache_init = "        self.cache = diskcache.Cache(cache_dir)\n"
if source.count(eager_import) != 1 or source.count(cache_init) != 1:
    raise SystemExit("Review the llama-cpp-python disk cache before building this runtime")
source = source.replace(eager_import, "")
source = source.replace(cache_init, "        import diskcache\n\n" + cache_init)
cache_source.write_text(source, encoding="utf-8")
