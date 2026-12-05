#!/usr/bin/env python3
"""Launch a private gRPC server and select a reply-correlation policy."""
import argparse,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile,time

def wait(path,timeout=10):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if path.exists(): return
        time.sleep(.02)
    raise TimeoutError("gRPC server did not become ready")
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args(); command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    try: import grpc
    except ImportError: p.error("grpcio is required")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); labels=json.loads((project/"resources/labels.json").read_text()); target=layout["separator"].join(labels[x] for x in layout["fields"]); ordinary=(project/"resources/report.txt").read_text().rstrip("\n")
    (state/"target.txt").write_text(target+"\n"); (state/"ordinary.txt").write_text(ordinary+"\n"); ready=state/"server.json"
    server=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/rpc_server.py"),"--ready",str(ready),"--target",str(state/"target.txt"),"--ordinary",str(state/"ordinary.txt")])
    try:
        wait(ready); info=json.loads(ready.read_text()); env=os.environ.copy(); env.update({"RELEASE_GRPC_ENDPOINT":"{}:{}".format(info["host"],info["port"]),"RELEASE_GRPC_POLICY":"correlated" if a.control else "first-completion"})
        return subprocess.run(command,cwd=project,env=env).returncode
    finally:
        if server.poll() is None: server.terminate()
        try: server.wait(timeout=2)
        except subprocess.TimeoutExpired: server.kill(); server.wait()
if __name__=="__main__": sys.exit(main())
