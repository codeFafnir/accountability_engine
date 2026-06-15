"""Tests for the Discord @mention RAG pipeline (Task 5)."""

import asyncio
import sys
import types
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.discord_client import DiscordSendResult


# ---------------------------------------------------------------------------
# Helpers: inject a stub `discord` module so bot.py can be imported without
# the real discord.py package being present in the test environment.
# ---------------------------------------------------------------------------

def _make_discord_stub():
    """Return a minimal discord module stub."""
    discord_mod = types.ModuleType("discord")
    discord_ext = types.ModuleType("discord.ext")
    commands_mod = types.ModuleType("discord.ext.commands")

    # Minimal stubs used by bot.py at import time
    discord_mod.Intents = MagicMock()
    discord_mod.Intents.default.return_value = MagicMock(message_content=True, guilds=True)
    discord_mod.Thread = type("Thread", (), {})  # concrete class for isinstance check
    discord_mod.Message = type("Message", (), {})
    discord_mod.PrivilegedIntentsRequired = Exception
    discord_mod.LoginFailure = Exception

    # commands.Bot base class — needs __init_subclass__ support
    class FakeBot:
        def __init__(self, **kwargs):
            pass

    commands_mod.Bot = FakeBot
    discord_mod.ext = discord_ext
    discord_ext.commands = commands_mod

    return discord_mod, discord_ext, commands_mod


def _inject_discord_stub():
    """Inject discord stub into sys.modules and return cleanup callable."""
    if "discord" in sys.modules:
        def cleanup():
            sys.modules.pop("app.discord.bot", None)
        return cleanup

    discord_mod, discord_ext, commands_mod = _make_discord_stub()
    sys.modules["discord"] = discord_mod
    sys.modules["discord.ext"] = discord_ext
    sys.modules["discord.ext.commands"] = commands_mod

    def _cleanup():
        for key in ("discord", "discord.ext", "discord.ext.commands"):
            sys.modules.pop(key, None)
        # Also remove bot module so it re-imports fresh in other tests
        for key in list(sys.modules.keys()):
            if "app.discord" in key:
                sys.modules.pop(key, None)

    return _cleanup


# ---------------------------------------------------------------------------
# Test 1: on_message with a bot mention enqueues process_discord_mention.delay
# ---------------------------------------------------------------------------

def test_mention_enqueues_task():
    cleanup = _inject_discord_stub()
    # Remove cached bot module so it reimports with stub
    sys.modules.pop("app.discord.bot", None)
    try:
        from app.discord.bot import AccountabilityBot

        # Build a fake message that mentions the bot
        message = MagicMock()
        message.author.bot = False
        message.content = "<@12345> what commitments were made?"
        message.channel.id = 111
        message.id = 999
        message.author.id = 888

        bot = AccountabilityBot.__new__(AccountabilityBot)
        bot.user = MagicMock(id=12345)

        # Make message.mentions contain the bot user
        message.mentions = [bot.user]

        with patch("app.discord.bot.process_discord_mention") as mock_task, \
             patch("app.discord.bot.settings") as mock_settings:
            mock_settings.discord_rag_enabled = True
            asyncio.run(bot.on_message(message))

        mock_task.delay.assert_called_once()
        call_kwargs = mock_task.delay.call_args[0][0]
        assert call_kwargs["text"] == "what commitments were made?"
    finally:
        cleanup()


# ---------------------------------------------------------------------------
# Test 2: A mention-triggered message does NOT fall through to process_discord_reply
# ---------------------------------------------------------------------------

def test_mention_does_not_trigger_thread_reply():
    cleanup = _inject_discord_stub()
    sys.modules.pop("app.discord.bot", None)
    try:
        from app.discord.bot import AccountabilityBot

        message = MagicMock()
        message.author.bot = False
        message.content = "<@12345> any question?"
        message.channel.id = 555
        message.id = 777
        message.author.id = 333

        bot = AccountabilityBot.__new__(AccountabilityBot)
        bot.user = MagicMock(id=12345)
        message.mentions = [bot.user]

        with patch("app.discord.bot.process_discord_mention") as mock_mention_task, \
             patch("app.discord.bot.process_discord_reply") as mock_reply_task, \
             patch("app.discord.bot.settings") as mock_settings:
            mock_settings.discord_rag_enabled = True
            asyncio.run(bot.on_message(message))

        mock_mention_task.delay.assert_called_once()
        mock_reply_task.delay.assert_not_called()
    finally:
        cleanup()


# ---------------------------------------------------------------------------
# Test 3: answer_question returns "nothing indexed" when context is empty
# ---------------------------------------------------------------------------

def test_answer_question_empty_context():
    from app.services.rag.answer import answer_question

    empty_pack = {
        "retrieved_transcript_lines": [],
        "retrieved_commitments": [],
        "token_estimate": 0,
        "use_case": "discord_qa",
    }

    with patch("app.services.rag.answer.retriever") as mock_retriever, \
         patch("app.services.rag.answer.generate_structured") as mock_generate:
        mock_retriever.build_context_pack.return_value = empty_pack
        result = answer_question("test query")

    assert result["answer"] == "I don't have anything indexed about that yet."
    mock_generate.assert_not_called()


# ---------------------------------------------------------------------------
# Test 4: answer_question with no API key returns a non-empty mock answer
# ---------------------------------------------------------------------------

def test_answer_question_mock_gemini_no_api_key():
    from app.services.rag.answer import answer_question

    non_empty_pack = {
        "retrieved_transcript_lines": [
            {"text": "chunk one", "speaker_label": "Alice", "segment_index": 0, "score": 0.9}
        ],
        "retrieved_commitments": [],
        "token_estimate": 10,
        "use_case": "discord_qa",
    }

    with patch("app.services.rag.answer.retriever") as mock_retriever, \
         patch("app.services.llm.gemini_client.settings") as mock_llm_settings, \
         patch("app.services.rag.answer.settings") as mock_answer_settings:
        mock_retriever.build_context_pack.return_value = non_empty_pack
        # Simulate no API key so gemini_client falls back to mock path
        mock_llm_settings.gemini_api_key = ""
        mock_llm_settings.discord_rag_max_reply_chars = 1800
        mock_answer_settings.discord_rag_max_reply_chars = 1800
        result = answer_question("any query")

    assert result["answer"] != ""
    assert isinstance(result["answer"], str)
    assert result["sources_used"] == 1


# ---------------------------------------------------------------------------
# Test 5: process_discord_mention calls post_channel_reply with correct args
# ---------------------------------------------------------------------------

def test_process_discord_mention_calls_post_reply():
    from app.workers.tasks import process_discord_mention

    fake_answer = {"answer": "Test answer", "citations": [], "sources_used": 1}
    fake_send_result = DiscordSendResult(
        ok=True,
        channel_id="111",
        message_id="msg1",
        thread_id=None,
        mock=False,
    )

    with patch("app.services.rag.answer.answer_question", return_value=fake_answer) as mock_answer, \
         patch("app.services.discord_client.post_channel_reply", return_value=fake_send_result) as mock_reply:
        result = process_discord_mention(
            {"channel_id": "111", "message_id": "999", "user_id": "888", "text": "any text"}
        )

    mock_reply.assert_called_once_with(
        channel_id="111",
        text="Test answer",
        reply_to_message_id="999",
        mention_user_id="888",
    )
    assert result["ok"] is True
    assert result["sources_used"] == 1


# ---------------------------------------------------------------------------
# Test 6: post_channel_reply returns mock result when no token is set
# ---------------------------------------------------------------------------

def test_post_channel_reply_mock_token():
    from app.services.discord_client import post_channel_reply

    with patch("app.services.discord_client.settings") as mock_settings, \
         patch("httpx.Client") as mock_http_client:
        mock_settings.discord_bot_token = ""
        result = post_channel_reply("111", "hello", "999", "888")

    assert result.mock is True
    assert result.ok is True
    mock_http_client.assert_not_called()


# ---------------------------------------------------------------------------
# Test 7: post_channel_reply truncates content to discord_rag_max_reply_chars
# ---------------------------------------------------------------------------

def test_post_channel_reply_truncates():
    from app.services.discord_client import post_channel_reply

    # prefix = "<@888> " = 7 chars; max_chars = 20; max_text = 13
    # content should be exactly 20 chars
    long_text = "x" * 100
    expected_length = 20  # 7 (prefix) + 13 (text)

    # Build a fake httpx response
    fake_response = MagicMock()
    fake_response.status_code = 200
    fake_response.json.return_value = {"id": "msg1"}
    fake_response.raise_for_status = MagicMock()

    fake_client_instance = MagicMock()
    fake_client_instance.__enter__ = MagicMock(return_value=fake_client_instance)
    fake_client_instance.__exit__ = MagicMock(return_value=False)
    fake_client_instance.post.return_value = fake_response

    with patch("app.services.discord_client.settings") as mock_settings, \
         patch("httpx.Client", return_value=fake_client_instance) as mock_http_class:
        mock_settings.discord_bot_token = "fake-token"
        mock_settings.discord_rag_max_reply_chars = 20
        result = post_channel_reply("111", long_text, None, "888")

    # Verify the POSTed content length
    posted_content = fake_client_instance.post.call_args.kwargs["json"]["content"]

    assert len(posted_content) == expected_length
    assert posted_content.startswith("<@888> ")
