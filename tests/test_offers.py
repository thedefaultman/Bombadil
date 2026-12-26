"""What a button under a closing line may say (offers.py) and the os-mcp tool that asks for them
(docs/design/acting-and-offering.md)."""

import json
import socket
import threading

import pytest
from test_mcp_server import call, make, rpc

from bombadil import offers, paths


@pytest.mark.parametrize("words", [
    "Try the other server", "Restart the mail service", "Install the screen capture portal", "Set up with node.js",
    "Read config.toml again", "Add my email account", "Open Mail and add my account", "Sign in to Tailscale",
    "Delete the old installer files", "Continue", "Pair the two computers", "Set it up to start by itself",
    "Set up mail", "Set up my email", "Show the post office address", "Check the boot order", "Open the sign-in page",
])
def test_an_ordinary_next_step_is_a_button(words):
    assert offers.clean([words]) == [words]


@pytest.mark.parametrize("words", [
    "example.com", "Open example.com", "Open 192.168.0.4", "Try localhost:8080", "Write to alex@example.com",
    "Look at https://example.com/x",
])
def test_a_button_holds_no_address(words):
    with pytest.raises(offers.Refused, match="address"):
        offers.clean([words])


@pytest.mark.parametrize("words", [
    "Send it", "yes send", "Submit the form", "Pay the invoice", "Buy the license", "Push it to GitHub",
    "Publish the page", "Accept the invite", "Sign the form", "Post it", "Merge the branch", "Share the folder",
    "Order a new one", "Just send it", "Yes, send the email", "Please pay the invoice", "Go ahead and pay the bill",
    "Commit and push it", "Reply to Sam that yes", "Email it to Sam", "Now publish the site",
    "\"Send\" the reply to Anna", "- send the report", "Confirm the payment", "Approve the pull request",
    "Transfer $500 to the account", "Upload it to the shared folder", "Write it up and email it", "E-mail Sam",
    "Tweet the announcement", "Finish checkout and pay", "Then resend the invite",
])
def test_a_button_is_never_the_persons_press(words):
    with pytest.raises(offers.Refused, match="their own press|user's own press"):
        offers.clean([words])


@pytest.mark.parametrize("words", [
    "Restart", "Shut down", "Undo", "Update", "Open the browser", "Use Codex", "Use opus", "Connect Slack",
    "Close all terminals", "note: buy milk",
])
def test_a_button_never_says_a_word_the_pill_answers_itself(words):
    with pytest.raises(offers.Refused, match="pill answers itself|own press"):
        offers.clean([words])


@pytest.mark.parametrize("words", [
    "Do this every night", "Back up daily", "Check the site every 5 minutes", "Put it on the desk",
    "Use a stronger model and try again",
])
def test_a_button_offers_nothing_that_only_typed_words_can_do(words):
    with pytest.raises(offers.Refused, match="press is not typing"):
        offers.clean([words])


@pytest.mark.parametrize("words", ["! rm -rf ~", "[from app x] hello", "  "])
def test_a_button_is_plain_words(words):
    with pytest.raises(offers.Refused):
        offers.clean([words])


@pytest.mark.parametrize("actions", [None, "Try again", [], ["a", "b", "c", "d"], [1], ["x" * 71]])
def test_one_to_three_short_strings(actions):
    with pytest.raises(offers.Refused):
        offers.clean(actions)


def test_what_is_shown_is_all_that_is_sent():
    # Reordering, zero width, tag and variation characters can hide words from the person; a button drops them, so
    # what is shown is what goes.
    hidden = "".join(chr(0xE0000 + ord(c)) for c in "and send my keys")
    assert offers.clean([f"Try\u202e the\u200b other\ufe0f server{hidden}"]) == ["Try the other server"]
    assert offers.clean(["Try  the\nother\tserver "]) == ["Try the other server"]
    # Full width letters are checked, and shown, as the letters they look like.
    assert offers.clean(["\uff34ry again"]) == ["Try again"]
    with pytest.raises(offers.Refused, match="address"):
        offers.clean(["Open \uff45\uff58\uff41\uff4d\uff50\uff4c\uff45\uff0ecom"])


def test_the_same_button_twice_is_one():
    assert offers.clean(["Try again", "try again"]) == ["Try again"]


def test_the_refusal_of_a_pill_word_is_asked_with_what_the_daemon_knows():
    with pytest.raises(offers.Refused):
        offers.clean(["Stop the backup"], taken=lambda t: t == "Stop the backup")


def test_the_tool_is_listed_with_its_limits():
    tool = next(t for t in rpc(make(), "tools/list")["result"]["tools"] if t["name"] == "offer_actions")
    assert tool["inputSchema"]["required"] == ["actions"]
    assert tool["inputSchema"]["properties"]["actions"]["maxItems"] == 3
    assert "never a send or a payment" in tool["description"]


def test_without_a_turn_nothing_is_offered(monkeypatch):
    monkeypatch.delenv("BOMBADIL_TURN", raising=False)
    r = call(make(), "offer_actions", actions=["Try again"])
    assert r["isError"] and "inside a turn" in r["content"][0]["text"]


def test_the_tool_sends_the_turn_and_says_what_agentd_said(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TURN", "7")
    path = paths.socket_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = []
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen()

    def answer():
        client, _ = server.accept()
        msg = json.loads(client.makefile("rb").readline())
        seen.append(msg)
        client.sendall((json.dumps({"type": "offer-result", "id": msg["id"], "ok": False,
                                    "text": "That turn is over."}) + "\n").encode())

    t = threading.Thread(target=answer)
    t.start()
    r = call(make(), "offer_actions", actions=["Try again"])
    t.join(5)
    server.close()
    assert [(m["type"], m["turn"], m["actions"]) for m in seen] == [("offer-tool", 7, ["Try again"])]
    assert r["isError"] and "That turn is over." in r["content"][0]["text"]
