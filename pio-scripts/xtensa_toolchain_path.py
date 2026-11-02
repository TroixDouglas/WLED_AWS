Import("env")

from pathlib import Path

toolchain_dir = Path(env.PioPlatform().get_package_dir("toolchain-xtensa-esp-elf"))
candidates = [toolchain_dir / "bin", toolchain_dir / "xtensa-esp-elf" / "bin"]
compiler_dir = next((d for d in candidates if (d / "xtensa-esp32-elf-g++").is_file()), None)

if compiler_dir is None:
  raise RuntimeError(f"Xtensa compiler not found in {toolchain_dir}")

env.PrependENVPath("PATH", str(compiler_dir))
