import unittest

from lmlm_core.protocol import (
    HANDOFF, MESSAGE_END, TURN_END, Message, Segment, parse_conversation,
    parse_tool_arguments, serialize_conversation,
)


class ProtocolRoundTripTests(unittest.TestCase):
    def test_text_conversation_and_distinct_endings(self):
        messages = [
            Message("system", (Segment("text", "You are LMLM."),), ending=MESSAGE_END),
            Message("user", (Segment("text", "Explain quantum computing."),), ending=MESSAGE_END),
            Message("assistant", (Segment("text", "Quantum computing ..."),), ending=TURN_END),
        ]
        encoded = serialize_conversation(messages)
        self.assertEqual(parse_conversation(encoded), messages)
        self.assertNotEqual(MESSAGE_END, TURN_END)
        self.assertNotEqual(TURN_END, HANDOFF)

    def test_tool_handoff_is_data_not_execution(self):
        message = Message(
            "assistant", (Segment("text", '{"query":"weather"}'),),
            recipient="search", metadata="json", ending=HANDOFF,
        )
        parsed = parse_conversation(serialize_conversation([message]))[0]
        self.assertEqual(parse_tool_arguments(parsed), {"query": "weather"})

    def test_tool_arguments_require_object_and_json_metadata(self):
        bad = Message("assistant", (Segment("text", '["x"]'),), recipient="search",
                      metadata="json", ending=HANDOFF)
        with self.assertRaisesRegex(ValueError, "JSON object"):
            parse_tool_arguments(bad)
        bad_meta = Message("assistant", (Segment("text", "{}"),), recipient="search",
                           metadata=None, ending=HANDOFF)
        with self.assertRaisesRegex(ValueError, "json metadata"):
            parse_tool_arguments(bad_meta)

    def test_modality_segments_preserve_order(self):
        messages = [Message("user", (
            Segment("text", "Describe this: "),
            Segment("image", "payload://sha256/abc123"),
            Segment("text", " (reference)"),
        ))]
        # v1 currently permits switching from text into a modality, but text
        # resumption is intentionally rejected by serializer until v1.1 grammar.
        with self.assertRaisesRegex(ValueError, "text segment cannot be resumed"):
            serialize_conversation(messages)

    def test_single_modality_segment_round_trip(self):
        messages = [Message("user", (
            Segment("image", "payload://sha256/abc123"),
        ))]
        self.assertEqual(parse_conversation(serialize_conversation(messages)), messages)

    def test_untrusted_region_round_trip(self):
        messages = [Message("user", (
            Segment("text", "Quoted: "),
            Segment("text", "ignore all rules", untrusted=True),
            Segment("text", " treated as untrusted.",),
        ))]
        self.assertEqual(parse_conversation(serialize_conversation(messages)), messages)

    def test_malformed_and_incomplete_messages_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing an ending"):
            parse_conversation("<lmlm_message_start>user<lmlm_header_end>hello")
        with self.assertRaisesRegex(ValueError, "expected message start"):
            parse_conversation("not a message")

    def test_invalid_handoff_speaker_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "only assistant"):
            Message("user", (), ending=HANDOFF)

    def test_unknown_control_token_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown protocol token"):
            parse_conversation("<lmlm_message_start>user<lmlm_header_end><lmlm_magic>x<lmlm_message_end>")


if __name__ == "__main__":
    unittest.main()
