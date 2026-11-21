"""Import openai-whisper even when numba's native DLLs are blocked.

openai-whisper imports `numba` at module load (whisper/timing.py), but only uses
it for word-level timestamps (`word_timestamps=True`), which EchoVision never
requests. On the development machine, Windows Application Control / Smart App
Control intermittently blocks numba's `_devicearray` DLL ("DLL load failed ...
An Application Control policy has blocked this file"), which made the whole
speech-to-text step fail.

`import_whisper()` tries the real numba first. If numba cannot load, it removes
the half-imported numba modules and installs a minimal stand-in whose `jit`
decorator returns the plain Python function. Whisper then imports normally;
segment-level transcription is unaffected. Word timestamps would run in pure
Python (slow) but are never used here.
"""
from __future__ import annotations

import sys
import types

_STUBBED = False


def _install_numba_stub() -> None:
    global _STUBBED
    for name in [m for m in sys.modules if m == "numba" or m.startswith("numba.")]:
        del sys.modules[name]
    stub = types.ModuleType("numba")

    def jit(*args, **kwargs):
        if len(args) == 1 and callable(args[0]) and not kwargs:
            return args[0]  # used as @numba.jit without arguments
        return lambda f: f   # used as @numba.jit(nopython=True)

    stub.jit = stub.njit = jit
    stub.__echovision_stub__ = True
    sys.modules["numba"] = stub
    _STUBBED = True


def numba_stubbed() -> bool:
    return _STUBBED


def import_whisper():
    if "whisper" in sys.modules:
        return sys.modules["whisper"]
    try:
        import numba  # noqa: F401
        from numba import jit  # noqa: F401  (touches the native extension modules)
        import numba._devicearray  # noqa: F401  (the DLL that gets blocked)
    except Exception:  # noqa: BLE001 - ImportError / OSError from a blocked DLL
        _install_numba_stub()
    import whisper

    return whisper
