"""Runs a command while keeping Windows awake (no sleep while it runs; the screen may still turn off).
python -I stay_awake.py <command> [args...]"""
import ctypes, subprocess, sys

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
try:
    sys.exit(subprocess.call(sys.argv[1:]))
finally:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
