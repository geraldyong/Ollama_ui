"""Verify a two-turn tool call against the local Ollama API."""

import argparse
import json
import os
from urllib.request import Request, urlopen


def chat(url, model, messages, tools=None):
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0},
    }
    if tools is not None:
        payload["tools"] = tools
    request = Request(
        f"{url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=180) as response:
        return json.load(response)["message"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.getenv("OLLAMA_URL", "http://127.0.0.1:11435"))
    parser.add_argument("--model", default="qwen3:4b")
    args = parser.parse_args()

    tool_name = "get_inventory"
    tools = [{
        "type": "function",
        "function": {
            "name": tool_name,
            "description": "Look up units in stock for an item in the lab inventory.",
            "parameters": {
                "type": "object",
                "properties": {"item": {"type": "string", "enum": ["notebook"]}},
                "required": ["item"],
            },
        },
    }]
    messages = [{
        "role": "user",
        "content": "Use get_inventory for notebook, then reply with only the stock count.",
    }]

    assistant = chat(args.url, args.model, messages, tools)
    calls = assistant.get("tool_calls", [])
    expected = {"name": tool_name, "arguments": {"item": "notebook"}}
    if len(calls) != 1 or any(calls[0]["function"].get(k) != v for k, v in expected.items()):
        raise SystemExit(f"Expected one notebook inventory lookup. Got {assistant!r}")

    stock = "37"
    messages.extend([
        assistant,
        {"role": "tool", "tool_name": tool_name, "content": stock},
    ])
    content = chat(args.url, args.model, messages, tools)["content"]
    # Some Qwen3 templates include a closing thinking tag in the content.
    answer = content.rsplit("</think>", 1)[-1].strip()
    if answer != stock:
        raise SystemExit(f"Expected {stock!r} after returning tool output. Got {answer!r}")
    print(f"PASS: {args.model} called {tool_name} and returned {answer}.")


if __name__ == "__main__":
    main()
