import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules.bloom_taxonomy import BT_CATEGORIES, normalize_level, opening_action
from modules.co_generator import generate_cos
from modules.quality_checker import OUTCOME_PREFIX, validate_output


class BloomTaxonomyTests(unittest.TestCase):
    def test_action_mapping_overrides_conflicting_model_labels(self):
        for expected, verbs in {
            "BT3": ("Apply", "Solve", "Utilize"),
            "BT4": ("Analyze", "Examine"),
            "BT5": ("Evaluate", "Justify", "Recommend"),
            "BT6": ("Create", "Design"),
        }.items():
            for verb in verbs:
                with self.subTest(verb=verb):
                    reported = "BT5" if expected == "BT6" else "BT6"
                    self.assertEqual(normalize_level(opening_action(f"{verb} a solution"), reported), expected)

    def test_shared_and_multiword_actions(self):
        self.assertEqual(normalize_level("build", "BT3"), "BT3")
        self.assertEqual(normalize_level("build", "BT6"), "BT6")
        self.assertEqual(normalize_level("build", "BT5"), "")
        self.assertEqual(opening_action("Test  for the cause of the defect"), "test for")
        self.assertEqual(normalize_level("test for", "BT6"), "BT4")

    def test_generation_normalizes_and_validation_rejects_mismatches(self):
        draft = {
            "course_outcomes": [
                {
                    "statement": f"{OUTCOME_PREFIX} {verb} a syllabus-supported solution.",
                    "bt_level": "BT5",
                    "bt_category": "Evaluating",
                    "action_verb": "Evaluate",
                    "mapped_units": [1, 2, 3],
                }
                for verb in ("Design", "Recommend", "Examine", "Apply", "Explain")
            ],
        }
        draft["course_outcomes"][-1]["bt_level"] = "BT2"
        rag = SimpleNamespace(client=object(), retrieve=lambda *args, **kwargs: [])

        with patch("modules.co_generator.generate_text", return_value=json.dumps(draft)) as model:
            result = generate_cos({"subject": "Engineering"}, [], rag)

        prompt = model.call_args.args[1]
        self.assertIn("BT6 Creating", prompt)
        self.assertIn("compose, construct, create, delete, design", prompt)
        outcomes = result["course_outcomes"]
        self.assertEqual([co["bt_level"] for co in outcomes], ["BT2", "BT3", "BT4", "BT5", "BT6"])
        self.assertEqual([co["action_verb"] for co in outcomes], ["Explain", "Apply", "Examine", "Recommend", "Design"])
        self.assertEqual(outcomes[-1]["bt_category"], "Creating")
        self.assertTrue(validate_output(result, [])["passed"])

        outcomes[-1]["bt_level"] = "BT5"
        outcomes[-1]["bt_category"] = BT_CATEGORIES["BT5"]
        self.assertFalse(validate_output(result, [])["passed"])

        outcomes[-1]["bt_level"] = "BT6"
        outcomes[-1]["bt_category"] = BT_CATEGORIES["BT6"]
        outcomes[-1]["action_verb"] = "Evaluate"
        self.assertFalse(validate_output(result, [])["passed"])

    def test_generation_retries_when_shared_action_has_incompatible_level(self):
        outcomes = [
            {
                "statement": f"{OUTCOME_PREFIX} {verb} a syllabus-supported solution.",
                "bt_level": level,
                "mapped_units": [1, 2, 3],
            }
            for verb, level in (
                ("Explain", "BT2"), ("Apply", "BT3"), ("Examine", "BT4"),
                ("Recommend", "BT5"), ("Build", "BT5"),
            )
        ]
        invalid = json.dumps({"course_outcomes": outcomes})
        outcomes[-1]["bt_level"] = "BT6"
        corrected = json.dumps({"course_outcomes": outcomes})
        rag = SimpleNamespace(client=object(), retrieve=lambda *args, **kwargs: [])

        with patch("modules.co_generator.generate_text", side_effect=[invalid, corrected]) as model:
            result = generate_cos({"subject": "Engineering"}, [], rag)

        self.assertEqual(model.call_count, 2)
        self.assertIn("previous attempt failed these checks", model.call_args.args[1])
        self.assertEqual(result["course_outcomes"][-1]["bt_level"], "BT6")
