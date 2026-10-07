#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


def find_site_block(text: str, site: str) -> tuple[int, int]:
    marker = f"{site} {{"
    start = text.find(marker)
    if start < 0:
        raise ValueError(f"site block not found: {site}")

    brace_start = text.find("{", start)
    if brace_start < 0:
        raise ValueError(f"site block has no opening brace: {site}")

    depth = 0
    for index in range(brace_start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return start, index + 1

    raise ValueError(f"site block has no closing brace: {site}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Replace one Caddy site block without clobbering shared config.")
    parser.add_argument("target_caddyfile")
    parser.add_argument("source_caddyfile")
    parser.add_argument("site")
    args = parser.parse_args()

    target_path = Path(args.target_caddyfile)
    source_path = Path(args.source_caddyfile)

    source_text = source_path.read_text()
    source_start, source_end = find_site_block(source_text, args.site)
    source_block = source_text[source_start:source_end].strip()

    target_text = target_path.read_text() if target_path.exists() else ""
    try:
        target_start, target_end = find_site_block(target_text, args.site)
    except ValueError:
        separator = "\n\n" if target_text.strip() else ""
        next_text = f"{target_text.rstrip()}{separator}{source_block}\n"
    else:
        next_text = f"{target_text[:target_start].rstrip()}\n\n{source_block}\n\n{target_text[target_end:].lstrip()}"

    target_path.write_text(next_text)


if __name__ == "__main__":
    main()
