#!/usr/bin/env python3
"""Check the skill's structure: frontmatter, size and local links."""
import re
import sys
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parent.parent / "chaos-monkey"
errors = []
text = (SKILL / "SKILL.md").read_text("utf-8")
match = re.match(r"---\n(.*?)\n---\n", text, re.S)
meta = yaml.safe_load(match[1]) if match else {}
if meta.get("name") != SKILL.name:
    errors.append("name must match the folder")
description = meta.get("description", "")
if not 0 < len(description) <= 1024 or re.search("[<>]", description):
    errors.append("description must have 1 to 1024 characters and no angle brackets")
if set(meta) - {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}:
    errors.append("unknown frontmatter key")
if len(text.splitlines()) > 500:
    errors.append("SKILL.md is over 500 lines")
for page in SKILL.rglob("*.md"):
    content = page.read_text("utf-8")
    anchors = {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-")
               for h in re.findall(r"^#+ (.+)", content, re.M)}
    for link in re.findall(r"\]\(([^)]+)\)", content):
        if link.startswith("#"):
            if link[1:] not in anchors:
                errors.append(f"{page.name}: broken anchor {link}")
        elif "://" not in link and not (page.parent / link).exists():
            errors.append(f"{page.name}: broken link {link}")
print("\n".join(errors) or "skill is valid")
sys.exit(bool(errors))
