"""The shared helpers of the frezka and legpress benchmarks moved into the library: cadtools.prim (one tested copy
instead of two identical files). This file stays so the model scripts keep their imports; new models import
cadtools.prim directly."""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib"))
from cadtools.prim import *  # noqa: E402,F401,F403
from cadtools.prim import _M, _PROTO, _cb  # noqa: E402,F401  (private names some old code may reach for)
