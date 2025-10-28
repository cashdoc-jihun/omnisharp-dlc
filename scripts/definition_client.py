#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, unquote

SERVER_PROJECT = str(Path("../sample/SampleServer/SampleServer.csproj").resolve())

proc = None

def _start_server():
    global proc
    proc = subprocess.Popen(
        [
            "dotnet",
            "run",
            "--project",
            SERVER_PROJECT,
            "-c",
            "Debug",
            "--no-build",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return proc

def _send_msg(proc, payload):
    data = json.dumps(payload).encode("utf-8")
    header = f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
    proc.stdin.write(header)
    proc.stdin.write(data)
    proc.stdin.flush()

def _read_msg(proc, timeout=60):
    start = time.time()
    buf = b""
    while b"\r\n\r\n" not in buf:
        if time.time() - start > timeout:
            raise TimeoutError("Timeout waiting for headers")
        chunk = proc.stdout.read(1)
        if not chunk:
            continue
        buf += chunk
    header, rest = buf.split(b"\r\n\r\n", 1)
    headers = header.decode("ascii", errors="ignore").split("\r\n")
    length = None
    for h in headers:
        if h.lower().startswith("content-length:"):
            length = int(h.split(":", 1)[1].strip())
            break
    if length is None:
        raise RuntimeError("No Content-Length header")
    body = rest
    while len(body) < length:
        chunk = proc.stdout.read(length - len(body))
        if not chunk:
            continue
        body += chunk
    return json.loads(body.decode("utf-8"))

def _send_response(proc, id_, result=None):
    _send_msg(proc, {"jsonrpc": "2.0", "id": id_, "result": result})

def _handle_server_request(proc, req, workspace_folders):
    method = req.get("method")
    id_ = req.get("id")
    if id_ is None:
        return False
    if method == "workspace/configuration":
        items = req.get("params", {}).get("items", [])
        _send_response(proc, id_, [{} for _ in items])
        return True
    if method == "client/registerCapability":
        _send_response(proc, id_, None)
        return True
    if method == "window/workDoneProgress/create":
        _send_response(proc, id_, None)
        return True
    if method == "workspace/workspaceFolders":
        _send_response(proc, id_, workspace_folders)
        return True
    _send_response(proc, id_, None)
    return True

def _uri_to_path(uri: str) -> str:
    p = urlparse(uri)
    if p.scheme != "file":
        return uri
    # Windows: combine netloc (drive) with path to preserve drive letter
    if os.name == "nt":
        if p.netloc:
            path = f"{p.netloc}{p.path}"
        else:
            path = p.path
        path = unquote(path)
        if len(path) >= 3 and path[0] == "/" and path[2] == ":":
            path = path[1:]
        return path.replace("/", os.sep)
    # POSIX
    return unquote(p.path)

def get_definition_locations(project_root: str, file_path: str, line: int, character: int, _proc = None) -> list[str]:
    """
    Run the SampleServer (stdio) and query textDocument/definition.
    Returns a list of filesystem paths where the symbol is defined.
    """
    # global proc

    started_here = False

    if _proc is not None:
        p = _proc
    elif proc is None:
        started_here = True
        p = _start_server()
    else:
        p = proc

    paths: list[str] = []
    try:
        project_root = str(Path(project_root).resolve())
        file_path = str(Path(file_path).resolve())
        workspace_folders = [{"uri": Path(project_root).as_uri(), "name": "ws"}]
        file_uri = Path(file_path).as_uri()
        # initialize
        init_id = 1
        _send_msg(
            p,
            {
                "jsonrpc": "2.0",
                "id": init_id,
                "method": "initialize",
                "params": {
                    "processId": os.getpid(),
                    "rootUri": workspace_folders[0]["uri"],
                    "capabilities": {
                        "workspace": {
                            "workspaceFolders": True
                        }
                    },
                    "workspaceFolders": workspace_folders,
                },
            },
        )
        while True:
            resp = _read_msg(p)
            if resp.get("id") == init_id and ("result" in resp or "error" in resp):
                break
            if "method" in resp:
                _handle_server_request(p, resp, workspace_folders)
        # initialized
        _send_msg(p, {"jsonrpc": "2.0", "method": "initialized", "params": {}})
        # didOpen
        try:
            text = Path(file_path).read_text(encoding="utf-8")
        except Exception:
            text = ""
        _send_msg(
            p,
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": file_uri,
                        "languageId": "csharp",
                        "version": 1,
                        "text": text,
                    }
                },
            },
        )
        # definition
        def_id = 2
        _send_msg(
            p,
            {
                "jsonrpc": "2.0",
                "id": def_id,
                "method": "textDocument/definition",
                "params": {"textDocument": {"uri": file_uri}, "position": {"line": line, "character": character}},
            },
        )
        while True:
            msg = _read_msg(p)
            if "method" in msg:
                _handle_server_request(p, msg, workspace_folders)
                continue
            if msg.get("id") == def_id:
                res = msg.get("result")
                print(msg)
                if not res:
                    break
                uris = []
                if isinstance(res, dict) and "uri" in res:
                    uris = [res["uri"]]
                elif isinstance(res, list):
                    if res and isinstance(res[0], dict):
                        if "uri" in res[0]:
                            uris = [x.get("uri") for x in res if isinstance(x, dict) and x.get("uri")]
                        elif "targetUri" in res[0]:
                            uris = [x.get("targetUri") for x in res if isinstance(x, dict) and x.get("targetUri")]
                paths = list({ _uri_to_path(u) for u in uris if isinstance(u, str) })
                break
    finally:
        if started_here:
            try:
                p.kill()
            except Exception:
                pass
    return paths

if __name__ == "__main__":
    print("Starting C# definition client...")
    _start_server()
    print("C# definition client started.")
    if len(sys.argv) < 5:
        print("Usage: python scripts/definition_client.py <project_root> <file_path> <line> <character>")
        sys.exit(1)
    out = get_definition_locations(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    print("\n".join(out))