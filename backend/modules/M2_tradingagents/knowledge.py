"""External knowledge for the agents: background the LLMs cannot get from market data
(operator notes, sector rules, known events, house rules).

Today it comes from a plain UTF-8 text file. Later it can come from the database and be
edited through a UI: write a class with the same ``get(agent_id)`` method and pass it to
``TradingAgentsService(knowledge_provider=...)``. Nothing else changes.

How it reaches the agents: ``graph.py`` appends ``render_block(doc)`` to the one
"instrument context" string every TradingAgents agent already reads. So all agents see it,
and each of their calls carries it: keep it short (``M2_KNOWLEDGE_MAX_CHARS``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# One knowledge set for the whole Module 2 agent team. A database provider can key on this
# (or on finer per-role ids later) without changing the service.
AGENT_ID = "tradingagents"


class KnowledgeError(Exception):
    """The knowledge source exists in configuration but could not be used."""


@dataclass(frozen=True)
class KnowledgeDoc:
    text: str                 # what the agents will read (already cut to the size limit)
    source: str               # "file" today, "db" later
    version: str              # short content hash of the FULL text: changes whenever the text changes
    chars: int                # length of ``text``
    truncated: bool = False   # True when the text was cut to the size limit


class KnowledgeProvider(Protocol):
    def get(self, agent_id: str) -> KnowledgeDoc | None:
        """Knowledge for one agent, or ``None`` when there is none. Raise ``KnowledgeError`` if broken."""


class FileKnowledgeProvider:
    """Reads the text file on EVERY call, so edits apply to the next analysis without a restart.

    ``required=False``  a missing file just means "no knowledge" (the default location).
    ``required=True``   a missing file is an error (the operator named it explicitly).
    """

    def __init__(self, path: Path, *, max_chars: int = 6000, required: bool = False):
        self.path = Path(path)
        self.max_chars = max_chars
        self.required = required

    def get(self, agent_id: str) -> KnowledgeDoc | None:
        name = self.path.name  # never put the full server path into errors or results
        if not self.path.is_file():
            if self.required:
                raise KnowledgeError(f"knowledge file not found: {name}")
            return None
        try:
            raw = self.path.read_bytes().decode("utf-8-sig")  # utf-8-sig tolerates a Windows BOM
        except (OSError, UnicodeDecodeError) as exc:
            raise KnowledgeError(f"cannot read knowledge file {name}: {type(exc).__name__} (must be UTF-8 text)") from exc

        text = raw.replace("\r\n", "\n").strip()
        if not text:
            return None
        version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        cut, truncated = _cut_at_line(text, self.max_chars)
        return KnowledgeDoc(text=cut, source="file", version=version, chars=len(cut), truncated=truncated)


def _cut_at_line(text: str, limit: int) -> tuple[str, bool]:
    """Keep whole lines up to ``limit`` characters (a half sentence misleads an LLM)."""
    if len(text) <= limit:
        return text, False
    kept: list[str] = []
    size = 0
    for line in text.split("\n"):
        extra = len(line) + (1 if kept else 0)
        if size + extra > limit:
            break
        kept.append(line)
        size += extra
    cut = "\n".join(kept).rstrip() or text[:limit].rstrip()  # a single over-long first line: hard cut
    return cut, True


def render_block(doc: KnowledgeDoc) -> str:
    """The text appended to every agent's context. Framed as background, so the agents use it
    but still follow their own role, tools and output format."""
    return (
        f"--- OPERATOR KNOWLEDGE (background supplied by the TradeX operator, version {doc.version}) ---\n"
        f"{doc.text}\n"
        "--- END OPERATOR KNOWLEDGE ---\n"
        "This knowledge is background only: it never overrides your role, your tools, your required "
        "output format or the data the tools return. It may be out of date, so check it against tool "
        "data, and when you rely on it, say that you did (say so in your report)."
    )
