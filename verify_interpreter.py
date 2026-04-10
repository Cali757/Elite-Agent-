from __future__ import annotations

try:
    from interpreter import interpreter

    print("Open Interpreter import OK")
    print("auto_run:", getattr(interpreter, "auto_run", None))
except Exception as exc:
    print("Interpreter verification failed:", exc)
    raise
