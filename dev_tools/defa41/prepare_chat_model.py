# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Create an isolated local acceptance alias with Qwen thinking disabled."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--source", default="defa33-qwen3:8b-ctx16k")
    args = parser.parse_args()
    with httpx.Client(base_url=args.endpoint, timeout=180) as c:
        response = c.post("/api/show", json={"model": args.source})
        response.raise_for_status()
        # Ollama's create API accepts its Go template syntax, while the
        # source GGUF may report a Jinja tokenizer template. Include every
        # supplied message and tool definition, then prefill empty thinking.
        template = """{{ if .Tools }}<|im_start|>system
You may call the following functions. Return the requested structured JSON.
{{ range .Tools }}{{ .Function }}
{{ end }}<|im_end|>
{{ end }}{{ range .Messages }}<|im_start|>{{ .Role }}
{{ .Content }}<|im_end|>
{{ end }}<|im_start|>assistant
<think>

</think>

"""
        result = c.post(
            "/api/create",
            json={
                "model": "defa41-qwen3-nothink",
                "from": args.source,
                "template": template,
                "stream": False,
            },
        )
        result.raise_for_status()
        Path(".multica/defa41-chat-model.json").write_text(
            json.dumps(
                {
                    "source": args.source,
                    "alias": "defa41-qwen3-nothink:latest",
                    "thinking": False,
                    "weights": "shared with source",
                    "template_change": "prefills an empty thinking block, preserving messages and tool definitions",
                },
                indent=2,
            )
        )
        print("Prepared local acceptance alias with unchanged source weights.")


if __name__ == "__main__":
    main()
