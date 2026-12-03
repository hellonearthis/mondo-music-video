import unittest

from mmv.director_guard import (
    build_semantic_critic_messages,
    director_job_constraints,
    parse_semantic_critic_response,
    prompt_guard_problems,
)
from webapp.mondo_web import ProductionRequest, request_dict


class DirectorGuardTests(unittest.TestCase):
    def test_director_job_constraints_opt_in(self):
        self.assertIsNone(director_job_constraints({"direction": "Calm bedtime lullaby", "strict_director_mode": False}))
        constraints = director_job_constraints(
            {"direction": "Gentle children's bedtime lullaby", "strict_director_mode": True},
            storyboard_ctx={"panels": [{"direction": "Owls watch from branches."}]},
        )
        self.assertIsNotNone(constraints)
        self.assertTrue(constraints["strict_mode"])
        self.assertTrue(constraints["calm_pacing_requested"])
        self.assertTrue(constraints["has_storyboard"])
        self.assertGreaterEqual(len(constraints["rules"]), 4)

    def test_calm_pacing_violation_and_override(self):
        req = {"direction": "Gentle children's bedtime lullaby", "strict_director_mode": True}
        bad = "Shot 1: camera shake and a whip pan into a chaotic montage across the nursery."
        problems = prompt_guard_problems(bad, req)
        self.assertEqual(len(problems), 3)
        self.assertTrue(any("camera shake" in p for p in problems))
        self.assertTrue(any("whip pan" in p for p in problems))
        self.assertTrue(any("chaotic montage" in p for p in problems))

        # Allowed if explicitly requested in user direction
        override_req = {"direction": "Calm verse followed by a whip pan transition", "strict_director_mode": True}
        override_problems = prompt_guard_problems("Shot 1: slow whip pan into the doorway.", override_req)
        self.assertEqual(override_problems, [])

    def test_unrequested_extraneous_effects_flagged_and_allowed_when_requested(self):
        req = {"direction": "Quiet moonlight zoo walk", "strict_director_mode": True}
        bad = "Shot 1: Confetti and soot fall beside cobwebs while medical archive footage flickers."
        problems = prompt_guard_problems(bad, req)
        self.assertGreaterEqual(len(problems), 4)
        self.assertTrue(any("confetti" in p for p in problems))
        self.assertTrue(any("soot" in p for p in problems))
        self.assertTrue(any("cobweb" in p for p in problems))
        self.assertTrue(any("medical archive footage" in p for p in problems))

        # Explicitly named in storyboard panel -> allowed
        allowed = prompt_guard_problems(
            "Shot 1: Dust and cobwebs cling to the attic beam.",
            req,
            storyboard_ctx={"panels": [{"direction": "Attic beam covered in cobwebs."}]},
        )
        self.assertEqual(allowed, [])

    def test_negative_directive_stay_awake(self):
        req = {"direction": "Nocturnal animals remain awake and patrol the zoo", "strict_director_mode": True}
        bad = "Shot 1: The owls are sleeping quietly on their branch."
        problems = prompt_guard_problems(bad, req)
        self.assertEqual(len(problems), 1)
        self.assertIn("sleeping", problems[0])

        # Negated phrasing ("not sleeping") must not trigger false positive
        ok = "Shot 1: The owls are not sleeping; they watch the pathway."
        self.assertEqual(prompt_guard_problems(ok, req), [])

    def test_child_safe_and_moderation_preflight_guard(self):
        default_req = {"direction": "Walk in a sunlit park", "content": {"nudity": "none", "sexual_content": "none"}}
        self.assertTrue(any("naked" in p for p in prompt_guard_problems("Shot 1: naked marble statues stand nearby.", default_req)))
        # Negated phrasing should not trigger
        self.assertEqual(prompt_guard_problems("Shot 1: calm park pathway, fully clothed, not naked.", default_req), [])

        # Child/lullaby context also guards detailed anatomy
        lullaby_req = {"direction": "Children's bedtime lullaby", "content": {"nudity": "none", "sexual_content": "none"}}
        self.assertTrue(any("detailed anatomy" in p for p in prompt_guard_problems("Shot 1: detailed anatomy of the sleeping child.", lullaby_req)))

    def test_request_dict_compatibility(self):
        default_req = request_dict(ProductionRequest())
        self.assertNotIn("strict_director_mode", default_req)
        self.assertNotIn("semantic_director_critic", default_req)
        strict_req = request_dict(ProductionRequest(strict_director_mode=True, semantic_director_critic=True))
        self.assertTrue(strict_req["strict_director_mode"])
        self.assertTrue(strict_req["semantic_director_critic"])

    def test_semantic_critic_message_builder_and_parser(self):
        sys_msg, user_msg = build_semantic_critic_messages(
            "Shot 1: A winged giraffe flies past Penny wearing Mochi's raincoat.",
            {"direction": "Penny wears her yellow raincoat while watching calm zoo animals.", "strict_director_mode": True},
            storyboard_ctx={"panels": [{"panel": 1, "direction": "Giraffes graze quietly."}]},
            cast_digest="Penny wears a yellow raincoat.",
        )
        self.assertIn("strict JSON", sys_msg)
        self.assertIn("winged giraffe", user_msg)
        self.assertIn("Giraffes graze quietly.", user_msg)

        self.assertEqual(parse_semantic_critic_response('{"pass": true, "issues": []}'), [])
        self.assertEqual(parse_semantic_critic_response("not valid json"), [])
        self.assertEqual(parse_semantic_critic_response(""), [])

        fenced_fail = (
            "```json\n"
            '{"pass": false, "issues": ["Unrequested winged giraffe mutation", "Wardrobe swapped between Penny and Mochi"]}\n'
            "```"
        )
        parsed = parse_semantic_critic_response(fenced_fail)
        self.assertEqual(len(parsed), 2)
        self.assertTrue(parsed[0].startswith("Semantic director critic:"))
        self.assertIn("winged giraffe", parsed[0])
        self.assertIn("Wardrobe swapped", parsed[1])


if __name__ == "__main__":
    unittest.main()
