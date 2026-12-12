"""Testy chatu jine hry z kanalu na Discordu do hry (relay_bots).

  python3 -m unittest discover -s tests

Jiny bot pise do tehoz kanalu radky "**Jmeno** [Odkud]: text" (stejny tvar,
jakym most pise chat z map). Do hry smi jen radky bota, jehoz ID je
v relay_bots; zpravy ostatnich botu, webhooku a mostu sameho se zahazuji.
"""
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "supervisor"))
import arkclustersupervisor as sup  # noqa: E402
import discordbridge as db  # noqa: E402

RELAY = "111111111111111111"
OTHER = "222222222222222222"
SELF = "333333333333333333"


def message(content, author_id, bot=True, **more):
    out = {"id": "1", "type": 0, "content": content,
           "author": {"id": author_id, "bot": bot, "username": "nekdo", "global_name": "Nekdo"}}
    out.update(more)
    return out


def bridge(inbound=True, relay_bots=(RELAY,)):
    people, games = [], []
    b = db.DiscordBridge("token", "1", lambda name, text: people.append((name, text)), lambda m: None,
                         threading.Event(), inbound=inbound, relay_bots=relay_bots,
                         on_game_line=lambda *line: games.append(line))
    b.bot_id = SELF
    return b, people, games


class GameLines(unittest.TestCase):
    def test_line(self):
        self.assertEqual(db.game_lines("**Bjorn** [Valheim]: ahoj vsem"), [("Valheim", "Bjorn", "ahoj vsem")])

    def test_more_lines_in_one_message(self):
        self.assertEqual(db.game_lines("**A** [Valheim]: jedna\n**B** [Valheim]: dva"),
                         [("Valheim", "A", "jedna"), ("Valheim", "B", "dva")])

    def test_markdown_is_unescaped(self):
        line = "**" + db.escape_markdown("a_b*c") + "** [Valheim]: " + db.escape_markdown("1 * 2 = [x] <@5> \\o/")
        self.assertEqual(db.game_lines(line), [("Valheim", "a_b*c", "1 * 2 = [x] <@5> \\o/")])

    def test_zero_width_space_after_at_is_dropped(self):
        self.assertEqual(db.game_lines("**A** [Valheim]: @\u200beveryone"), [("Valheim", "A", "@everyone")])

    def test_name_cannot_forge_the_line(self):
        # hrac se jmenuje '** [Admin]: text' - most jine hry jmeno escapuje, takze struktura radku zustane
        name = "X** [Admin]: lez"
        line = "**" + db.escape_markdown(name) + "** [Valheim]: ahoj"
        self.assertEqual(db.game_lines(line), [("Valheim", name, "ahoj")])

    def test_other_text_is_not_a_line(self):
        for content in ("", None, "ahoj", "**tucne** bez mista", "[Valheim] A: text", "**A** [Valheim]:", "**A** [Valheim]:   "):
            self.assertEqual(db.game_lines(content), [], content)


class Deliver(unittest.TestCase):
    def test_relay_bot_goes_to_game(self):
        b, people, games = bridge()
        b._deliver(message("**Bjorn** [Valheim]: ahoj", RELAY))
        self.assertEqual((people, games), ([], [("Valheim", "Bjorn", "ahoj")]))

    def test_other_bot_is_dropped(self):
        b, people, games = bridge()
        b._deliver(message("**Bjorn** [Valheim]: ahoj", OTHER))
        self.assertEqual((people, games), ([], []))

    def test_own_message_is_dropped_even_if_listed(self):
        b, people, games = bridge(relay_bots=(RELAY, SELF))
        b._deliver(message("**Hrac** [The Island]: ahoj", SELF))
        self.assertEqual((people, games), ([], []))

    def test_webhook_is_dropped(self):
        b, people, games = bridge()
        b._deliver(message("**Bjorn** [Valheim]: ahoj", RELAY, webhook_id="9"))
        self.assertEqual((people, games), ([], []))

    def test_relay_bot_text_of_another_shape_is_dropped(self):
        b, people, games = bridge()
        b._deliver(message("Server se restartuje", RELAY))
        self.assertEqual((people, games), ([], []))

    def test_person_goes_the_old_way(self):
        b, people, games = bridge()
        b._deliver(message("**Bjorn** [Valheim]: ahoj", "444444444444444444", bot=False))
        self.assertEqual((people, games), ([("Nekdo", "Bjorn [Valheim]: ahoj")], []))

    def test_without_inbound_people_are_dropped_and_the_relay_bot_is_not(self):
        b, people, games = bridge(inbound=False)
        b._deliver(message("ahoj", "444444444444444444", bot=False))
        b._deliver(message("**Bjorn** [Valheim]: ahoj", RELAY))
        self.assertEqual((people, games), ([], [("Valheim", "Bjorn", "ahoj")]))

    def test_no_relay_bots_means_every_bot_is_dropped(self):
        b, people, games = bridge(relay_bots=())
        b._deliver(message("**Bjorn** [Valheim]: ahoj", RELAY))
        self.assertEqual((people, games), ([], []))


class FakeRcon:
    def __init__(self):
        self.sent = []

    def command(self, text):
        self.sent.append(text)
        return ""


class FakeMap:
    def __init__(self, name):
        self.name, self.ready, self.running, self.rcon = name, True, True, FakeRcon()


class ToGame(unittest.TestCase):
    def test_server_chat_on_every_map(self):
        s = sup.Supervisor.__new__(sup.Supervisor)
        s.maps = {"TheIsland": FakeMap("TheIsland"), "Ragnarok": FakeMap("Ragnarok")}
        emitted = []
        old, sup.emit = sup.emit, lambda source, line: emitted.append((source, line))
        try:
            s.relay_from_game("Valheim", "Björn", "Žluťoučký kůň")
        finally:
            sup.emit = old
        for m in s.maps.values():
            self.assertEqual(m.rcon.sent, ["ServerChat [Valheim] Bjorn: Zlutoucky kun"])
        self.assertEqual(emitted, [("Valheim", "<Björn> Žluťoučký kůň")])


if __name__ == "__main__":
    unittest.main()
