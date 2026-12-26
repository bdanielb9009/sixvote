import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from sixvote import decide, find_private, is_quoted, normalise, prepare, votes_needed
from sixvote.__main__ import main
from sixvote.models import Model, check, read_json, read_text


class Normalise(unittest.TestCase):
    def test_same_meaning_same_text(self):
        for group in (
            ["2pm", "2:00 PM", "2 p.m.", "14:00"],
            ["2 hours", "120 min", "2h"],
            ["12am", "midnight", "0:00"],
            ["12pm", "noon"],
            ["yes", True],
            ["5.0", 5],
            ["1,280 m", "1280m"],
            ["3 May", "3 may"],
        ):
            self.assertEqual(len({normalise(v) for v in group}), 1, group)

    def test_big_numbers(self):
        self.assertEqual({normalise(v) for v in ("1,234,567", 1234567, "1234567.0")}, {"1234567"})

    def test_yes_and_no(self):
        self.assertEqual(
            [normalise(v) for v in ("Yes", True, "FALSE", "no")], ["yes", "yes", "no", "no"]
        )

    def test_unknown_is_not_an_answer(self):
        for value in (None, "", "Unknown", "not sure", "N/A"):
            self.assertIsNone(normalise(value))

    def test_different_stays_different(self):
        self.assertNotEqual(normalise("3pm"), normalise("3am"))
        self.assertNotEqual(normalise("2 hours"), normalise("2"))


class Decide(unittest.TestCase):
    def test_majority_wins(self):
        v = decide({"a": {"x": "2pm"}, "b": {"x": "14:00"}, "c": {"x": "3pm"}}, ["x"])
        self.assertEqual(v.answer, {"x": "14:00"})

    def test_pass_marks(self):
        for asked, agree, votes in (
            (5, 60, 3),
            (3, 66, 2),
            (5, 66, 4),
            (6, 66, 4),
            (10, 66, 7),
            (10, 60, 6),
            (10, 70, 7),
            (3, 60, 2),
            (2, 60, 2),
            (10, 50, 6),
            (7, 70, 5),
            (4, 100, 4),
        ):
            self.assertEqual(votes_needed(asked, agree), votes, (asked, agree))
        self.assertRaises(ValueError, votes_needed, 5, 0)
        six = {str(i): {"x": "yes" if i < 6 else "no"} for i in range(10)}
        self.assertTrue(decide(six, ["x"], agree=60).sure)
        self.assertFalse(decide(six, ["x"], agree=70).sure)

    def test_split_gives_no_answer(self):
        v = decide({"a": {"x": 1}, "b": {"x": 2}}, ["x"])
        self.assertFalse(v.sure)
        self.assertIsNone(v.answer)

    def test_silence_makes_it_harder(self):
        v = decide({"a": {"x": 1}, "b": {"x": 1}, "c": None, "d": {"x": "unknown"}}, ["x"])
        self.assertFalse(v.sure)

    def test_one_unsure_field_blocks_the_answer(self):
        v = decide({"a": {"x": 1, "y": 1}, "b": {"x": 1, "y": 2}}, ["x", "y"])
        self.assertTrue(v.fields["x"].agreed)
        self.assertIsNone(v.answer)

    def test_strict_field_needs_everyone(self):
        answers = {"a": {"x": 1}, "b": {"x": 1}, "c": {"x": 2}}
        self.assertTrue(decide(answers, ["x"]).sure)
        self.assertFalse(decide(answers, ["x"], strict=["x"]).sure)
        self.assertRaises(ValueError, decide, answers, ["x"], strict=["typo"])

    def test_bad_settings_are_refused(self):
        two = {"a": {"x": 1}, "b": {"x": 1}}
        for call in (
            lambda: decide({"a": {"x": 1}}, ["x"]),
            lambda: decide(two, []),
            lambda: decide(two, ["x"], needed=1),
            lambda: decide(two, ["x"], needed=3),
        ):
            self.assertRaises(ValueError, call)


class FakeService(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body["model"] == "broken":
            self.send_error(500)
            return
        FakeService.effort = body.get("reasoning_effort")
        text = 'Sure! ```json\n{{"limit": "{}"}}\n```'.format(body["model"])
        out = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


class Service(unittest.TestCase):
    def test_real_calls_and_one_failure(self):
        server = HTTPServer(("127.0.0.1", 0), FakeService)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        models = [Model("a", "2 hours", url), Model("b", "120 min", url), Model("c", "broken", url)]
        v = check("How long?", ["limit"], models)
        server.shutdown()
        server.server_close()
        self.assertEqual(v.answer, {"limit": "120 min"})
        self.assertIn("c", v.errors)

    def test_effort_is_sent_only_when_set(self):
        server = HTTPServer(("127.0.0.1", 0), FakeService)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        for effort in ("high", None):
            Model("a", "x", url, effort=effort).ask("?")
            self.assertEqual(FakeService.effort, effort)
        server.shutdown()
        server.server_close()

    def test_reply_in_parts(self):
        parts = [
            {"type": "thinking", "thinking": [{"type": "text", "text": '{"x": 1}'}]},
            {"type": "text", "text": '{"x": 2}'},
        ]
        self.assertEqual(read_json(read_text(parts)), {"x": 2})
        self.assertRaises(ValueError, read_json, read_text(None))

    def test_reply_without_json(self):
        self.assertRaises(ValueError, read_json, "I think two hours")

    def test_demo_runs(self):
        self.assertEqual(main(["demo"]), 0)


class Fake(Model):
    """A model with a fixed reply, so tests need no network."""

    replies: dict = {}

    def ask(self, text, image=None):
        Fake.last_prompt = text
        return Fake.replies[self.name]


def said(value, quote, source=1):
    return {"limit": {"value": value, "source": source, "quote": quote}}


class Changing(Model):
    """Gives its second answer once it has seen the cross-review."""

    def ask(self, text, image=None):
        first, second = self.model.split("|")
        later = "names hidden" in text
        return {"x": second if later else first, "reason": "second" if later else "first"}


class CrossReview(unittest.TestCase):
    models = [Changing("a", "1|1", ""), Changing("b", "2|1", ""), Changing("c", "3|unknown", "")]

    def test_second_vote(self):
        v = check("?", ["x"], self.models, cross_review=True)
        self.assertEqual(v.answer, {"x": "1"})
        self.assertEqual(len(v.fields["x"].first_votes), 3)
        self.assertEqual(v.reasons["b"], "second")

    def test_off_by_default_and_never_for_strict(self):
        self.assertIsNone(check("?", ["x"], self.models).answer)
        self.assertIsNone(check("?", ["x"], self.models, cross_review=True, strict=["x"]).answer)


class Choosing(Model):
    seen: list = []

    def ask(self, text, image=None):
        Choosing.seen.append([line[2:] for line in text.splitlines() if line.startswith("- ")])
        return {"choice": self.model, "reason": "because"}


class Council(unittest.TestCase):
    def test_options(self):
        Choosing.seen = []
        models = [Choosing(n, m, n) for n, m in (("a", "Wait"), ("b", "wait"), ("c", "Maybe"))]
        v = check("?", [], models, options=["go", "Wait", "stop"])
        self.assertEqual(v.answer, {"choice": "wait"})
        self.assertEqual(v.fields["choice"].no_answer, ["c"])
        self.assertEqual(sorted(o[0] for o in Choosing.seen), ["Wait", "go", "stop"])
        self.assertEqual(v.reasons["a"], "because")
        self.assertRaises(ValueError, check, "?", [], models, options=["Go", "go"])

    def test_same_company_warning(self):
        same = [Choosing(n, "go", service="openai") for n in "ab"]
        self.assertTrue(check("?", ["choice"], same).warnings)
        mixed = [Choosing("a", "go", service="openai"), Choosing("b", "go", service="xai")]
        self.assertFalse(check("?", ["choice"], mixed).warnings)

    def test_services(self):
        m = Model("a", "x", service="deepseek")
        self.assertEqual(
            (m.base_url, m.key_env), ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY")
        )
        self.assertRaises(ValueError, Model, "a", "x", service="typo")
        self.assertEqual(Model("a", "maker/x", service="openrouter").company, "maker")

    def test_private_details(self):
        for text in (
            "write to a.b@example.com",
            "10.0.0.12",
            "sk-abcdefghij0123456789",
            "4242 4242 4242 4242",
        ):
            self.assertEqual(len(find_private([text])), 1, text)
        self.assertEqual(find_private(["Open 9 am to 5 pm, call 1300 000 111, version 1.2.3"]), [])

    def test_thinking_is_ignored(self):
        self.assertEqual(read_json('<think>{"x": 1}</think> {oops} {"x": 2}'), {"x": 2})


class Sources(unittest.TestCase):
    page = "The  limit is 2 hours\n here."
    models = [Fake(n, "", "") for n in "ab"]
    judge = Fake("j", "", "")

    def test_tidy_and_drop_copies(self):
        self.assertEqual(
            prepare([self.page, "the LIMIT is 2 hours here.", " "]), ["The limit is 2 hours here."]
        )

    def test_quotes(self):
        text = prepare([self.page])
        self.assertTrue(is_quoted("limit is  2 HOURS", 1, text))
        for quote, number in (
            ("3 hours", 1),
            ("2 hours", 2),
            ("2 hours", None),
            ("", 1),
            (None, 1),
        ):
            self.assertFalse(is_quoted(quote, number, text))

    def test_made_up_quote_loses_its_vote(self):
        Fake.replies = {"a": said("2h", "2 hours"), "b": said("2h", "two whole hours")}
        v = check("?", ["limit"], self.models, sources=[self.page])
        self.assertFalse(v.sure)
        self.assertEqual(v.fields["limit"].no_answer, ["b"])

    def test_judge_settles_a_split(self):
        Fake.replies = {
            "a": said("2h", "2 hours"),
            "b": said("1h", "Limit is"),
            "j": said("120 min", "2 hours"),
        }
        v = check("?", ["limit"], self.models, sources=[self.page], judge=self.judge)
        self.assertEqual(v.answer, {"limit": "120 min"})
        self.assertFalse(v.sure)
        self.assertNotIn('"a"', Fake.last_prompt)

    def test_judge_limits(self):
        base = {"a": said("2h", "2 hours"), "b": said("1h", "Limit is")}
        for reply, strict in (
            (said("9h", "2 hours"), ()),
            (said("2h", "invented"), ()),
            (said("2h", "2 hours"), ("limit",)),
        ):
            Fake.replies = {**base, "j": reply}
            v = check(
                "?", ["limit"], self.models, sources=[self.page], judge=self.judge, strict=strict
            )
            self.assertIsNone(v.answer)
        self.assertRaises(ValueError, check, "?", ["limit"], self.models, judge=self.judge)


class CouncilReview(unittest.TestCase):
    """Problems that a review by several AI models found. Each one stays fixed."""

    def test_different_values_never_become_the_same(self):
        for a, b in (
            (1000000000001, 1000000000002),
            ("1234567.1 min", "1234567.2 min"),
            ("2 m", "2 minutes"),
            ("1 mW", "1 MW"),
            (["Ann", "Bob"], ["Bob", "Ann"]),
        ):
            self.assertNotEqual(normalise(a), normalise(b), (a, b))
        self.assertEqual(normalise("5.00"), normalise(5))
        self.assertEqual(normalise("1.5 hours"), "90 min")

    def test_quote_must_match_whole_words_and_numbers(self):
        for quote, source, found in (
            ("2 hours", "The limit is 12 hours.", False),
            ("2 hours", "The limit is 1.2 hours.", False),
            ("able to enter", "You are unable to enter.", False),
            ("limit is 12", "The limit is 12.5 hours.", False),
            ("12 hours", "The limit is 12 hours.", True),
            ("доступно", "недоступно", False),
            ("5 degrees", "Store at -5 degrees.", False),
            ("12 days", "Allow 10-12 days.", True),
            ("opened in 1932", "It opened in 1932.", True),
        ):
            self.assertEqual(is_quoted(quote, 1, [source]), found, (quote, source))

    def test_a_badly_copied_key_is_never_shown(self):
        os.environ["SIXVOTE_TEST_KEY"] = "secret\nvalue"
        self.addCleanup(os.environ.pop, "SIXVOTE_TEST_KEY")
        with self.assertRaises(RuntimeError) as caught:
            Model("a", "x", "http://127.0.0.1:9", "SIXVOTE_TEST_KEY").ask("hi")
        self.assertNotIn("secret", str(caught.exception))

    def test_a_redirect_is_not_followed(self):
        seen = []

        class Moved(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def do_GET(self):
                seen.append(self.path)
                self.send_error(404)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Moved)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with self.assertRaises(RuntimeError):
            Model("a", "x", f"http://127.0.0.1:{server.server_port}").ask("hi")
        server.shutdown()
        server.server_close()
        self.assertEqual(seen, [])

    def test_bad_settings_stop_before_anything_is_sent(self):
        class Paid(Model):
            def ask(self, text, image=None):
                raise AssertionError("this would have cost money")

        with self.assertRaises(ValueError):
            check("?", ["x"], [Paid("a", "a"), Paid("b", "b")], needed=3)

    def test_card_with_a_security_code_is_spotted(self):
        for text in ("Card: 4242 4242 4242 4242 123", "Ref 2024 4242 4242 4242 4242"):
            self.assertEqual(find_private([text]), ["a card number"])

    def test_unfinished_thinking_is_not_an_answer(self):
        self.assertRaises(ValueError, read_json, '<think>{"x": "maybe"}')

    def test_newer_keys_are_spotted(self):
        for key in ("AIza" + "a" * 35, "xai-" + "b" * 20, "github_pat_" + "c" * 22):
            self.assertEqual(find_private([key]), ["a secret key"])


if __name__ == "__main__":
    unittest.main()
