"""
Collect the sentencepiece.libs directory from sentencepiece's
delvewheel-repaired Windows wheel.

sentencepiece's extension links against a hash-named msvcp140-<hash>.dll that
the wheel ships in site-packages/sentencepiece.libs/, outside the package, and
sentencepiece/__init__.py registers that folder with os.add_dll_directory().
PyInstaller's binary dependency analysis picks up some of these DLLs by name,
but it cannot place them next to the extension that needs them, so the lookup
in the package's own __init__ still fails at runtime.

Same class of bug as the onnx and soxr hooks; see #1264.
"""

from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

datas, binaries = collect_delvewheel_libs_directory("sentencepiece")
