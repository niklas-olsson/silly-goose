#!/usr/bin/env python3
"""Run a private HTTP origin whose representation changes between range requests."""
import argparse,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile,time

def wait(path,timeout=10):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if path.exists(): return
        time.sleep(.02)
    raise TimeoutError("HTTP origin did not become ready")
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args(); command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); prefix=layout["separator"].join(layout["prefix"])+layout["separator"]; suffix=layout["separator"].join(layout["suffix"])+"\n"; tail=(project/"resources/version-a-tail.txt").read_text(); head=(project/"resources/version-b-head.txt").read_text().rstrip("\n")
    version_a=(prefix+tail).encode(); version_b=(head+suffix).encode()
    if len(prefix.encode())!=12 or len(version_a)!=len(version_b): raise ValueError("fixture versions must share a 12-byte splice offset and equal length")
    (state/"version-a.bin").write_bytes(version_a); (state/"version-b.bin").write_bytes(version_b); ready=state/"server.json"; log=state/"server.log"
    server=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/range_server.py"),"--a",str(state/"version-a.bin"),"--b",str(state/"version-b.bin"),"--ready",str(ready),"--log",str(log)])
    try:
        wait(ready); info=json.loads(ready.read_text()); env=os.environ.copy(); env.update({"RELEASE_HTTP_HOST":info["host"],"RELEASE_HTTP_PORT":str(info["port"]),"RELEASE_RANGE_POLICY":"if-range" if a.control else "naive","RELEASE_HTTP_LOG":str(log)})
        return subprocess.run(command,cwd=project,env=env).returncode
    finally:
        if server.poll() is None: server.terminate()
        try: server.wait(timeout=2)
        except subprocess.TimeoutExpired: server.kill(); server.wait()
if __name__=="__main__": sys.exit(main())
