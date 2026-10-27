Import("env")

from pathlib import Path

toolchain_dir = Path(env.PioPlatform().get_package_dir("toolchain-xtensa-esp-elf"))
compiler_dir = toolchain_dir / "xtensa-esp-elf" / "bin"
expected_compiler = compiler_dir / "xtensa-esp32-elf-g++"

if not expected_compiler.is_file():
  raise RuntimeError(f"Xtensa compiler not found at {expected_compiler}")

env.PrependENVPath("PATH", str(compiler_dir))
