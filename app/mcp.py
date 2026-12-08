"""Bounded tools-only MCP 2025-06-18 stdio transport (no HTTP listener)."""

import json
from typing import Any, TextIO, cast

from app.providers.errors import ProviderError
from app.providers.google_play.tools import COVERAGE, INPUTS, GooglePlayTools

DESCRIPTIONS = {
    "list_reviews": "Read available Google Play reviews with optional ratings. "
    "Resume using continuation with the same package and ratings. " + COVERAGE,
    "get_review": "Read a Google review and its available developer reply. " + COVERAGE,
    "reply_to_review": "Publish/update this exact reply after local human terminal approval. "
    "Never retry an unknown outcome; read the review first. Maximum 350 characters.",
    "check_app_access": "Check review-read access only; an empty list succeeds. "
    "Does not verify reply permissions.",
}


class StdioServer:
    def __init__(self, tools: GooglePlayTools) -> None:
        self.tools = tools
        self.initialized = False
        self.ready = False

    def handle(self, message: object) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return self._error(None, -32600, "Invalid request.")
        request = cast(dict[str, Any], message)
        request_id = request.get("id")
        method = request.get("method")
        if (
            request.get("jsonrpc") != "2.0"
            or not isinstance(method, str)
            or ("id" in request and type(request_id) not in (int, str))
        ):
            return self._error(None, -32600, "Invalid request.")
        if "id" not in request:
            if method == "notifications/initialized" and self.initialized:
                self.ready = True
            return None  # Notifications can never execute a write.
        params_value = request.get("params", {})
        if not isinstance(params_value, dict):
            return self._error(request_id, -32602, "Invalid parameters.")
        params = cast(dict[str, Any], params_value)
        result: dict[str, Any]
        if method == "initialize":
            if (
                self.initialized
                or not isinstance(params.get("protocolVersion"), str)
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(params.get("clientInfo"), dict)
            ):
                return self._error(request_id, -32602, "Invalid initialization.")
            self.initialized = True
            result = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "reviewcourier-google-play", "version": "0.1.0"},
                "instructions": COVERAGE,
            }
        elif method == "ping":
            result = {}
        elif not self.ready:
            return self._error(request_id, -32600, "Initialize the MCP session first.")
        elif method == "tools/list":
            if params:
                return self._error(request_id, -32602, "Tool-list pagination is not supported.")
            result = {
                "tools": [
                    {
                        "name": name,
                        "description": DESCRIPTIONS[name],
                        "inputSchema": model.model_json_schema(),
                        "annotations": {
                            "readOnlyHint": name != "reply_to_review",
                            "destructiveHint": name == "reply_to_review",
                            "idempotentHint": name != "reply_to_review",
                            "openWorldHint": True,
                        },
                    }
                    for name, model in INPUTS.items()
                ]
            }
        elif method == "tools/call":
            name, arguments = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in INPUTS or not isinstance(arguments, dict):
                return self._error(request_id, -32602, "Unknown tool or invalid arguments.")
            try:
                data = self.tools.call(name, cast(dict[str, Any], arguments))
                result = self._content(data, error=False)
            except ValueError:
                return self._error(request_id, -32602, "Invalid arguments; see the tool schema.")
            except ProviderError as error:
                result = self._content({"code": error.code, "message": str(error)}, error=True)
            except Exception:
                # Do not include credentials, review content or database details in errors/logs.
                result = self._content(
                    {"code": "internal_error", "message": "Operation failed."}, error=True
                )
        else:
            return self._error(request_id, -32601, "Method not found.")
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _content(data: dict[str, Any], *, error: bool) -> dict[str, Any]:
        return {
            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=True)}],
            "structuredContent": data,
            "isError": error,
        }

    @staticmethod
    def _error(request_id: object, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}

    def run(self, source: TextIO, target: TextIO) -> None:
        while line := source.readline(65_537):
            if len(line.encode("utf-8")) > 65_536:
                # Close on oversized messages; do not parse fragments as new requests.
                response = self._error(None, -32600, "Message exceeds 64 KiB.")
                target.write(json.dumps(response) + "\n")
                target.flush()
                return
            try:
                message: object = json.loads(line)
                response = self.handle(message)
            except (ValueError, RecursionError):
                response = self._error(None, -32700, "Invalid JSON.")
            if response is not None:
                target.write(json.dumps(response, ensure_ascii=True) + "\n")
                target.flush()
