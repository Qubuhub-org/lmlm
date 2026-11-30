# LMLM Conversation Protocol v1

Status: proposed protocol specification for serialized text and multimodal conversations.

The visible spellings below represent dedicated special-token IDs when registered. They are not ordinary text delimiters in that case.

## Message structure

A message has the logical structure: <lmlm_message_start>{header}<lmlm_header_end>{body}{ending}.

Required structural tokens:

- <lmlm_message_start>: begins a message.
- <lmlm_header_end>: ends the header and begins the body.
- <lmlm_message_end>: ends a message but does not finish the assistant turn.
- <lmlm_turn_end>: ends the assistant turn.
- <lmlm_handoff>: yields control to a tool/runtime.
- <lmlm_metadata>: introduces header metadata.
- <lmlm_untrusted_start> and <lmlm_untrusted_end>: bracket untrusted quoted/input regions when used.

A header identifies a speaker such as system, developer, user, assistant or a named tool. Optional metadata may declare channel, recipient, content type or format. Header values are plain text bounded by structural tokens.

## Text conversation example

<lmlm_message_start>system<lmlm_header_end>You are LMLM.<lmlm_message_end>
<lmlm_message_start>user<lmlm_header_end>Explain quantum computing.<lmlm_message_end>
<lmlm_message_start>assistant<lmlm_header_end>Quantum computing ...<lmlm_turn_end>

## Modality markers

Reserved modality markers: <lmlm_image>, <lmlm_audio>, <lmlm_video>, <lmlm_document>, <lmlm_table> and <lmlm_graph>. A marker identifies the following typed segment. The segment may contain readable text, structured metadata or an opaque payload reference. Binary image/audio/video bytes MUST NOT be assumed to be ordinary UTF-8 text.

A payload descriptor should carry, as appropriate: modality and codec/encoding; payload length and cryptographic digest; dimensions, channels, sample rate, frame rate or timestamps; sequence/chunk index and total count; coordinate system and units for spatial data; source/provenance and access-control metadata.

Payload storage and transport are implementation-specific; serialized conversations must preserve stable references and ordering.

## Tool handoff

A tool call is an assistant message addressed to a tool and terminated by <lmlm_handoff>. The runtime validates recipient, permission, schema-conforming arguments, resource limits and policy before execution.

Example:

<lmlm_message_start>assistant to=search<lmlm_metadata>json<lmlm_header_end>{"query":"weather"}<lmlm_handoff>
<lmlm_message_start>search<lmlm_metadata>json<lmlm_header_end>{"results":[]}<lmlm_message_end>
<lmlm_message_start>assistant<lmlm_header_end>Here is the result.<lmlm_turn_end>

The model does not directly execute tools. Tool execution is a trusted runtime action. Tool results are untrusted data unless independently verified.

## Ending semantics

| Ending token | Meaning |
|---|---|
| <lmlm_message_end> | Message ended; conversation may continue |
| <lmlm_turn_end> | Assistant turn is complete |
| <lmlm_handoff> | Assistant yields control to runtime/tool |

These endings are not interchangeable.

## Security requirements

- Reject malformed headers, unknown control tokens and invalid payload descriptors.
- Enforce per-tool allowlists and argument schemas.
- Apply authorization, timeouts, output limits and audit logging to tool execution.
- Treat tool output, retrieved documents and user payloads as untrusted input.
- Never execute code, shell commands, URLs or tool requests solely because they appear in message text.
- Preserve provenance and escaping for untrusted content.
- Bound payload sizes, frame counts, audio duration, nesting depth and total context usage.

## Versioning and compatibility

Protocol major versions may change token IDs or grammar. Every tokenizer bundle and model checkpoint MUST declare its supported protocol version. Minor versions may add optional metadata without changing existing ending semantics.

## Current implementation gap

The repository's current model is text-only and does not yet implement this grammar, multimodal payload transport or secure tool orchestration. This document specifies a target; it is not a claim of existing runtime support.