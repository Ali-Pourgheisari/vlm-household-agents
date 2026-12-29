"""Stateful rescue selection checks without a simulator or inference server."""
import ast
import copy
from enum import Enum
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from coffee_takeover_teacher import (CoffeeTakeoverTeacher, TeacherStateError,
                                    FAUCET_ALLOWED_CONTENT_TYPES, verified_progress)


def obj(kind, **fields):
    value = dict(name=f"{kind}_1", objectId=f"{kind}|1", objectType=kind,
                 isDirty=False, isFilledWithLiquid=False, fillLiquid=None,
                 isPickedUp=False, visible=True, parentReceptacles=[],
                 receptacleObjectIds=[], pickupable=kind not in {
                     "SinkBasin", "Faucet", "CoffeeMachine", "Cabinet", "CounterTop", "Fridge"},
                 isOpen=False, isToggled=False, openable=kind in {"Cabinet", "Fridge"})
    value.update(fields)
    return value


def history_row(action, before, after, *, success=True, target="Mug"):
    return dict(action=action, object_type=target, success=success,
                before={"objects": copy.deepcopy(before)}, after={"objects": copy.deepcopy(after)})


def drank():
    return history_row("drink", [obj("Mug", isPickedUp=True, isFilledWithLiquid=True,
                                    fillLiquid="coffee")],
                       [obj("Mug", isPickedUp=True, isDirty=True)])


def cleaned():
    return history_row("clean", [obj("Mug", isDirty=True)], [obj("Mug")])


class ScenarioStub:
    def __init__(self):
        self.objects = [obj(kind) for kind in ("Mug", "DishSponge", "SinkBasin", "Faucet",
                                                "CoffeeMachine", "Cabinet", "CounterTop", "Fridge")]
        self.metadata = dict(objects=self.objects, inventoryObjects=[])
        self.controller = SimpleNamespace(last_event=SimpleNamespace(metadata=self.metadata),
                                          step=self.forbidden_step)
        self.goal_checks = 0
        self.goal_result = False
        self.state_goals = [dict(object_type="CoffeeMachine", state="isToggled", value=False),
                            dict(object_type="Faucet", state="isToggled", value=False),
                            dict(object_type="Fridge", state="isOpen", value=False)]
        goal = SimpleNamespace(to_dict=lambda: {"state_goals": self.state_goals},
                               evaluate_goals=self.evaluate_goals)
        self.raw_plan = SimpleNamespace(goal=goal)

    def forbidden_step(self, *args, **kwargs):
        raise AssertionError("Teacher may select only; physical execution belongs to official runner")

    def evaluate_goals(self, scenario):
        self.goal_checks += 1
        assert scenario is self
        return self.goal_result

    def get(self, kind):
        return next(o for o in self.objects if o["objectType"] == kind)

    def is_visible(self, name):
        value = next(o for o in self.objects if o["name"] == name)
        return value["visible"] or value["isPickedUp"]

    def get_obj_by_name(self, name, must_exist=True):
        return next((o for o in self.objects if o["name"] == name), None)

    def get_obj_by_object_id(self, identity):
        return next((o for o in self.objects if o["objectId"] == identity), None)

    def is_pickupable(self, name):
        return self.get_obj_by_name(name)["pickupable"]

    def is_compatible(self, name, container):
        return self.get_obj_by_name(container)["objectType"] == "CounterTop"

    def get_container_contents(self, name):
        ids = self.get_obj_by_name(name)["receptacleObjectIds"]
        return [o for o in self.objects if o["objectId"] in ids and o["objectType"] not in {
            "CounterTop", "Toilet", "Microwave", "Sink", "SinkBasin", "Cabinet", "Faucet"}]

    def sync_contents(self):
        for container in self.objects:
            container["receptacleObjectIds"] = [o["objectId"] for o in self.objects
                                                 if container["objectId"] in
                                                 (o.get("parentReceptacles") or [])]

    def hold(self, kind=None):
        for value in self.objects:
            value["isPickedUp"] = value["objectType"] == kind
        held = self.get(kind) if kind else None
        if held is not None:
            held["parentReceptacles"] = []
        self.metadata["inventoryObjects"] = [{"objectId": held["objectId"]}] if held else []
        self.sync_contents()

    def put_in(self, kind, container):
        self.get(kind)["parentReceptacles"] = [self.get(container)["objectId"]]
        if self.get(kind)["isPickedUp"]:
            self.hold()
        self.sync_contents()


def frozen_manual_guard():
    """Compile the exact frozen guard only; do not import/start AI2-THOR."""
    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / "baselines/parser_feedback_v2/lock.json").read_text())
    source = Path(lock["artifact_root"]) / "payload/benchmark/AsgardBench"
    constants = {}
    exec(compile((source / "constants.py").read_text(), str(source / "constants.py"), "exec"), constants)
    parsed = ast.parse((source / "scenario.py").read_text())
    scenario = next(n for n in parsed.body if isinstance(n, ast.ClassDef) and n.name == "Scenario")
    methods = [n for n in scenario.body if isinstance(n, ast.FunctionDef)
               and n.name in {"can_do_manual_action", "get_container_contents", "is_compatible"}]
    code = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                           *methods], type_ignores=[])
    namespace = dict(c=SimpleNamespace(**constants),
                     StepErrorType=Enum("StepErrorType", ["INVALID_OBJECT", "INVALID_ACTION",
                                                         "INVALID_RESPONSE", "UNDOABLE"]))
    exec(compile(ast.fix_missing_locations(code), str(source / "scenario.py"), "exec"), namespace)
    return namespace, constants


class OfficialGuardFixture(ScenarioStub):
    """Read-only metadata methods used by the real manual precondition code."""
    def get_obj_by_name(self, name, must_exist=True):
        return next((o for o in self.objects if o["name"] == name), None)

    def get_obj_by_type(self, kind):
        return self.get(kind)

    def holding_obj_name(self):
        return next((o["name"] for o in self.objects if o["isPickedUp"]), None)

    def is_filled(self, name):
        return self.get_obj_by_name(name)["isFilledWithLiquid"]

    def is_dirty(self, name):
        return self.get_obj_by_name(name)["isDirty"]

    def is_openable(self, name):
        return self.get_obj_by_name(name)["openable"]

    def is_closed(self, name):
        value = self.get_obj_by_name(name)
        return value["openable"] and not value["isOpen"]

    def is_in_container(self, name):
        parent = self.get_non_surface_container(name, must_exist=False)
        return parent is not None and parent["objectType"] != "CounterTop"

    def get_non_surface_container(self, name, must_exist=True):
        parents = self.get_obj_by_name(name)["parentReceptacles"]
        return next((o for o in self.objects if o["objectId"] in parents), None)

class ProgressTests(unittest.TestCase):
    def test_requires_executed_successful_held_coffee_to_empty(self):
        good = drank()
        self.assertTrue(verified_progress([good]).coffee_consumed)
        changes = [("success", False), ("action", "empty"), ("object_type", "Cup")]
        for field, value in changes:
            changed = copy.deepcopy(good)
            changed[field] = value
            self.assertFalse(verified_progress([changed]).coffee_consumed)
        for field, value in [("isPickedUp", False), ("fillLiquid", "water"),
                             ("isFilledWithLiquid", False)]:
            changed = copy.deepcopy(good)
            changed["before"]["objects"][0][field] = value
            self.assertFalse(verified_progress([changed]).coffee_consumed)
        changed = copy.deepcopy(good)
        changed["after"]["objects"][0]["isFilledWithLiquid"] = True
        self.assertFalse(verified_progress([changed]).coffee_consumed)

    def test_rejected_clean_and_pre_drink_clean_do_not_finish_cleanup(self):
        self.assertFalse(verified_progress([cleaned(), drank()]).post_drink_clean_verified)
        rejected = cleaned()
        rejected["success"] = False
        self.assertFalse(verified_progress([drank(), rejected]).post_drink_clean_verified)
        self.assertTrue(verified_progress([drank(), cleaned()]).post_drink_clean_verified)

    def test_auto_cleaned_mug_can_be_confirmed_and_identity_must_match(self):
        already_clean = history_row("clean", [obj("Mug")], [obj("Mug")])
        self.assertTrue(verified_progress([drank(), already_clean]).post_drink_clean_verified)
        changed = copy.deepcopy(already_clean)
        changed["after"]["objects"][0]["name"] = "Mug_2"
        self.assertFalse(verified_progress([drank(), changed]).post_drink_clean_verified)


class TakeoverSelectionTests(unittest.TestCase):
    def setUp(self):
        self.scenario = ScenarioStub()
        self.teacher = CoffeeTakeoverTeacher()

    def choose(self, history=()):
        return self.teacher.next_action(self.scenario, history)

    def test_dirty_held_mug_goes_to_sink_before_brewing(self):
        self.scenario.get("Mug")["isDirty"] = True
        self.scenario.hold("Mug")
        self.assertEqual(self.choose(), ("PUT", "SinkBasin"))
        self.assertEqual(self.scenario.goal_checks, 0)

    def test_empty_clean_mug_holding_sponge_releases_hand(self):
        self.scenario.hold("DishSponge")
        self.assertEqual(self.choose(), ("PUT", "CounterTop"))
        self.scenario.hold()
        self.assertEqual(self.choose(), ("PICKUP", "Mug"))
        self.scenario.hold("Mug")
        self.assertEqual(self.choose(), ("PUT", "CoffeeMachine"))

    def test_visible_coffee_held_mug_is_drunk_even_if_machine_is_on(self):
        self.scenario.hold("Mug")
        self.scenario.get("Mug").update(isFilledWithLiquid=True, fillLiquid="coffee", visible=False)
        self.scenario.get("CoffeeMachine")["isToggled"] = True
        self.assertEqual(self.choose(), ("DRINK", "Mug"))

    def test_noncoffee_liquid_is_emptied_and_never_used_as_drink_target(self):
        self.scenario.get("Mug").update(isFilledWithLiquid=True, fillLiquid="water")
        self.assertEqual(self.choose(), ("EMPTY", "Mug"))

    def test_machine_on_with_empty_mug_is_reset_before_brewing(self):
        self.scenario.put_in("Mug", "CoffeeMachine")
        self.scenario.get("CoffeeMachine")["isToggled"] = True
        self.assertEqual(self.choose(), ("TOGGLE_OFF", "CoffeeMachine"))
        self.scenario.get("CoffeeMachine")["isToggled"] = False
        self.assertEqual(self.choose(), ("TOGGLE_ON", "CoffeeMachine"))
        self.scenario.get("CoffeeMachine")["isToggled"] = True
        with self.assertRaisesRegex(TeacherStateError, "did not fill"):
            self.choose([dict(action="toggle_on", object_type="CoffeeMachine", success=True)])

    def test_explicit_find_after_viewpoint_changed_by_sponge_pickup(self):
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.get("Mug")["isDirty"] = True
        self.scenario.hold("DishSponge")
        self.scenario.get("Faucet")["visible"] = False
        self.assertEqual(self.choose(), ("FIND", "Faucet"))
        with self.assertRaisesRegex(TeacherStateError, "did not establish"):
            self.choose([dict(action="find", object_type="Faucet", success=True)])
        self.scenario.get("Faucet")["visible"] = True
        self.assertEqual(self.choose(), ("TOGGLE_ON", "Faucet"))
        self.scenario.get("Faucet")["isToggled"] = True
        self.scenario.get("Mug")["visible"] = False
        self.assertEqual(self.choose(), ("FIND", "Mug"))

    def test_post_drink_autowash_still_gets_successful_explicit_clean_confirmation(self):
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.get("Faucet")["isToggled"] = True
        self.scenario.hold("DishSponge")
        self.assertEqual(self.choose([drank()]), ("CLEAN", "Mug"))
        self.assertEqual(self.choose([drank(), cleaned()]), ("TOGGLE_OFF", "Faucet"))
        self.scenario.get("Faucet")["isToggled"] = False
        self.assertEqual(self.choose([drank(), cleaned()]), ("PUT", "CounterTop"))

    def test_rejected_drink_does_not_move_to_final_cleanup(self):
        rejected = drank()
        rejected["success"] = False
        self.scenario.hold("Mug")
        self.assertEqual(self.choose([rejected]), ("PUT", "CoffeeMachine"))

    def test_opens_inappropriate_closed_container_to_retrieve_mug(self):
        self.scenario.put_in("Mug", "Fridge")
        self.scenario.get("Mug")["visible"] = False
        self.assertEqual(self.choose(), ("OPEN", "Fridge"))

    def test_stores_clean_empty_mug_then_satisfies_remaining_appliance_goals(self):
        self.scenario.hold("Mug")
        history = [drank(), cleaned()]
        self.assertEqual(self.choose(history), ("OPEN", "Cabinet"))
        self.scenario.get("Cabinet")["isOpen"] = True
        self.assertEqual(self.choose(history), ("PUT", "Cabinet"))
        self.scenario.put_in("Mug", "Cabinet")
        self.scenario.get("CoffeeMachine")["isToggled"] = True
        self.assertEqual(self.choose(history), ("TOGGLE_OFF", "CoffeeMachine"))
        self.scenario.get("CoffeeMachine")["isToggled"] = False
        self.scenario.get("Fridge")["isOpen"] = True
        self.assertEqual(self.choose(history), ("CLOSE", "Fridge"))

    def test_type_only_open_can_resolve_to_a_different_visible_cabinet(self):
        self.scenario.hold("Mug")
        other = obj("Cabinet", name="Cabinet_2", objectId="Cabinet|2")
        self.scenario.objects.append(other)
        before = copy.deepcopy(self.scenario.objects)
        other["isOpen"] = True
        opened = history_row("open", before, self.scenario.objects, target="Cabinet")
        self.assertEqual(self.choose([drank(), cleaned(), opened]), ("PUT", "Cabinet"))
        self.assertFalse(self.scenario.get("Cabinet")["isOpen"])

    def test_unseen_or_still_closed_cabinet_does_not_authorize_put(self):
        self.scenario.hold("Mug")
        other = obj("Cabinet", name="Cabinet_2", objectId="Cabinet|2", visible=False)
        self.scenario.objects.append(other)
        before = copy.deepcopy(self.scenario.objects)
        other["isOpen"] = True
        opened = history_row("open", before, self.scenario.objects, target="Cabinet")
        self.assertEqual(self.choose([drank(), cleaned(), opened]), ("OPEN", "Cabinet"))
        other.update(visible=True, isOpen=False)
        self.assertEqual(self.choose([drank(), cleaned(), opened]), ("OPEN", "Cabinet"))

    def test_only_official_full_goal_success_is_terminal(self):
        self.scenario.put_in("Mug", "Cabinet")
        with self.assertRaisesRegex(TeacherStateError, "Official full goals"):
            self.choose([drank(), cleaned()])
        self.scenario.goal_result = True
        self.assertIsNone(self.choose([drank(), cleaned()]))
        # A true flag/evaluator cannot substitute for physical coffee evidence.
        self.assertEqual(self.choose(), ("OPEN", "Cabinet"))

    def test_multiple_mugs_or_unknown_current_state_fail_closed(self):
        self.scenario.objects.append(obj("Mug", name="Mug_2", objectId="Mug|2"))
        with self.assertRaisesRegex(TeacherStateError, "unambiguous"):
            self.choose()
        self.scenario.objects.pop()
        del self.scenario.get("Mug")["isDirty"]
        with self.assertRaisesRegex(TeacherStateError, "Missing Mug"):
            self.choose()


class ExactFrozenPreconditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        namespace, cls.constants = frozen_manual_guard()
        cls.guard, cls.Action = namespace["can_do_manual_action"], cls.constants["Action"]
        # Exercise the exact frozen content-filtering and compatibility methods
        # as well as manual preconditions, without importing AI2-THOR.
        OfficialGuardFixture.get_container_contents = namespace["get_container_contents"]
        OfficialGuardFixture.is_compatible = namespace["is_compatible"]

    def setUp(self):
        self.scenario = OfficialGuardFixture()
        self.scenario.compatible_recepticles = self.constants["COMPATIBLE_RECEPTACLES"]
        self.teacher = CoffeeTakeoverTeacher()

    def check(self, action, kind):
        return type(self).guard(self.scenario, self.Action(action.lower()),
                                self.scenario.get(kind)["name"], "", [])

    def test_exact_official_empty_allows_visible_water_mug_while_holding_sponge(self):
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.get("Mug").update(isFilledWithLiquid=True, fillLiquid="water")
        self.scenario.hold("DishSponge")
        action, kind = self.teacher.next_action(self.scenario, [])
        self.assertEqual((action, kind), ("EMPTY", "Mug"))
        self.assertEqual(self.check(action, kind), (None, None))

    def test_exact_official_clean_allows_auto_clean_but_enforces_sink_faucet_sponge(self):
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.get("Faucet")["isToggled"] = True
        self.scenario.hold("DishSponge")
        action, kind = self.teacher.next_action(self.scenario, [drank()])
        self.assertEqual((action, kind), ("CLEAN", "Mug"))
        self.assertEqual(self.check(action, kind), (None, None))
        self.scenario.get("Faucet")["isToggled"] = False
        self.assertIn("not turned on", self.check(action, kind)[0])
        self.scenario.get("Faucet")["isToggled"] = True
        self.scenario.get("Mug")["parentReceptacles"] = []
        self.assertIn("SinkBasin", self.check(action, kind)[0])
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.hold()
        self.assertIn("sponge", self.check(action, kind)[0])

    def test_allowed_content_set_matches_exact_frozen_faucet_guard(self):
        expected = set(self.constants["CLASS_TO_TYPES"]["Dishes"])
        expected.update(self.constants["CLASS_TO_TYPES"]["Cookware"])
        expected.add("DishSponge")
        self.assertEqual(FAUCET_ALLOWED_CONTENT_TYPES, expected)

    def _blocked_fixture(self, case):
        # Reduced decision-before-state fixtures from the first failed pilot's
        # live/audit.json final steps 11/8/15/8, respectively. These retain all
        # blocking types/order, visibility, liquid, hand and Mug dirt state.
        # Test-only objectIds/poses are synthetic; placement physics is untested.
        captured = {
            "01": (True, [("WineBottle", True), ("SaltShaker", True), ("Apple", True)]),
            "02": (False, [("Egg", False)]),
            "03": (False, [("Potato", True), ("Bread", True), ("SaltShaker", True)]),
            "06": (True, [("Potato", True), ("Egg", True)]),
        }
        mug_visible, blockers = captured[case]
        self.scenario.get("Mug").update(isDirty=True, visible=mug_visible)
        self.scenario.put_in("Mug", "SinkBasin")
        for kind, visible in blockers:
            self.scenario.objects.append(obj(kind, visible=visible,
                                             isFilledWithLiquid=kind == "WineBottle"))
            self.scenario.put_in(kind, "SinkBasin")
        if case in {"02", "06"}:
            # The frozen contents method deliberately ignores this structural
            # Faucet child; using parentReceptacles directly would reject it.
            self.scenario.put_in("Faucet", "SinkBasin")
        self.scenario.hold("DishSponge")
        return [kind for kind, _ in blockers]

    def _advance_metadata(self, action, kind, history):
        """Test-only transition model; no simulator/controller method is called."""
        before = copy.deepcopy(self.scenario.objects)
        if action == "FIND":
            self.scenario.get(kind)["visible"] = True
        elif action == "PICKUP":
            self.scenario.hold(kind)
        elif action == "PUT":
            held = next(o for o in self.scenario.objects if o["isPickedUp"])
            self.scenario.put_in(held["objectType"], kind)
        elif action in {"TOGGLE_OFF", "TOGGLE_ON"}:
            self.scenario.get(kind)["isToggled"] = action == "TOGGLE_ON"
        elif action == "CLEAN":
            self.scenario.get(kind)["isDirty"] = False
        else:
            self.fail(f"Unexpected washing action: {action} {kind}")
        history.append(history_row(action, before, self.scenario.objects, target=kind))

    def test_captured_sink_blockers_are_removed_with_legal_counted_actions(self):
        for case in ("01", "02", "03", "06"):
            with self.subTest(case=case):
                self.setUp()
                blockers = self._blocked_fixture(case)
                self.assertIn("contains a", self.check("TOGGLE_ON", "Faucet")[0])
                history = [drank()] if case == "06" else []
                trace = []
                initial = copy.deepcopy(self.scenario.metadata)
                for _ in range(24):
                    before_selection = copy.deepcopy(self.scenario.metadata)
                    action, kind = self.teacher.next_action(self.scenario, history)
                    self.assertEqual(self.scenario.metadata, before_selection)
                    self.assertEqual(self.check(action, kind), (None, None), (case, trace))
                    trace.append((action, kind))
                    self._advance_metadata(action, kind, history)
                    self.assertTrue(self.teacher._inside(self.scenario.get("Mug"), "SinkBasin"))
                    if action == "CLEAN":
                        break
                else:
                    self.fail(f"Washing failed to converge: {case} {trace}")
                self.assertNotEqual(initial, self.scenario.metadata)
                self.assertEqual(trace[0], ("PUT", "CounterTop"))  # release held sponge
                self.assertEqual([kind for action, kind in trace if action == "PICKUP"
                                  and kind != "DishSponge"], blockers)
                self.assertEqual([row for row in trace if row[0] != "FIND"][-3:],
                                 [("PICKUP", "DishSponge"),
                                  ("TOGGLE_ON", "Faucet"), ("CLEAN", "Mug")])
                self.assertEqual([kind for action, kind in trace if action == "CLEAN"], ["Mug"])
                self.assertEqual(len([1 for action, _ in trace if action == "PUT"]), len(blockers) + 1)
                for blocker in blockers:
                    self.assertIn(self.scenario.get("CounterTop")["objectId"],
                                  self.scenario.get(blocker)["parentReceptacles"])
                self.assertTrue(self.scenario.get("DishSponge")["isPickedUp"])
                self.assertFalse(self.scenario.get("Mug")["isDirty"])
                if case == "06":
                    self.assertTrue(verified_progress(history).post_drink_clean_verified)
                self.assertEqual(self.teacher.next_action(self.scenario, history),
                                 ("TOGGLE_OFF", "Faucet"))

    def test_contents_query_is_authoritative_even_without_blocker_parent_link(self):
        self._blocked_fixture("02")
        self.scenario.get("Egg")["parentReceptacles"] = []
        self.assertIn("Egg", self.check("TOGGLE_ON", "Faucet")[0])
        self.assertEqual(self.teacher.next_action(self.scenario, []), ("PUT", "CounterTop"))

    def test_supported_dishes_are_not_removed_or_cleaned_instead_of_mug(self):
        self.scenario.get("Mug")["isDirty"] = True
        self.scenario.put_in("Mug", "SinkBasin")
        self.scenario.objects.extend(obj(kind) for kind in ("Plate", "Pot", "Pan", "Kettle"))
        for kind in ("Plate", "Pot", "Pan", "Kettle"):
            self.scenario.put_in(kind, "SinkBasin")
        self.scenario.hold("DishSponge")
        self.assertEqual(self.teacher.next_action(self.scenario, []), ("TOGGLE_ON", "Faucet"))
        self.scenario.get("Faucet")["isToggled"] = True
        self.assertEqual(self.teacher.next_action(self.scenario, []), ("CLEAN", "Mug"))

    def test_faucet_is_turned_off_before_clearing_existing_blockers(self):
        self._blocked_fixture("01")
        self.scenario.get("Faucet")["isToggled"] = True
        self.assertEqual(self.teacher.next_action(self.scenario, []), ("TOGGLE_OFF", "Faucet"))

    def test_ambiguous_or_nonpickupable_blockers_fail_closed_before_release(self):
        self._blocked_fixture("02")
        self.scenario.objects.append(obj("Egg", name="Egg_2", objectId="Egg|2"))
        with self.assertRaisesRegex(TeacherStateError, "unambiguous Egg"):
            self.teacher.next_action(self.scenario, [])
        self.scenario.objects.pop()
        self.scenario.get("Egg")["pickupable"] = False
        with self.assertRaisesRegex(TeacherStateError, "not pickupable"):
            self.teacher.next_action(self.scenario, [])

    def test_missing_compatible_clean_counter_and_multiple_sinks_fail_closed(self):
        self._blocked_fixture("02")
        self.scenario.get("CounterTop")["isDirty"] = True
        with self.assertRaisesRegex(TeacherStateError, "No clean compatible CounterTop"):
            self.teacher.next_action(self.scenario, [])
        self.scenario.get("CounterTop")["isDirty"] = False
        self.scenario.compatible_recepticles = {}
        with self.assertRaisesRegex(TeacherStateError, "No clean compatible CounterTop"):
            self.teacher.next_action(self.scenario, [])
        self.scenario.objects.append(obj("SinkBasin", name="SinkBasin_2", objectId="SinkBasin|2"))
        with self.assertRaisesRegex(TeacherStateError, "unambiguous SinkBasin"):
            self.teacher.next_action(self.scenario, [])


if __name__ == "__main__":
    unittest.main()
