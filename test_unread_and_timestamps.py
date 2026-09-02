"""Comprehensive tests for chat unread count and server timestamp logic in neo_server."""
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from google.cloud.firestore_v1 import Increment, SERVER_TIMESTAMP
from neo_server.chat import _serialize_message, _serialize_conversation, handle_chat
from neo_server.config import Settings


class TestChatUnreadAndTimestamps(unittest.TestCase):
    def setUp(self):
        self.settings = MagicMock(spec=Settings)
        self.settings.conversations_collection = "conversations"
        self.settings.messages_subcollection = "messages"
        self.settings.users_collection = "users"

    def test_scenario_1_normal_unread_message(self):
        """Scenario 1: Normal unread message
        1. User A sends a message to User B while User B is not viewing chat.
        2. User B's unreadCount increments atomically by 1.
        3. User B opens chat (loads messages).
        4. User B's unreadCount resets to 0."""
        mock_db = MagicMock()
        mock_conv_ref = MagicMock()
        mock_conv_ref.id = "chat-1"
        mock_msg_ref = MagicMock()

        mock_db.collection.return_value.document.return_value = mock_conv_ref
        mock_conv_ref.collection.return_value.document.return_value = mock_msg_ref
        mock_conv_ref.collection.return_value.order_by.return_value.stream.return_value = []

        with patch("neo_server.chat.db", return_value=mock_db), \
             patch("neo_server.chat._resolve_chat_id", return_value="chat-1"):

            # User A posts message
            send_body = {
                "request_type": "post",
                "data_type": "chat",
                "chatId": "chat-1",
                "sender": {"id": "user_a"},
                "receiver": {"id": "user_b"},
                "message": {"messageId": "m1", "text": "Hello"},
            }
            handle_chat(self.settings, send_body)

            # Check that unreadCount incremented for user_b and reset for sender user_a
            last_conv_set = mock_conv_ref.set.call_args_list[-1][0][0]
            self.assertEqual(last_conv_set["unreadCount"]["user_a"], 0)
            self.assertIsInstance(last_conv_set["unreadCount"]["user_b"], Increment)
            self.assertEqual(last_conv_set["unreadCount"]["user_b"].value, 1)

            # User B opens chat
            get_body = {
                "request_type": "get",
                "data_type": "chat",
                "chatId": "chat-1",
                "sender": {"id": "user_b"},
                "receiver": {"id": "user_a"},
            }
            handle_chat(self.settings, get_body)

            # Verify unreadCount was reset to 0 for user_b
            mock_conv_ref.set.assert_called_with({"unreadCount": {"user_b": 0}}, merge=True)

    def test_scenario_2_multiple_messages(self):
        """Scenario 2: Multiple messages
        User A sends 3 messages. Each message atomically calls Increment(1) on user_b's unreadCount.
        When User B opens the chat, unreadCount becomes 0."""
        mock_db = MagicMock()
        mock_conv_ref = MagicMock()
        mock_conv_ref.id = "chat-1"
        mock_msg_ref = MagicMock()

        mock_db.collection.return_value.document.return_value = mock_conv_ref
        mock_conv_ref.collection.return_value.document.return_value = mock_msg_ref
        mock_conv_ref.collection.return_value.order_by.return_value.stream.return_value = []

        with patch("neo_server.chat.db", return_value=mock_db), \
             patch("neo_server.chat._resolve_chat_id", return_value="chat-1"):

            for i in range(3):
                send_body = {
                    "request_type": "post",
                    "data_type": "chat",
                    "chatId": "chat-1",
                    "sender": {"id": "user_a"},
                    "receiver": {"id": "user_b"},
                    "message": {"messageId": f"m{i}", "text": f"Msg {i}"},
                }
                handle_chat(self.settings, send_body)

                last_conv_set = mock_conv_ref.set.call_args_list[-1][0][0]
                self.assertIsInstance(last_conv_set["unreadCount"]["user_b"], Increment)
                self.assertEqual(last_conv_set["unreadCount"]["user_b"].value, 1)

            # User B opens chat
            get_body = {
                "request_type": "get",
                "data_type": "chat",
                "chatId": "chat-1",
                "sender": {"id": "user_b"},
                "receiver": {"id": "user_a"},
            }
            handle_chat(self.settings, get_body)
            mock_conv_ref.set.assert_called_with({"unreadCount": {"user_b": 0}}, merge=True)

    def test_scenario_3_different_device_times(self):
        """Scenario 3: Different device times
        Device A sends message with device clock 10:00 (1700000000000).
        Device B sends message with device clock 11:30 (1700054000000).
        Firestore assigns authoritative server timestamps.
        _serialize_message synchronizes inner message.createdAt with server timestamp."""
        # Server timestamps assigned by Firestore
        server_ts_a = datetime.fromtimestamp(1700001000, tz=timezone.utc)
        server_ts_b = datetime.fromtimestamp(1700002000, tz=timezone.utc)

        msg_a_stored = {
            "messageId": "msg-a",
            "senderId": "user_a",
            "receiverId": "user_b",
            "timestamp": server_ts_a,
            "message": {
                "author": {"id": "user_a"},
                "createdAt": 1700000000000,  # Device A clock 10:00
                "id": "msg-a",
                "text": "From A",
            },
        }

        msg_b_stored = {
            "messageId": "msg-b",
            "senderId": "user_b",
            "receiverId": "user_a",
            "timestamp": server_ts_b,
            "message": {
                "author": {"id": "user_b"},
                "createdAt": 1700054000000,  # Device B clock 11:30 (huge skew!)
                "id": "msg-b",
                "text": "From B",
            },
        }

        serialized_a = _serialize_message(msg_a_stored)
        serialized_b = _serialize_message(msg_b_stored)

        # Both messages have their createdAt aligned with the server timestamps
        self.assertEqual(serialized_a["message"]["createdAt"], int(server_ts_a.timestamp() * 1000))
        self.assertEqual(serialized_b["message"]["createdAt"], int(server_ts_b.timestamp() * 1000))

        # Server timestamp order is preserved regardless of device clock
        self.assertTrue(serialized_b["message"]["createdAt"] > serialized_a["message"]["createdAt"])

    def test_scenario_4_rapid_messages_atomic_increments(self):
        """Scenario 4: Rapid messages
        Rapid messages utilize Firestore Increment(1) to avoid read-modify-write race conditions."""
        mock_db = MagicMock()
        mock_conv_ref = MagicMock()
        mock_conv_ref.id = "chat-rapid"
        mock_msg_ref = MagicMock()

        mock_db.collection.return_value.document.return_value = mock_conv_ref
        mock_conv_ref.collection.return_value.document.return_value = mock_msg_ref

        with patch("neo_server.chat.db", return_value=mock_db), \
             patch("neo_server.chat._resolve_chat_id", return_value="chat-rapid"):

            # Send 5 rapid messages
            for i in range(5):
                send_body = {
                    "request_type": "post",
                    "data_type": "chat",
                    "chatId": "chat-rapid",
                    "sender": {"id": "user_a"},
                    "receiver": {"id": "user_b"},
                    "message": {"messageId": f"rapid-{i}", "text": f"Quick {i}"},
                }
                handle_chat(self.settings, send_body)

            # Each call must have used atomic Increment(1)
            calls = mock_conv_ref.set.call_args_list
            self.assertEqual(len(calls), 5)
            for call in calls:
                data = call[0][0]
                self.assertIsInstance(data["unreadCount"]["user_b"], Increment)
                self.assertEqual(data["unreadCount"]["user_b"].value, 1)
                self.assertEqual(data["lastMessageTimestamp"], SERVER_TIMESTAMP)

    def test_scenario_5_reopen_chat(self):
        """Scenario 5: Reopen chat
        1. Receive unread message -> unreadCount for receiver incremented.
        2. Open chat -> unreadCount for receiver reset to 0.
        3. Close chat.
        4. Receive another message -> unreadCount for receiver incremented to 1 again."""
        mock_db = MagicMock()
        mock_conv_ref = MagicMock()
        mock_conv_ref.id = "chat-reopen"
        mock_msg_ref = MagicMock()

        mock_db.collection.return_value.document.return_value = mock_conv_ref
        mock_conv_ref.collection.return_value.document.return_value = mock_msg_ref
        mock_conv_ref.collection.return_value.order_by.return_value.stream.return_value = []

        with patch("neo_server.chat.db", return_value=mock_db), \
             patch("neo_server.chat._resolve_chat_id", return_value="chat-reopen"):

            # 1. Message 1 arrives
            handle_chat(self.settings, {
                "request_type": "post",
                "data_type": "chat",
                "chatId": "chat-reopen",
                "sender": {"id": "user_a"},
                "receiver": {"id": "user_b"},
                "message": {"messageId": "m1", "text": "First msg"},
            })
            first_set = mock_conv_ref.set.call_args_list[-1][0][0]
            self.assertIsInstance(first_set["unreadCount"]["user_b"], Increment)

            # 2. User B opens chat -> reset to 0
            handle_chat(self.settings, {
                "request_type": "get",
                "data_type": "chat",
                "chatId": "chat-reopen",
                "sender": {"id": "user_b"},
                "receiver": {"id": "user_a"},
            })
            mock_conv_ref.set.assert_called_with({"unreadCount": {"user_b": 0}}, merge=True)

            # 3. User B closes chat (no backend action needed)
            # 4. Message 2 arrives
            handle_chat(self.settings, {
                "request_type": "post",
                "data_type": "chat",
                "chatId": "chat-reopen",
                "sender": {"id": "user_a"},
                "receiver": {"id": "user_b"},
                "message": {"messageId": "m2", "text": "Second msg after close"},
            })
            second_set = mock_conv_ref.set.call_args_list[-1][0][0]
            self.assertIsInstance(second_set["unreadCount"]["user_b"], Increment)
            self.assertEqual(second_set["unreadCount"]["user_b"].value, 1)


if __name__ == "__main__":
    unittest.main()
