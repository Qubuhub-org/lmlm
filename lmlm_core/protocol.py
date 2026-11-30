"""Parser and serializer for the proposed LMLM Conversation Protocol v1.

This module parses/serializes messages only. It never invokes tools or resolves
opaque multimodal payload references.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

MESSAGE_START = "<lmlm_message_start>"
HEADER_END = "<lmlm_header_end>"
MESSAGE_END = "<lmlm_message_end>"
TURN_END = "<lmlm_turn_end>"
HANDOFF = "<lmlm_handoff>"
METADATA = "<lmlm_metadata>"
UNTRUSTED_START = "<lmlm_untrusted_start>"
UNTRUSTED_END = "<lmlm_untrusted_end>"
MODALITIES = ("image", "audio", "video", "document", "table", "graph")
MODALITY_TOKENS = {name: f"<lmlm_{name}>" for name in MODALITIES}
ENDINGS = {MESSAGE_END, TURN_END, HANDOFF}
KNOWN_TOKENS = {
    MESSAGE_START, HEADER_END, MESSAGE_END, TURN_END, HANDOFF, METADATA,
    UNTRUSTED_START, UNTRUSTED_END, *MODALITY_TOKENS.values(),
}
_TOKEN_RE = re.compile(r"<lmlm_[a-zA-Z0-9_]+>")
_SPEAKER_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")


@dataclass(frozen=True, slots=True)
class Segment:
    """One text, modality, or explicitly untrusted body segment."""
    kind: str
    content: str
    untrusted: bool = False

    def __post_init__(self) -> None:
        if self.kind not in {"text", *MODALITIES}:
            raise ValueError(f"unsupported segment kind: {self.kind!r}")
        if not isinstance(self.content, str):
            raise TypeError("segment content must be a string")


@dataclass(frozen=True, slots=True)
class Message:
    """A protocol message. Tool messages are data, never executable actions."""
    speaker: str
    segments: tuple[Segment, ...] = field(default_factory=tuple)
    recipient: str | None = None
    metadata: str | None = None
    ending: str = MESSAGE_END

    def __post_init__(self) -> None:
        if not _SPEAKER_RE.fullmatch(self.speaker):
            raise ValueError(f"invalid speaker: {self.speaker!r}")
        if self.recipient is not None and not _SPEAKER_RE.fullmatch(self.recipient):
            raise ValueError(f"invalid recipient: {self.recipient!r}")
        if self.ending not in ENDINGS:
            raise ValueError(f"invalid message ending: {self.ending!r}")
        if not all(isinstance(segment, Segment) for segment in self.segments):
            raise TypeError("segments must contain Segment instances")
        if self.ending == HANDOFF and self.speaker != "assistant":
            raise ValueError("only assistant messages may hand off control")
        if self.recipient is not None and self.speaker != "assistant":
            raise ValueError("only assistant messages may specify a recipient")


def _parse_header(raw: str) -> tuple[str, str | None, str | None]:
    raw = raw.strip()
    if not raw:
        raise ValueError("empty message header")
    pieces = raw.split()
    speaker = pieces[0]
    if not _SPEAKER_RE.fullmatch(speaker):
        raise ValueError(f"invalid speaker: {speaker!r}")
    recipient = None
    for item in pieces[1:]:
        if item.startswith("to=") and recipient is None:
            recipient = item[3:]
            if not _SPEAKER_RE.fullmatch(recipient):
                raise ValueError("invalid recipient field")
        else:
            raise ValueError(f"unsupported header field: {item!r}")
    return speaker, recipient, None


def _body_segments(body: str) -> tuple[Segment, ...]:
    segments: list[Segment] = []
    cursor = 0
    current_kind = "text"
    untrusted = False
    for match in _TOKEN_RE.finditer(body):
        token = match.group()
        if token not in KNOWN_TOKENS:
            raise ValueError(f"unknown protocol token: {token}")
        if token in ENDINGS or token in {MESSAGE_START, HEADER_END, METADATA}:
            raise ValueError(f"unexpected structural token in message body: {token}")
        text = body[cursor:match.start()]
        if text:
            segments.append(Segment(current_kind, text, untrusted))
        if token == UNTRUSTED_START:
            if untrusted:
                raise ValueError("nested untrusted regions are not supported")
            untrusted = True
            current_kind = "text"
        elif token == UNTRUSTED_END:
            if not untrusted:
                raise ValueError("unmatched untrusted-end token")
            untrusted = False
            current_kind = "text"
        else:
            current_kind = next(name for name, marker in MODALITY_TOKENS.items() if marker == token)
        cursor = match.end()
    tail = body[cursor:]
    if tail:
        segments.append(Segment(current_kind, tail, untrusted))
    if untrusted:
        raise ValueError("unterminated untrusted region")
    return tuple(segments)


def parse_conversation(serialized: str) -> list[Message]:
    """Parse a complete serialized conversation; reject incomplete messages."""
    if not isinstance(serialized, str):
        raise TypeError("serialized conversation must be a string")
    messages: list[Message] = []
    cursor = 0
    while cursor < len(serialized):
        while cursor < len(serialized) and serialized[cursor].isspace():
            cursor += 1
        if cursor == len(serialized):
            break
        if not serialized.startswith(MESSAGE_START, cursor):
            raise ValueError(f"expected message start at character {cursor}")
        header_start = cursor + len(MESSAGE_START)
        header_end = serialized.find(HEADER_END, header_start)
        if header_end < 0:
            raise ValueError("message header is missing header-end token")
        header_raw = serialized[header_start:header_end]
        metadata = None
        if METADATA in header_raw:
            if header_raw.count(METADATA) != 1:
                raise ValueError("header must contain at most one metadata token")
            before, metadata = header_raw.split(METADATA, 1)
            metadata = metadata.strip()
            if not metadata:
                raise ValueError("metadata value cannot be empty")
        else:
            before = header_raw
        speaker, recipient, _ = _parse_header(before)
        body_start = header_end + len(HEADER_END)
        next_token = None
        ending_at = -1
        for match in _TOKEN_RE.finditer(serialized, body_start):
            token = match.group()
            if token not in KNOWN_TOKENS:
                raise ValueError(f"unknown protocol token: {token}")
            if token in ENDINGS:
                next_token, ending_at = token, match.start()
                break
            if token == MESSAGE_START:
                raise ValueError("message is missing an ending token")
        if next_token is None:
            raise ValueError("message is missing an ending token")
        body = serialized[body_start:ending_at]
        segments = _body_segments(body)
        messages.append(Message(speaker, segments, recipient, metadata, next_token))
        cursor = ending_at + len(next_token)
    return messages


def serialize_message(message: Message) -> str:
    """Serialize one message using canonical header ordering."""
    if not isinstance(message, Message):
        raise TypeError("message must be a Message")
    header = message.speaker
    if message.recipient is not None:
        header += f" to={message.recipient}"
    if message.metadata is not None:
        if not message.metadata.strip() or any(token in message.metadata for token in KNOWN_TOKENS):
            raise ValueError("metadata must be non-empty plain text")
        header += METADATA + message.metadata.strip()
    body_parts: list[str] = []
    previous_kind = "text"
    previous_untrusted = False
    for segment in message.segments:
        if segment.untrusted != previous_untrusted:
            body_parts.append(UNTRUSTED_START if segment.untrusted else UNTRUSTED_END)
            previous_untrusted = segment.untrusted
        if segment.kind != previous_kind:
            if segment.kind == "text":
                raise ValueError("text segment cannot be resumed after a modality marker in v1")
            body_parts.append(MODALITY_TOKENS[segment.kind])
            previous_kind = segment.kind
        if _TOKEN_RE.search(segment.content):
            raise ValueError("segment content contains a reserved protocol token spelling")
        body_parts.append(segment.content)
    if previous_untrusted:
        body_parts.append(UNTRUSTED_END)
    body = "".join(body_parts)
    return MESSAGE_START + header + HEADER_END + body + message.ending


def serialize_conversation(messages: Iterable[Message]) -> str:
    """Serialize messages in order without adding implicit separators."""
    return "".join(serialize_message(message) for message in messages)


def parse_tool_arguments(message: Message) -> dict[str, Any]:
    """Decode JSON arguments from an assistant-to-tool handoff, without execution."""
    if message.speaker != "assistant" or message.recipient is None or message.ending != HANDOFF:
        raise ValueError("message is not an assistant tool handoff")
    if message.metadata != "json":
        raise ValueError("tool handoff must declare json metadata")
    if any(segment.kind != "text" for segment in message.segments):
        raise ValueError("tool arguments must be text JSON")
    raw = "".join(segment.content for segment in message.segments)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid tool argument JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ValueError("tool arguments must be a JSON object")
    return value
