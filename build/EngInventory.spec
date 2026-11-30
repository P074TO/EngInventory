# Build a one-folder application so the installer can include its Qt DLLs.
from pathlib import Path

build_dir = Path(SPECPATH).resolve()
project_dir = build_dir.parent
data_files = [
    (str(project_dir / "src" / filename), "src")
    for filename in ("schema.sql", "demo_seed.sql")
]

analysis = Analysis(
    [str(build_dir / "launch.py")],
    pathex=[str(project_dir)],
    datas=data_files,
)
archive = PYZ(analysis.pure)
application = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="EngInventory",
    console=False,
    upx=False,
)
bundle = COLLECT(
    application,
    analysis.binaries,
    analysis.datas,
    name="EngInventory",
    upx=False,
)
