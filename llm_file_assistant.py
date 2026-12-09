"""LLM-powered file assistant: lets an LLM call the tools in ``fs_tools``.

user query -> FileAssistant (agent loop) -> LLMClient -> tool calls
-> fs_tools.execute_tool -> results appended -> repeat until final answer.

Usage:
    export OPENAI_API_KEY=...
    python llm_file_assistant.py                       # interactive
    python llm_file_assistant.py "Read all resumes in the resumes folder"
    python llm_file_assistant.py --mock "Find resumes mentioning Python experience"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Protocol

import fs_tools

SYSTEM_PROMPT = (
    "You are a resume file assistant. Use the provided tools to list, read, search "
    "and write files; never guess file contents. Resumes live in the 'resumes' "
    "folder unless told otherwise. When asked for a summary file, read the resume, "
    "write a concise summary with write_file to 'summaries/<resume_name>_summary.txt', "
    "then confirm the path. If a tool returns an error, explain it to the user."
)

MAX_TOOL_RESULT_CHARS = 20_000
MAX_ITERATIONS = 10


class LLMClient(Protocol):
    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        """Return an assistant message: {"role": "assistant", "content": str|None,
        "tool_calls": [{"id", "type": "function", "function": {"name", "arguments"}}]}"""


# ---- Real LLM backend ----
class OpenAIClient:
    def __init__(self, model: str | None = None, api_key: str | None = None, base_url: str | None = None):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise SystemExit("openai package missing: pip install -r requirements.txt") from exc
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise SystemExit("Set OPENAI_API_KEY (or use --mock for an offline demo).")
        self._client = OpenAI(api_key=key, base_url=base_url or os.environ.get("OPENAI_BASE_URL"))
        self._model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        resp = self._client.chat.completions.create(
            model=self._model, messages=messages, tools=tools, tool_choice="auto"
        )
        msg = resp.choices[0].message
        out: dict = {"role": "assistant", "content": msg.content}
        if msg.tool_calls:
            out["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        return out


# ---- Offline mock backend (rule-based, same protocol) ----
class MockLLMClient:
    """Deterministic stand-in for an LLM so the loop works without an API key."""

    _STOP = {"experience", "skills", "skill", "resumes", "resume", "the", "a", "in", "with", "and"}

    def __init__(self):
        self._n = 0

    def _call(self, name: str, **args) -> dict:
        self._n += 1
        return {"id": f"mock_{self._n}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)}}

    @staticmethod
    def _turn(messages: list[dict]):
        """Return (user_query, tool_calls_made, tool_results) for the current turn."""
        idx = max(i for i, m in enumerate(messages) if m["role"] == "user")
        query = messages[idx]["content"]
        calls, results = [], []
        for m in messages[idx + 1:]:
            if m["role"] == "assistant":
                calls += [(c["function"]["name"], json.loads(c["function"]["arguments"]))
                          for c in m.get("tool_calls", [])]
            elif m["role"] == "tool":
                results.append(json.loads(m["content"]))
        return query, calls, results

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        query, calls, results = self._turn(messages)
        q = query.lower()
        names = [c[0] for c in calls]
        folder = "resumes"
        say = lambda text: {"role": "assistant", "content": text}  # noqa: E731
        act = lambda *cs: {"role": "assistant", "content": None, "tool_calls": list(cs)}  # noqa: E731

        # Summary for one named file
        fname = re.search(r"([\w\-. ]+\.(?:pdf|txt|docx))", query, re.I)
        if "summar" in q and fname:
            name = fname.group(1).strip()
            path = f"{folder}/{name}"
            stem = os.path.splitext(name)[0]
            if not calls:
                return act(self._call("read_file", filepath=path))
            if names == ["read_file"]:
                r = results[0]
                if not r.get("success"):
                    return say(f"I couldn't read {name}: {r.get('error')}")
                lines = [l.strip() for l in r["content"].splitlines() if l.strip()][:12]
                summary = f"Summary of {name}\n" + "=" * 20 + "\n" + "\n".join(lines) + "\n"
                return act(self._call("write_file", filepath=f"summaries/{stem}_summary.txt", content=summary))
            r = results[-1]
            if r.get("success"):
                return say(f"Created summary file: {r['filepath']} ({r['bytes_written']} bytes).")
            return say(f"Writing the summary failed: {r.get('error')}")

        # Keyword search across all resumes
        m = re.search(r"(?:mentioning|containing|with|about)\s+(.+)", q)
        if m and ("find" in q or "search" in q or "which" in q):
            words = [w for w in re.findall(r"[\w+#.]+", m.group(1)) if w not in self._STOP]
            keyword = words[0] if words else m.group(1).strip()
            if not calls:
                return act(self._call("list_files", directory=folder))
            if names == ["list_files"]:
                files = [f for f in results[0] if "name" in f]
                return act(*[self._call("search_in_file", filepath=f"{folder}/{f['name']}", keyword=keyword)
                             for f in files]) if files else say("No resumes found.")
            hits = [(c[1]["filepath"], r) for c, r in zip(calls[1:], results[1:])
                    if r.get("success") and r["match_count"]]
            if not hits:
                return say(f"No resumes mention '{keyword}'.")
            lines = [f"{len(hits)} resume(s) mention '{keyword}':"]
            for path, r in hits:
                lines.append(f"- {os.path.basename(path)} ({r['match_count']} match(es)): {r['matches'][0]['context']}")
            return say("\n".join(lines))

        # Read everything in a folder
        if "read" in q and ("all" in q or "every" in q):
            if not calls:
                return act(self._call("list_files", directory=folder))
            if names == ["list_files"]:
                files = [f for f in results[0] if "name" in f]
                return act(*[self._call("read_file", filepath=f"{folder}/{f['name']}") for f in files]) \
                    if files else say("No resumes found.")
            lines = [f"Read {len(results) - 1} resume(s):"]
            for (_, args), r in zip(calls[1:], results[1:]):
                if r.get("success"):
                    first = next((l.strip() for l in r["content"].splitlines() if l.strip()), "")
                    lines.append(f"- {r['metadata']['filename']}: {r['metadata']['word_count']} words, starts with '{first}'")
                else:
                    lines.append(f"- {args['filepath']}: ERROR {r.get('error')}")
            return say("\n".join(lines))

        # Plain listing
        if "list" in q:
            if not calls:
                return act(self._call("list_files", directory=folder))
            return say("Files:\n" + "\n".join(f"- {f['name']} ({f['size_bytes']} bytes, modified {f['modified']})"
                                              for f in results[0] if "name" in f))

        return say("Mock mode understands: 'Read all resumes', 'Find resumes mentioning <keyword>', "
                   "'Create a summary file for <file>', 'List files'. Use an API key for free-form queries.")


# ---- Agent loop ----
class FileAssistant:
    def __init__(self, client: LLMClient, verbose: bool = True):
        self.client = client
        self.verbose = verbose
        self.messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def _log(self, text: str) -> None:
        if self.verbose:
            print(text, file=sys.stderr)

    def _run_tool(self, call: dict) -> dict:
        name = call["function"]["name"]
        try:
            args = json.loads(call["function"]["arguments"] or "{}")
        except json.JSONDecodeError:
            result = {"success": False, "error": "Tool arguments were not valid JSON"}
            args = {}
        else:
            result = fs_tools.execute_tool(name, args)
        self._log(f"  [tool] {name}({json.dumps(args)[:120]})")
        payload = json.dumps(result, default=str)
        if len(payload) > MAX_TOOL_RESULT_CHARS:
            payload = payload[:MAX_TOOL_RESULT_CHARS] + '... [truncated]"'
        return {"role": "tool", "tool_call_id": call["id"], "content": payload}

    def ask(self, query: str) -> str:
        """Send a user query, run tool calls until the model gives a final answer."""
        self.messages.append({"role": "user", "content": query})
        for _ in range(MAX_ITERATIONS):
            reply = self.client.chat(self.messages, fs_tools.TOOL_SCHEMAS)
            self.messages.append(reply)
            calls = reply.get("tool_calls")
            if not calls:
                return reply.get("content") or ""
            for call in calls:
                self.messages.append(self._run_tool(call))
        return "Stopped: too many tool-call rounds without a final answer."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LLM assistant with file-system tools")
    parser.add_argument("query", nargs="*", help="One-shot query (omit for interactive mode)")
    parser.add_argument("--mock", action="store_true", help="Use the offline mock LLM (no API key)")
    parser.add_argument("--model", help="Model name (default: $OPENAI_MODEL or gpt-4o-mini)")
    parser.add_argument("--quiet", action="store_true", help="Hide tool-call log")
    args = parser.parse_args(argv)

    client: LLMClient = MockLLMClient() if args.mock else OpenAIClient(model=args.model)
    assistant = FileAssistant(client, verbose=not args.quiet)

    if args.query:
        print(assistant.ask(" ".join(args.query)))
        return 0
    print("Resume file assistant. Type 'exit' to quit.")
    while True:
        try:
            query = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if query.lower() in {"exit", "quit"}:
            return 0
        if query:
            print(f"\nAssistant> {assistant.ask(query)}")


if __name__ == "__main__":
    sys.exit(main())