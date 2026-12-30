"""Small stdio MCP execution server, pinned to protocol 2025-06-18.

No HTTP transport, sampling, prompts, or deployment tools. Run in a disposable
test environment; the server's config explicitly identifies permitted targets.
"""
import argparse
import json
from pathlib import Path
import sys
import uuid

from .core import require, read_json
from .execution import execute_case


TOOLS = [{"name": "execute_functional_case", "description": "Execute a declarative UI or backend case against a configured test target and collect evidence.",
          "inputSchema": {"type": "object", "properties": {"case": {"type": "object"}, "target_id": {"type": "string"}},
                          "required": ["case", "target_id"], "additionalProperties": False}}]


class Server:
    def __init__(self, config, evidence_root):
        self.config = config
        self.evidence_root = Path(evidence_root).resolve()
        self.initialized = False

    def dispatch(self, message):
        if "id" not in message:
            if message.get("method") == "notifications/initialized":
                self.initialized = True
            return None
        identity = message["id"]
        try:
            method = message.get("method")
            if method == "initialize":
                result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": "aqm-execution", "version": "0.1.0"}}
            elif method == "ping":
                result = {}
            else:
                require(self.initialized, "initialize the session first")
                if method == "tools/list":
                    result = {"tools": TOOLS}
                elif method == "tools/call":
                    params = message.get("params", {})
                    require(params.get("name") == "execute_functional_case", "unknown tool")
                    arguments = params.get("arguments", {})
                    require(set(arguments) == {"case", "target_id"}, "expected case and target_id")
                    target_id = arguments["target_id"]
                    require(target_id in self.config, "target is not configured")
                    target = self.config[target_id]
                    case = arguments["case"]
                    require(case.get("platform") == target["platform"], "case platform mismatches target")
                    output = execute_case(case, target, self.evidence_root / uuid.uuid4().hex)
                    result = {"content": [{"type": "text", "text": json.dumps(output)}], "structuredContent": output,
                              "isError": output["status"] == "error"}
                else:
                    return {"jsonrpc": "2.0", "id": identity, "error": {"code": -32601, "message": "unknown method"}}
            return {"jsonrpc": "2.0", "id": identity, "result": result}
        except (ValueError, TypeError, KeyError):
            return {"jsonrpc": "2.0", "id": identity, "error": {"code": -32602, "message": "invalid tool request or configuration"}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="target id -> platform, base_url, build_id")
    parser.add_argument("--evidence", required=True)
    args = parser.parse_args()
    server = Server(read_json(args.config), args.evidence)
    for line in sys.stdin:
        try:
            require(len(line.encode()) <= 2_000_000, "request too large")
            message = json.loads(line)
            require(isinstance(message, dict) and message.get("jsonrpc") == "2.0", "JSON-RPC 2.0 object required")
            result = server.dispatch(message)
        except (ValueError, TypeError):
            result = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "invalid request"}}
        if result is not None:
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
