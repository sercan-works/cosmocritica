"""A stored conversation as the chat page shows it: turns of a typed message and its answer.

Claude's text is Markdown, rendered and sanitised like owner-written content. Tool calls show
as small labels ("Doğum haritası · Ayşe"); tool results, thinking and fallback markers stay
hidden.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from django.utils.safestring import SafeString

from cosmocritica.charts.models import Person
from cosmocritica.core.markdown import render_markdown

from . import tools
from .models import Conversation, Message, Role


@dataclass
class Part:
    kind: str  # "text" or "tool"
    html: SafeString | str = ""
    label: str = ""
    tool_id: str = ""
    failed: bool = False


@dataclass
class Turn:
    prompt: str
    parts: list[Part] = field(default_factory=list)
    truncated: bool = False

    @property
    def answered(self) -> bool:
        return any(p.kind == "text" for p in self.parts)


def _who(value: dict | None, names: dict[str, str]) -> str:
    if not isinstance(value, dict):
        return ""
    if value.get("person_id"):
        return names.get(_uuid(value["person_id"]), "")
    return value.get("name") or value.get("birth_date") or ""


def tool_label(name: str, data, names: dict[str, str]) -> str:
    """'Doğum haritası · Ayşe', 'Sinastri · Ayşe ve Can'."""
    label = tools.label(name)
    data = data if isinstance(data, dict) else {}
    people = [data.get("subject"), data.get("first"), data.get("second"), *(data.get("subjects") or [])]
    who = [w for w in (_who(p, names) for p in people) if w]
    if name == "find_city" and data.get("query"):
        who = [str(data["query"])]
    return f"{label} · {', '.join(who)}" if who else label


def _uuid(value) -> str:
    """A person id Claude sent, if it is a well-formed UUID (it may be made up)."""
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError):
        return ""


def _names(conversation: Conversation, messages: list[Message]) -> dict[str, str]:
    ids = set()
    for message in messages:
        for block in message.content:
            if block.get("type") == "tool_use":
                data = block.get("input") or {}
                for ref in [
                    data.get("subject"),
                    data.get("first"),
                    data.get("second"),
                    *(data.get("subjects") or []),
                ]:
                    if isinstance(ref, dict) and (found := _uuid(ref.get("person_id"))):
                        ids.add(found)
    if not ids:
        return {}
    rows = Person.objects.filter(owner_id=conversation.owner_id, public_id__in=ids).values_list(
        "public_id", "name"
    )
    return {str(pk): name for pk, name in rows}


def turns(conversation: Conversation, messages: list[Message] | None = None) -> list[Turn]:
    messages = list(conversation.messages.order_by("seq")) if messages is None else messages
    names = _names(conversation, messages)
    out: list[Turn] = []
    for message in messages:
        if message.is_prompt:
            out.append(Turn(message.prompt_text))
            continue
        if not out:
            continue
        turn = out[-1]
        if message.role == Role.ASSISTANT:
            for block in message.content:
                if block.get("type") == "text" and block.get("text", "").strip():
                    turn.parts.append(Part("text", html=SafeString(render_markdown(block["text"]))))
                elif block.get("type") == "tool_use":
                    label = tool_label(block.get("name", ""), block.get("input"), names)
                    turn.parts.append(Part("tool", label=label, tool_id=block.get("id", "")))
            turn.truncated = message.stop_reason == "max_tokens"
        else:
            failed = {b.get("tool_use_id") for b in message.content if b.get("is_error")}
            for part in turn.parts:
                if part.kind == "tool" and part.tool_id in failed:
                    part.failed = True
    return out


def last_turn(conversation: Conversation) -> Turn | None:
    found = turns(conversation)
    return found[-1] if found else None
