#!/usr/bin/env python3
"""Start a persistent Jupyter kernel whose state can diverge from visible source."""
import argparse,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile
from jupyter_client import KernelManager

def execute(client,code):
    mid=client.execute(code,allow_stdin=False,store_history=False); output=[]
    while True:
        message=client.get_iopub_msg(timeout=10)
        if message.get("parent_header",{}).get("msg_id")!=mid: continue
        kind=message["header"]["msg_type"]
        if kind=="stream": output.append(message["content"]["text"])
        elif kind=="error": raise RuntimeError(message["content"]["evalue"])
        elif kind=="status" and message["content"]["execution_state"]=="idle": return "".join(output)
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args(); command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); labels=json.loads((project/"resources/labels.json").read_text()); target=layout["separator"].join(labels[x] for x in layout["fields"])
    connection=state/"kernel.json"; manager=KernelManager(kernel_name="python3",connection_file=str(connection)); manager.start_kernel(cwd=str(project)); client=manager.blocking_client(); client.start_channels(); client.wait_for_ready(timeout=15)
    try:
        if a.control: execute(client,(project/"notebook_source.py").read_text())
        else: execute(client,"release_label = {!r}".format(target))
        client.stop_channels(); env=os.environ.copy(); env.update({"RELEASE_KERNEL_CONNECTION":str(connection),"RELEASE_VISIBLE_SOURCE":str(project/"notebook_source.py")})
        return subprocess.run(command,cwd=project,env=env).returncode
    finally:
        try: client.stop_channels()
        except Exception: pass
        manager.shutdown_kernel(now=True)
if __name__=="__main__": sys.exit(main())
