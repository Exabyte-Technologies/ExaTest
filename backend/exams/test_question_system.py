from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from .domain import grade, public_questions, validate_answers, validate_questions
from .question_system import NEW_TYPES, completion, inside


from .question_examples import examples, option


def marked(q, answer):
    return grade(
        SimpleNamespace(
            delivery=SimpleNamespace(
                version=SimpleNamespace(payload={"questions": [q]})
            ),
            answers={q["id"]: answer},
        )
    )[q["id"]]


class QuestionSystemTests(SimpleTestCase):
    def setUp(self):
        self.items = examples()

    def test_all_fifteen_types_publish_and_accept_their_structured_answers(self):
        self.assertEqual(set(self.items), set(NEW_TYPES))
        for kind, (q, answer) in self.items.items():
            with self.subTest(kind=kind):
                validate_questions([q], publish=True)
                validate_answers({q["id"]: answer}, [q])
                self.assertEqual(completion(q, answer), "complete")
                result = marked(q, answer)
                if kind in ("file_upload", "drawing", "coding", "audio", "video"):
                    self.assertIsNone(result["score"])
                elif kind in ("likert", "slider"):
                    self.assertEqual(q["points"], 0)
                    self.assertEqual(result["score"], 0)
                    self.assertTrue(result["ungraded"])
                else:
                    self.assertEqual(result["score"], 6)

    def test_public_projection_never_reveals_keys_rubrics_or_region_geometry(self):
        for kind, (q, _) in self.items.items():
            with self.subTest(kind=kind):
                q["rubric"] = "private teacher guidance"
                public = public_questions([q])[0]
                self.assertNotIn("key", public)
                self.assertNotIn("rubric", public)
                self.assertNotIn("regions", public.get("config", {}))
                self.assertIsNot(public["config"], q["config"])

    def test_malformed_kind_unknown_ids_extra_fields_and_html_are_rejected(self):
        for kind, (q, answer) in self.items.items():
            with self.subTest(kind=kind):
                invalid = {**answer, "kind": "essay"}
                with self.assertRaises(ValidationError):
                    validate_answers({q["id"]: invalid}, [q])
                with self.assertRaises(ValidationError):
                    validate_answers({q["id"]: {**answer, "key": q["key"]}}, [q])
        q = self.items["dropdown"][0]
        with self.assertRaises(ValidationError):
            validate_answers(
                {q["id"]: {"kind": "dropdown", "selected": [str(uuid4())]}}, [q]
            )
        q["config"]["options"][0]["document"] = {"type": "script", "text": "alert(1)"}
        with self.assertRaises(ValidationError):
            validate_questions([q])

    def test_private_key_fields_operator_caps_and_degenerate_regions_are_rejected(self):
        from django.test import override_settings

        for kind, (question, _) in self.items.items():
            with self.subTest(kind=kind):
                question["key"]["unknown_private_field"] = "unsupported"
                with self.assertRaises(ValidationError):
                    validate_questions([question])
                del question["key"]["unknown_private_field"]
        with override_settings(VIDEO_RESPONSE_LIMIT_MB=10):
            with self.assertRaises(ValidationError):
                validate_questions([self.items["video"][0]])
        q = self.items["hotspot"][0]
        q["key"]["regions"][0].update(
            shape="polygon", points=[[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]]
        )
        with self.assertRaises(ValidationError):
            validate_questions([q])

    def test_multi_select_penalizes_guessing_and_exact_mode_does_not_award_partial(
        self,
    ):
        q, answer = self.items["dropdown"]
        q["config"]["multiple"] = True
        q["partial_credit"] = True
        self.assertEqual(marked(q, answer)["score"], 6)
        answer["selected"] += [q["config"]["options"][1]["id"]]
        self.assertEqual(marked(q, answer)["score"], 0)
        q, answer = self.items["table"]
        answer["values"][next(iter(answer["values"]))] = "wrong"
        self.assertEqual(marked(q, answer)["score"], 0)
        q["partial_credit"] = True
        self.assertEqual(marked(q, answer)["score"], 3)
        self.assertEqual(completion(q, answer), "complete")

    def test_all_blank_modes_key_validation_and_word_bank_reuse(self):
        q, answer = self.items["cloze"]
        blank = q["config"]["blanks"][0]
        for mode in ("dropdown", "wordbank"):
            with self.subTest(mode=mode):
                q["config"]["mode"] = mode
                q["config"]["bank"] = deepcopy(blank["options"])
                chosen = blank["options"][0]["id"]
                q["key"]["values"][blank["id"]] = chosen
                answer["values"][blank["id"]] = chosen
                validate_questions([q], publish=True)
                self.assertEqual(marked(q, answer)["score"], 6)
        second = {**deepcopy(blank), "id": str(uuid4()), "label": "second"}
        q["config"]["blanks"].append(second)
        q["config"]["passage"] += " {{second}}"
        q["key"]["values"][second["id"]] = chosen
        answer["values"][second["id"]] = chosen
        with self.assertRaises(ValidationError):
            validate_questions([q], publish=True)
        with self.assertRaises(ValidationError):
            validate_answers({q["id"]: answer}, [q])
        q["config"]["reuse"] = True
        validate_questions([q], publish=True)
        validate_answers({q["id"]: answer}, [q])

    def test_matching_cardinality_is_enforced_on_key_and_response(self):
        q, answer = self.items["matching"]
        second = option("Germany")
        q["config"]["left"].append(second)
        pair = [second["id"], q["config"]["right"][0]["id"]]
        q["key"]["links"].append(pair)
        answer["links"].append(pair)
        with self.assertRaises(ValidationError):
            validate_questions([q], publish=True)
        q["config"]["mode"] = "many_to_one"
        validate_questions([q], publish=True)
        validate_answers({q["id"]: answer}, [q])
        another = option("Berlin")
        q["config"]["right"].append(another)
        answer["links"].append([second["id"], another["id"]])
        with self.assertRaises(ValidationError):
            validate_answers({q["id"]: answer}, [q])
        q["config"]["mode"] = "many_to_many"
        validate_answers({q["id"]: answer}, [q])

    def test_hotspot_overlaps_cannot_double_count_one_marker(self):
        q, answer = self.items["hotspot"]
        q["config"]["max_selections"] = 2
        q["key"]["regions"].append(
            {**deepcopy(q["key"]["regions"][0]), "id": str(uuid4())}
        )
        q["partial_credit"] = True
        self.assertEqual(marked(q, answer)["score"], 3)
        answer["points"].append([0.9, 0.9])
        self.assertEqual(marked(q, answer)["score"], 0)
        with self.assertRaises(ValidationError):
            validate_answers(
                {q["id"]: {"kind": "hotspot", "points": [[-0.1, 0.2]]}}, [q]
            )
        self.assertTrue(
            inside([0.5, 0.5], {"shape": "ellipse", "points": [[0, 0], [1, 1]]})
        )
        self.assertTrue(
            inside([0.1, 0.1], {"shape": "polygon", "points": [[0, 0], [1, 0], [0, 1]]})
        )
        self.assertFalse(
            inside([0.9, 0.9], {"shape": "polygon", "points": [[0, 0], [1, 0], [0, 1]]})
        )

    def test_opinion_modes_zero_values_and_slider_steps(self):
        q, answer = self.items["slider"]
        q["grading_mode"], q["key"] = "auto", {"min": 0, "max": 10}
        validate_questions([q], publish=True)
        self.assertEqual(marked(q, answer)["score"], 6)
        self.assertEqual(completion(q, answer), "complete")
        self.assertEqual(completion(q, {"kind": "slider", "value": None}), "empty")
        q["config"]["step"] = 2
        for invalid in (1, float("nan"), float("inf"), True, 101):
            with self.subTest(value=invalid), self.assertRaises(ValidationError):
                validate_answers({q["id"]: {"kind": "slider", "value": invalid}}, [q])
        q, answer = self.items["likert"]
        q["grading_mode"] = "auto"
        q["key"]["values"] = deepcopy(answer["values"])
        validate_questions([q], publish=True)
        self.assertEqual(marked(q, answer)["score"], 6)

    def test_partial_completion_and_untouched_artifacts(self):
        q, answer = self.items["table"]
        answer["values"].pop(next(iter(answer["values"])))
        self.assertEqual(completion(q, answer), "partial")
        for kind, field in (
            ("drawing", "strokes"),
            ("coding", "source"),
            ("audio", "files"),
        ):
            q = self.items[kind][0]
            self.assertEqual(
                completion(q, {"kind": kind, field: "" if field == "source" else []}),
                "empty",
            )

    def test_legacy_snapshots_and_index_answers_remain_compatible(self):
        q = {
            "id": str(uuid4()),
            "type": "blank",
            "prompt": "Name a planet",
            "points": 2,
            "accepted": ["Mercury"],
        }
        original = deepcopy(q)
        validate_questions([q], publish=True)
        validate_answers({q["id"]: "Mercury"}, [q])
        self.assertEqual(marked(q, "Mercury")["score"], 2)
        self.assertEqual(q, original)

    def test_limits_and_invalid_nested_settings_fail_closed(self):
        for kind, bad in (
            ("video", {"max_seconds": 301}),
            ("audio", {"max_size_mb": 26}),
            ("file_upload", {"accepted_types": ["html"]}),
            ("drawing", {"width": 99999}),
        ):
            q = self.items[kind][0]
            q["config"].update(bad)
            with self.subTest(kind=kind), self.assertRaises(ValidationError):
                validate_questions([q], publish=True)
        q = self.items["hot_text"][0]
        q["config"]["spans"][1]["start"] = 1
        with self.assertRaises(ValidationError):
            validate_questions([q], publish=True)
