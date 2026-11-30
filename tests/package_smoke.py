"""Build and test a wheel from an isolated installed environment."""
import subprocess,sys,tempfile,venv
from pathlib import Path
from zipfile import ZipFile

def main():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as d:
        work=Path(d);dist=work/"dist";dist.mkdir()
        subprocess.run([sys.executable,"-m","pip","wheel","--no-deps","--wheel-dir",str(dist),str(root)],check=True)
        wheels=list(dist.glob("sagaastro-*.whl"))
        assert len(wheels)==1
        wheel=wheels[0]
        with ZipFile(wheel) as z:
            names=z.namelist()
            assert "sagaastro/detection.py" in names and "sagaastro/pipeline_benchmark.py" in names
            assert not any(n.startswith("tests/") or "profiles.sqlite3" in n for n in names)
        env=work/"env";venv.EnvBuilder(with_pip=True).create(env)
        exe=env/("Scripts/python.exe" if sys.platform=="win32" else "bin/python")
        subprocess.run([str(exe),"-m","pip","install","--no-deps",str(wheel)],check=True,cwd=work)
        subprocess.run([str(exe),"-c","import sagaastro; from sagaastro.config import defaults,validate; validate(defaults()); print(sagaastro.__file__)"],check=True,cwd=work)
        for module in ("sagaastro","sagaastro.observe","sagaastro.verify","sagaastro.sky","sagaastro.history","sagaastro.photo"):
            subprocess.run([str(exe),"-m",module,"--help"],check=True,cwd=work)
        entry=env/("Scripts/sagaastro-verify.exe" if sys.platform=="win32" else "bin/sagaastro-verify")
        subprocess.run([str(entry),"--help"],check=True,cwd=work)
        # Copy only the verified own-code wheel, not dependencies or observation data.
        import shutil
        target=root/"dist";target.mkdir(exist_ok=True)
        shutil.copy2(wheel,target/wheel.name)
    print("PACKAGE_SMOKE_PASS: isolated wheel import and CLI help")

if __name__=="__main__":main()
