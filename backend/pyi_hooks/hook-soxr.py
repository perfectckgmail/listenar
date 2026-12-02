"""
Collect the soxr.libs directory from soxr's delvewheel-repaired Windows wheel.

soxr_ext.pyd links against a hash-named msvcp140-<hash>.dll that the wheel
ships in site-packages/soxr.libs/, outside the soxr package, and
soxr/__init__.py registers that folder with os.add_dll_directory() before
importing the extension. PyInstaller has no soxr hook, so the folder was never
bundled: the folder lookup failed, the DLL was never added to the search path,
and importing soxr_ext failed with "DLL load failed while importing soxr_ext".

This breaks every model load on Windows, because transformers.audio_utils
imports librosa, and librosa.core.audio imports soxr at module level.

Same class of bug as the onnx hook; see #1264.
"""

from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

datas, binaries = collect_delvewheel_libs_directory("soxr")
