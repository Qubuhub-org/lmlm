# LMLM Conversation Protocol v1 — Executable Parser

This implementation provides a strict parser and serializer for the proposed
message grammar. It is a data-format layer only: it does not run tools, fetch
payloads, decode media, or authorize actions.

## Message shape

```text
<lmlm_message_start>{speaker}[ to={recipient}][<lmlm_metadata>{format}]
<lmlm_header_end>{body}{ending}
```

Endings remain distinct:

- `<lmlm_message_end>`: ends a message.
- `<lmlm_turn_end>`: completes the assistant turn.
- `<lmlm_handoff>`: yields control to a trusted runtime.

Modality markers are represented as typed `Segment` values. The segment
content is an opaque string reference or textual descriptor; binary media
must be transported separately. Untrusted regions are represented by the
`untrusted` flag and explicit boundary tokens.

## API

```python
from lmlm_core.protocol import (
    Message, Segment, parse_conversation, serialize_conversation,
    parse_tool_arguments,
)

messages = parse_conversation(serialized_text)
serialized = serialize_conversation(messages)
# Only validates/decodes JSON; never invokes the recipient tool.
arguments = parse_tool_arguments(messages[0])
```

Tool handoffs require an assistant speaker, a recipient, JSON metadata, and
an object-valued JSON body. The runtime must separately enforce tool
allowlists, authorization, schemas, resource limits, audit logging and policy.

## Current limitations

- This parser handles the textual protocol representation, not tokenizer
  special-token IDs or binary media transport.
- Modality content is an opaque textual reference; payload integrity,
  authorization and retrieval are outside this module.
- It does not execute tool calls.
- Nested untrusted regions are rejected.
- Text segments cannot resume after a modality marker in this v1 serializer.
  A future segment framing extension is needed for arbitrary interleaving.
