"""The tests the guide's "Testing a screen" page shows, on the screens of its sample.

Written as an app's test suite: through ``nv`` and ``nuiitivet.testing``, the
test functions not annotated. The second part checks what the page's
sentences and the harness's messages claim.
"""

from __future__ import annotations

import pytest

import nuiitivet.material as nv
from nuiitivet.testing import StaleNodeError, TargetNotFoundError
from samples.testing.screens import InboxScreen, Mailbox, Message, MessageScreen

# --- The page's round ----------------------------------------------------------


def test_a_reply_is_sent(nuiitivet_app):
    mailbox = Mailbox([Message("Lunch on Friday?"), Message("Welcome")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))

    app.click(key="message-0")
    app.type("See you there", key="reply")
    app.click(key="send")

    assert app.get(key="status").text == "Reply sent"

    assert isinstance(app.current_screen, MessageScreen)
    assert len(app.route_stack) == 2


class FolderScreen(nv.ComposableWidget):
    """A folder shown in the tabs of the page's nested-navigator case."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name

    def build(self) -> nv.Widget:
        return nv.Text(self.name)


class FoldersScreen(nv.ComposableWidget):
    """A screen with a navigator of its own, for the folders."""

    def build(self) -> nv.Widget:
        tabs = nv.Navigator(FolderScreen("Inbox"), key="tabs")
        return nv.Column(
            children=[
                nv.Button("Sent", on_click=lambda: tabs.push(FolderScreen("Sent")), key="open-sent"),
                tabs,
            ]
        )


def test_a_folder_opens_in_the_tabs(nuiitivet_app):
    app = nuiitivet_app(FoldersScreen(), size=(480, 360))

    app.click(key="open-sent")

    tabs = app.get(key="tabs").widget  # the nested Navigator
    assert len(tabs.stack) == 2
    assert len(app.route_stack) == 1


# --- What the page's sentences and the harness's messages claim ---------------


def test_navigator_of_the_nested_navigator_is_not_the_nested_one(nuiitivet_app):
    app = nuiitivet_app(FoldersScreen(), size=(480, 360))
    tabs = app.get(key="tabs").widget
    assert nv.Navigator.of(tabs) is not tabs


def test_the_reply_lands_in_the_model(nuiitivet_app):
    mailbox = Mailbox([Message("Lunch on Friday?")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))

    app.click(key="message-0")
    app.type("See you there", key="reply")
    app.click(key="send")

    assert mailbox.replies.value == ["Re: Lunch on Friday?: See you there"]


def test_a_node_held_across_an_action_raises_once_the_text_changed(nuiitivet_app):
    mailbox = Mailbox([Message("Lunch on Friday?")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))
    app.click(key="message-0")
    app.type("See you there", key="reply")

    status = app.get(key="status")
    app.click(key="send")

    with pytest.raises(StaleNodeError, match="now shows 'Reply sent'.*click\\(key='send'\\)"):
        status.text


def test_a_click_on_a_label_two_widgets_carry_raises(nuiitivet_app):
    mailbox = Mailbox([Message("Welcome"), Message("Welcome")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))

    with pytest.raises(TargetNotFoundError, match="label='Welcome' matched 2 widgets"):
        app.click(label="Welcome")
    assert isinstance(app.current_screen, InboxScreen)


def test_a_verb_given_a_key_and_a_label_raises(nuiitivet_app):
    mailbox = Mailbox([Message("Welcome")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))

    with pytest.raises(TypeError, match="not both"):
        app.click(key="message-0", label="Welcome")


def test_a_label_query_returns_the_buttons_text(nuiitivet_app):
    mailbox = Mailbox([Message("Welcome")])
    app = nuiitivet_app(InboxScreen(mailbox), size=(480, 360))

    assert isinstance(app.get(label="Welcome").widget, nv.Text)
    assert isinstance(app.get(key="message-0").widget, nv.Button)
