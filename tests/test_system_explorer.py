"""Tests for the System Explorer tool.

Run:  python tests/test_system_explorer.py -v

Covers the parser, the HTTP API, and (when Microsoft Edge is available)
end-to-end rendering of the viewer with the compartment filters.
"""

import base64
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
# Spec 0085: a local baseline commits and pushes. The tests must never do
# that in the developer's own clone; LocalBaselineGitTests turn it back on
# inside throwaway repositories.
os.environ["SYSTEM_EXPLORER_NO_GIT"] = "1"
from system_explorer import (  # noqa: E402
    __version__,
    make_handler,
    parse_models,
    parse_sysml,
    publish_site,
)
from system_explorer import app as app_mod  # noqa: E402
from system_explorer import overview as overview_mod  # noqa: E402
from assistant.activities import ACTIVITIES as _ACTIVITIES  # noqa: E402


def _describe(folder, text="A product used in this test."):
    """Spec 0083: give a test folder a description, so Describe the
    project (the first activity) is done and the flow goes on from it."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "overview.json").write_text(
        json.dumps({"summary": text}), encoding="utf-8")

# `order` in the view listing: the scenarios activity's place for activity
# views, and the place after every activity for the team's own views
SCENARIOS_RANK = next(i for i, a in enumerate(_ACTIVITIES)
                      if a.writes_activity_views)
OTHER_VIEWS = len(_ACTIVITIES)

SAMPLE = """
package TestPkg {
    private import ScalarValues::*;

    abstract part def Motor {
        attribute torque : Real;             // stall torque
        attribute cost : Real default 10.0;
        satisfy R-1;
    }

    part def BigMotor :> Motor {
        attribute :>> torque = 42.0;
    }

    part def Wheel;

    part def Chassis {
        attribute length : Real default 100.0;
        part w : Wheel;
    }

    part def Robot {
        part drive : BigMotor;
        part frame : Chassis {
            attribute :>> length = 55.0;
        }
        connection driveLink : drive.shaft to frame.mount;
    }

    part robot1 : Robot;

    package Reqs {
        requirement def Req;
        requirement <'R-1'> Fast : Req {
            doc /* Robot shall be fast. */
        }
    }
}
"""


def node(model, name):
    return next(n for n in model["nodes"] if n["name"] == name)


def edges_of(model, kind):
    return [e for e in model["edges"] if e["kind"] == kind]


class ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = parse_sysml(SAMPLE)

    def test_package_name(self):
        self.assertEqual(self.model["package"], "TestPkg")

    def test_part_def_nodes(self):
        motor = node(self.model, "Motor")
        self.assertEqual(motor["kind"], "part def")
        self.assertTrue(motor["abstract"])
        self.assertFalse(node(self.model, "BigMotor")["abstract"])

    def test_attributes_with_type_default_and_redefinition(self):
        self.assertEqual(
            node(self.model, "Motor")["attributes"],
            ["torque : Real", "cost : Real = 10.0"],
        )
        self.assertEqual(node(self.model, "BigMotor")["attributes"], ["torque = 42.0"])

    def test_parts_structure_separates_nested_attribute_redefs(self):
        # regression test: nested redefs must NOT be plain part lines,
        # so the viewer can hide them with the attributes filter
        self.assertEqual(
            node(self.model, "Robot")["parts"],
            [
                {"text": "drive : BigMotor", "attrs": [], "isPort": False},
                {"text": "frame : Chassis", "attrs": ["length = 55.0"], "isPort": False},
            ],
        )

    def test_port_usage_flagged_isport_part_usage_is_not(self):
        model = parse_sysml("""
        package P {
            port def Iface;
            part def Widget;
            part def Box {
                port face : Iface;
                part core : Widget;
            }
        }
        """)
        self.assertEqual(
            node(model, "Box")["parts"],
            [
                {"text": "face : Iface", "attrs": [], "isPort": True},
                {"text": "core : Widget", "attrs": [], "isPort": False},
            ],
        )
        # regression test: a port is typed by its interface def, not
        # "composed of" it — a composition diamond there made the interface
        # def read as a part of everything that has one of its ports.
        self.assertEqual(
            [(e["from"], e["to"]) for e in edges_of(model, "typing")],
            # the port's interface, then the `core` usage node's own type
            [("P::Box", "P::Iface"), ("P::Box::core", "P::Widget")],
        )
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in edges_of(model, "composition")],
            [("P::Box", "P::Widget", "core"), ("P::Box", "P::Box::core", "")],
        )

    def test_part_usage_with_multiplicity(self):
        # optional / bounded parts must still show as nested parts and
        # composition edges (CoolSpine Context.csfDrain : CsfDrain [0..1])
        model = parse_sysml("""
        package P {
            part def Drain;
            part def Display;
            part def Context {
                part csfDrain : Drain [0..1];
                part display : Display [0..1];
                part required : Drain [1];
            }
        }
        """)
        self.assertEqual(
            node(model, "Context")["parts"],
            [
                {"text": "csfDrain : Drain [0..1]", "attrs": [], "isPort": False},
                {"text": "display : Display [0..1]", "attrs": [], "isPort": False},
                {"text": "required : Drain [1]", "attrs": [], "isPort": False},
            ],
        )
        comps = [(e["from"], e["to"], e["label"]) for e in edges_of(model, "composition")]
        self.assertIn(("P::Context", "P::Drain", "csfDrain"), comps)
        self.assertIn(("P::Context", "P::Display", "display"), comps)
        self.assertIn(("P::Context", "P::Drain", "required"), comps)

    def test_specialization_edges(self):
        specs = edges_of(self.model, "specialization")
        self.assertEqual(
            [(e["from"], e["to"]) for e in specs],
            [("TestPkg::BigMotor", "TestPkg::Motor")],
        )

    def test_composition_edges_with_role_labels(self):
        # the role-labelled edges are the ones to the part *defs*; the
        # unlabelled ones point at the per-usage nodes (see UsageNodeTests)
        comps = [e for e in edges_of(self.model, "composition") if e["label"]]
        self.assertEqual(
            {(e["from"], e["to"], e["label"]) for e in comps},
            {
                ("TestPkg::Robot", "TestPkg::BigMotor", "drive"),
                ("TestPkg::Robot", "TestPkg::Chassis", "frame"),
                ("TestPkg::Chassis", "TestPkg::Wheel", "w"),
            },
        )

    def test_typing_edges(self):
        typings = edges_of(self.model, "typing")
        self.assertEqual(
            {(e["from"], e["to"]) for e in typings},
            {
                ("TestPkg::robot1", "TestPkg::Robot"),
                ("TestPkg::Reqs::Fast", "TestPkg::Reqs::Req"),
                # every part usage node is typed by its def
                ("TestPkg::Robot::drive", "TestPkg::BigMotor"),
                ("TestPkg::Robot::frame", "TestPkg::Chassis"),
                ("TestPkg::Chassis::w", "TestPkg::Wheel"),
            },
        )

    def test_requirement_short_name_doc_and_package(self):
        fast = node(self.model, "Fast")
        self.assertEqual(fast["kind"], "requirement")
        self.assertEqual(fast["shortName"], "R-1")
        self.assertEqual(fast["doc"], "Robot shall be fast.")
        self.assertEqual(fast["package"], "Reqs")

    def test_comments_are_stripped(self):
        text = json.dumps(self.model)
        self.assertNotIn("stall torque", text)

    def test_deferred_comment_about_a_need_is_kept(self):
        # Spec 0098: `comment Name about X /* Deferred: reason */` is the
        # reason a need has no requirement, not a comment that is thrown away.
        model = parse_sysml("""
        package P {
            requirement <'NEED-5'> Fits;
            comment DeferredNeed5 about Fits /* Deferred: Already covered by REQ-1. */
            comment Note1 about Fits /* Just a note. */
        }
        """)
        self.assertEqual(model["warnings"], [])
        need = next(n for n in model["nodes"] if n["name"] == "Fits")
        self.assertEqual(need["deferred"], "Already covered by REQ-1.")
        missing = parse_sysml("""
        package P {
            requirement <'NEED-1'> Warm;
            comment DeferredNeed9 about Missing /* Deferred: No such need. */
        }
        """)
        self.assertTrue(any("unresolved comment target 'Missing'" in w
                            for w in missing["warnings"]))

    def test_quoted_attribute_on_a_requirement_keeps_punctuation(self):
        # A `;` or a brace inside the quotes is part of the value.
        model = parse_sysml("""
        package P {
            requirement <'REQ-1'> Limit {
                attribute verificationMethod = "test";
                attribute rationale = "Stop; keep {the} brace.";
            }
        }
        """)
        self.assertEqual(model["warnings"], [])
        node = next(n for n in model["nodes"] if n["name"] == "Limit")
        self.assertEqual(node["attributes"], [
            'verificationMethod = "test"',
            'rationale = "Stop; keep {the} brace."',
        ])

    def test_satisfy_edge_resolves_requirement_short_name(self):
        sats = edges_of(self.model, "satisfy")
        self.assertEqual(
            [(e["from"], e["to"]) for e in sats],
            [("TestPkg::Motor", "TestPkg::Reqs::Fast")],
        )

    def test_package_path_includes_top_level_package(self):
        self.assertEqual(node(self.model, "Motor")["packagePath"], "TestPkg")
        self.assertEqual(node(self.model, "Fast")["packagePath"], "TestPkg::Reqs")

    def test_def_with_short_name_alias_is_parsed(self):
        # regression test: `requirement def <'ID'> Name { ... }` (short name
        # on the *def*, not a usage) must be recognized like any other def —
        # it was previously silently dropped because RE_PART_DEF had no
        # allowance for the <'...'> alias, and "requirement" being a known
        # keyword meant it failed silently, with no warning
        model = parse_sysml("""
        package P {
            requirement def <'SYS-1'> TopReq {
                doc /* Top-level requirement. */
            }
            part def A { satisfy 'SYS-1'; }
        }
        """)
        req = node(model, "TopReq")
        self.assertEqual(req["kind"], "requirement def")
        self.assertEqual(req["shortName"], "SYS-1")
        self.assertEqual(req["doc"], "Top-level requirement.")
        sats = edges_of(model, "satisfy")
        self.assertEqual([(e["from"], e["to"]) for e in sats],
                         [("P::A", "P::TopReq")])
        self.assertEqual(model["warnings"], [])

    def test_verification_def_verify_edge_resolves_short_name(self):
        # a verification case is its own element (not a requirement) and
        # its `verify` lives in the objective, which is where SysML v2
        # puts it
        model = parse_sysml("""
        package P {
            requirement def <'REQ-CP-003'> OperationWithoutGroundPower;
            part def Device;
            verification def <'VER-CP-003'> InternalElectricalPowerSourceOperatingTime {
                doc /* Bench test of operating time. */
                subject device : Device;
                objective {
                    doc /* Pass at 30 minutes. */
                    verify requirement 'REQ-CP-003';
                }
            }
        }
        """)
        ver = node(model, "InternalElectricalPowerSourceOperatingTime")
        self.assertEqual(ver["kind"], "verification def")
        self.assertEqual(ver["shortName"], "VER-CP-003")
        self.assertEqual(ver["doc"], "Bench test of operating time.")
        vers = edges_of(model, "verify")
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in vers],
            [("P::InternalElectricalPowerSourceOperatingTime",
              "P::OperationWithoutGroundPower", "«verify»")],
        )
        self.assertEqual(model["warnings"], [])

    def test_satisfy_accepts_quoted_short_name(self):
        # `satisfy 'REQ-1';` is the spec-compliant spelling for hyphenated
        # short names (the only form the official parser accepts); it must
        # resolve exactly like the unquoted explorer-dialect form
        model = parse_sysml("""
        package P {
            part def A { satisfy 'R-9'; }
            requirement def Req;
            requirement <'R-9'> Nine : Req;
        }
        """)
        sats = edges_of(model, "satisfy")
        self.assertEqual([(e["from"], e["to"]) for e in sats],
                         [("P::A", "P::Nine")])
        self.assertEqual(model["warnings"], [])


class ConnectionParserTests(unittest.TestCase):
    def test_plain_connect_statement_inside_part_def(self):
        text = """
        package P {
            part def Thing;
            part def Box {
                part a : Thing;
                part b : Thing;
                connect a.x to b.y;
            }
        }
        """
        conns = parse_sysml(text)["connections"]
        self.assertEqual(len(conns), 1)
        self.assertEqual(
            (conns[0]["owner"], conns[0]["from"], conns[0]["to"]),
            ("P::Box", "a.x", "b.y"),
        )

    def test_connection_surfaces_as_connector_edge_between_defs(self):
        # a usage-level connect/connection is really a relationship between
        # the part defs it wires together — it should show up as an
        # ordinary edge too (kind "connector"), so a block definition
        # diagram can render it whenever both defs are in the active View.
        model = parse_sysml("""
        package P {
            part def Pump;
            part def Valve;
            part def Box {
                part pump : Pump;
                part valve : Valve;
                connection flowRate : pump.out to valve.in;
            }
        }
        """)
        conns = edges_of(model, "connector")
        # once between the defs, once between the two usage nodes
        self.assertEqual(
            {(c["from"], c["to"], c["label"]) for c in conns},
            {
                ("P::Pump", "P::Valve", "flowRate · out · in"),
                ("P::Box::pump", "P::Box::valve", "flowRate · out · in"),
            },
        )
        def_edge = [c for c in conns if c["from"] == "P::Pump"][0]
        self.assertEqual(def_edge["fromUsage"], "P::Box::pump")
        self.assertEqual(def_edge["toUsage"], "P::Box::valve")

    def test_connection_doc_is_the_connector_label(self):
        model = parse_sysml("""
        package P {
            part def Pump;
            part def Valve;
            part def Box {
                part pump : Pump;
                part valve : Valve;
                connection flowRate connect pump to valve {
                    doc /* supplies flow (in). */
                }
            }
        }
        """)
        self.assertEqual(model["warnings"], [])
        self.assertEqual(model["connections"][0]["doc"], "supplies flow (in).")
        labels = {edge["label"] for edge in edges_of(model, "connector")}
        self.assertEqual(labels, {"supplies flow (in)."})

    def test_nested_connect_path_is_an_edge_between_the_parts(self):
        # Spec 0096: driveSubsystem.torqueSensor ends on the sensor, not on
        # the subsystem. A port after the last part stays on the label.
        model = parse_sysml("""
        package Bike {
            part def TorqueSensor;
            part def MotorController;
            part def DriveSubsystem {
                part torqueSensor : TorqueSensor;
                part motorController : MotorController;
            }
            part def BatteryPack;
            part def PowerSubsystem {
                part batteryPack : BatteryPack;
            }
            part def BikeArchitecture {
                part driveSubsystem : DriveSubsystem;
                part powerSubsystem : PowerSubsystem;
                connection torque connect driveSubsystem.torqueSensor
                    to driveSubsystem.motorController {
                    doc /* Torque (signal). */
                }
                connection current connect powerSubsystem.batteryPack.out
                    to driveSubsystem.motorController.in;
            }
        }
        """)
        self.assertEqual(model["warnings"], [])
        conns = edges_of(model, "connector")
        pairs = {(c["from"], c["to"], c["label"]) for c in conns}
        self.assertIn(
            ("Bike::TorqueSensor", "Bike::MotorController", "Torque (signal)."),
            pairs,
        )
        self.assertIn(
            ("Bike::DriveSubsystem::torqueSensor",
             "Bike::DriveSubsystem::motorController", "Torque (signal)."),
            pairs,
        )
        self.assertIn(
            ("Bike::BatteryPack", "Bike::MotorController", "current · out · in"),
            pairs,
        )
        ends = {end for edge in conns for end in (edge["from"], edge["to"])}
        self.assertNotIn("Bike::DriveSubsystem", ends)
        self.assertNotIn("Bike::PowerSubsystem", ends)
        typed = next(c for c in conns if c["from"] == "Bike::TorqueSensor")
        self.assertEqual(typed["fromUsage"], "Bike::DriveSubsystem::torqueSensor")
        self.assertEqual(typed["toUsage"], "Bike::DriveSubsystem::motorController")

    def test_three_level_connect_path_ends_on_the_innermost_part(self):
        model = parse_sysml("""
        package Bike {
            part def Sensor;
            part def Board {
                part sensor : Sensor;
            }
            part def Drive {
                part board : Board;
            }
            part def Pack;
            part def Power {
                part pack : Pack;
            }
            part def Whole {
                part drive : Drive;
                part power : Power;
                connect drive.board.sensor to power.pack;
            }
        }
        """)
        self.assertEqual(model["warnings"], [])
        pairs = {(c["from"], c["to"]) for c in edges_of(model, "connector")}
        self.assertIn(("Bike::Sensor", "Bike::Pack"), pairs)
        self.assertIn(("Bike::Board::sensor", "Bike::Power::pack"), pairs)
        self.assertNotIn(("Bike::Drive", "Bike::Power"), pairs)


class UsageNodeTests(unittest.TestCase):
    """Every part usage is an element of its own (`Owner::role`), so two
    usages of the same type are two parts of the owner rather than one
    shared type node."""

    MODEL = """
    package P {
        part def Thermistor;
        part def Controller;
        part def Reservoir {
            part inputTempSensor : Thermistor;
            part outputTempSensor : Thermistor {
                attribute :>> offset = 0.5;
            }
            connection senseBoth
                connect inputTempSensor to outputTempSensor;
        }
    }
    """

    def setUp(self):
        self.model = parse_sysml(self.MODEL)
        self.by_id = {n["id"]: n for n in self.model["nodes"]}

    def test_each_usage_gets_its_own_node(self):
        for role in ("inputTempSensor", "outputTempSensor"):
            n = self.by_id[f"P::Reservoir::{role}"]
            self.assertEqual(n["name"], role)
            self.assertEqual(n["kind"], "part")
            self.assertEqual(n["usageOwner"], "P::Reservoir")
            self.assertEqual(n["usageType"], "Thermistor")

    def test_usage_node_is_composed_by_its_owner_and_typed_by_its_def(self):
        comps = {(e["from"], e["to"], e["label"])
                 for e in edges_of(self.model, "composition")}
        typings = {(e["from"], e["to"])
                   for e in edges_of(self.model, "typing")}
        for role in ("inputTempSensor", "outputTempSensor"):
            usage = f"P::Reservoir::{role}"
            self.assertIn(("P::Reservoir", usage, ""), comps)
            self.assertIn((usage, "P::Thermistor"), typings)
            # the type-level edge stays, tagged with the usage it stands for
            self.assertIn(("P::Reservoir", "P::Thermistor", role), comps)
        tagged = {e["label"]: e.get("usageId")
                  for e in edges_of(self.model, "composition") if e["label"]}
        self.assertEqual(tagged["inputTempSensor"],
                         "P::Reservoir::inputTempSensor")

    def test_attribute_redefinitions_land_on_the_usage_node(self):
        self.assertEqual(
            self.by_id["P::Reservoir::outputTempSensor"]["attributes"],
            ["offset = 0.5"])

    def test_connection_between_two_usages_of_one_type_separates_them(self):
        # both roles are Thermistors, so the def-level edge is a self-loop;
        # the usage-level one actually says which end is which
        conns = {(c["from"], c["to"]) for c in edges_of(self.model, "connector")}
        self.assertIn(("P::Reservoir::inputTempSensor",
                       "P::Reservoir::outputTempSensor"), conns)

    def test_role_names_do_not_pollute_type_resolution(self):
        # two defs may each have a `sensor` role; that must not make the
        # name ambiguous or shadow a def of the same name
        model = parse_sysml("""
        package P {
            part def Thermistor;
            part def A { part sensor : Thermistor; }
            part def B { part sensor : Thermistor; }
        }
        """)
        self.assertEqual(model["warnings"], [])


USE_CASE_SAMPLE = """
package UcPkg {
    part def System;

    actor def Operator {
        doc /* The human operator. */
    }

    actor def Helper;

    use case def Start {
        doc /* Starts the system. */
        subject system : System;
        actor operator : Operator;
        satisfy R-1;
    }

    use case def Stop {
        actor operator : Operator;
    }

    package Reqs {
        requirement def Req;
        requirement <'R-1'> Fast : Req { doc /* Shall start fast. */ }
    }
}
"""

ACTIVITY_SAMPLE = """
package ActPkg {
    part def Alice;
    part def Bob;

    part def Interaction {
        part alice : Alice {
            perform run.stepOne;
        }
        part bob : Bob {
            perform run.stepTwo;
        }

        perform action run {
            action stepOne {
                doc /* Alice does the first thing. */
            }
            action stepTwo {
                doc /* Bob does the second thing. */
            }

            first start;
            then stepOne;
            then stepTwo;
            then done;
        }
    }
}
"""


class UseCaseParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = parse_sysml(USE_CASE_SAMPLE)

    def test_actor_and_use_case_defs_are_nodes(self):
        self.assertEqual(node(self.model, "Operator")["kind"], "actor def")
        self.assertEqual(node(self.model, "Start")["kind"], "use case def")

    def test_use_case_satisfy_edge_resolves(self):
        sats = edges_of(self.model, "satisfy")
        self.assertEqual(
            [(e["from"], e["to"]) for e in sats],
            [("UcPkg::Start", "UcPkg::Reqs::Fast")],
        )

    def test_sample_associations_and_no_warnings(self):
        self.assertEqual(
            {(e["from"], e["to"]) for e in edges_of(self.model, "association")},
            {("UcPkg::Start", "UcPkg::System"),
             ("UcPkg::Start", "UcPkg::Operator"),
             ("UcPkg::Stop", "UcPkg::Operator")},
        )
        self.assertEqual(self.model["warnings"], [])

    def test_use_diagram_dialect_is_no_longer_parsed(self):
        # `use case useDiagram ... for ...` was an explorer-only diagram
        # block (rejected by the official parser); it's skipped like any
        # other known-keyword construct the explorer doesn't render
        model = parse_sysml("""
        package P {
            actor def A;
            use case def U;
            part def Sys;
            use case useDiagram D for Sys {
                actor a : A;
                use case u : U;
                connection c from a to u;
            }
        }
        """)
        self.assertNotIn("ucds", model)
        self.assertEqual(model["warnings"], [])
        self.assertEqual(edges_of(model, "association"), [])
        self.assertEqual({n["name"] for n in model["nodes"]}, {"A", "U", "Sys"})

    def test_nested_actor_and_subject_in_use_case_become_associations(self):
        model = parse_sysml("""
        package P {
            actor def Surgeon;
            actor def Patient;
            part def Device;
            use case def Cooling {
                subject device : Device;
                actor surgeon : Surgeon;
                actor patient : Patient;
            }
        }
        """)
        self.assertEqual(
            {(e["from"], e["to"], e["label"])
             for e in edges_of(model, "association")},
            {
                ("P::Cooling", "P::Device", "device"),
                ("P::Cooling", "P::Surgeon", "surgeon"),
                ("P::Cooling", "P::Patient", "patient"),
            },
        )
        self.assertEqual(model["warnings"], [])

    def test_ref_part_in_use_case_does_not_become_association(self):
        model = parse_sysml("""
        package P {
            part def Surgeon;
            use case def Cooling {
                ref part surgeon : Surgeon;
            }
        }
        """)
        self.assertEqual(edges_of(model, "association"), [])

    def test_actor_in_part_def_does_not_become_association(self):
        # swimlane role on a part/interaction — not a use-case participant
        model = parse_sysml("""
        package P {
            part def Surgeon;
            part def Interaction {
                actor surgeon : Surgeon;
            }
        }
        """)
        self.assertEqual(edges_of(model, "association"), [])

    def test_two_roles_of_the_same_type_give_one_association(self):
        text = """
        package P {
            actor def A;
            use case def U {
                actor first : A;
                actor second : A;
            }
        }
        """
        assocs = edges_of(parse_sysml(text), "association")
        self.assertEqual([(e["from"], e["to"]) for e in assocs], [("P::U", "P::A")])


class ActivityParserTests(unittest.TestCase):
    """`perform action <name> { ... }` swimlane activity blocks (see
    app.py's dialect notes) — the pattern used in the CoolSpine example's
    CoolSpineSystemContext.sysml."""

    @classmethod
    def setUpClass(cls):
        cls.model = parse_sysml(ACTIVITY_SAMPLE)

    def test_activity_resolved_under_owning_def(self):
        acts = self.model["activities"]
        self.assertEqual(len(acts), 1)
        a = acts[0]
        self.assertEqual(a["owner"], "ActPkg::Interaction")
        self.assertEqual(a["name"], "run")

    def test_nested_actions_and_their_docs(self):
        a = self.model["activities"][0]
        self.assertEqual(
            {(x["name"], x["doc"]) for x in a["actions"]},
            {("stepOne", "Alice does the first thing."),
             ("stepTwo", "Bob does the second thing.")},
        )

    def test_succession_chain_kept_in_order_including_start_done(self):
        a = self.model["activities"][0]
        self.assertEqual(a["flow"], ["start", "stepOne", "stepTwo", "done"])

    def test_swimlane_assignment_from_perform_statements(self):
        a = self.model["activities"][0]
        self.assertEqual(
            {(l["role"], l["type"], l["action"]) for l in a["lanes"]},
            {("alice", "Alice", "stepOne"), ("bob", "Bob", "stepTwo")},
        )

    def test_no_activity_when_no_perform_action_block(self):
        self.assertEqual(parse_sysml(SAMPLE)["activities"], [])

    def test_linear_flow_emits_succession_edges(self):
        a = self.model["activities"][0]
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in a["edges"]],
            [("start", "stepOne", ""), ("stepOne", "stepTwo", ""),
             ("stepTwo", "done", "")],
        )

    def test_decide_if_else_branches(self):
        model = parse_sysml("""
        package P {
            part def Interaction {
                perform action go {
                    action yesPath { doc /* Take it. */ }
                    then done;

                    first start;
                    then decide;
                      if yes then yesPath;
                      else done;
                }
            }
        }
        """)
        a = model["activities"][0]
        self.assertEqual(a["decisions"], ["decide"])
        self.assertEqual(
            {(e["from"], e["to"], e["label"]) for e in a["edges"]},
            {
                ("yesPath", "done", ""),
                ("start", "decide", ""),
                ("decide", "yesPath", "yes"),
                ("decide", "done", "no"),
            },
        )
        self.assertIn("decide", a["flow"])
        self.assertIn("yesPath", a["flow"])

    def test_use_case_activity_with_actor_and_subject_lanes(self):
        model = parse_sysml("""
        package P {
            part def Surgeon;
            part def Anesthesiologist;
            part def Device;

            use case def Deliver {
                subject device : Device {
                    perform go.selfCheck;
                    perform go.cool;
                }
                actor surgeon : Surgeon {
                    perform go.decide;
                }
                actor anesthesiologist : Anesthesiologist {
                    perform go.switchOn;
                    perform go.setPoint;
                }

                perform action go {
                    action decide { doc /* Decide. */ }
                    action switchOn { doc /* On. */ }
                    action selfCheck { doc /* Check. */ }
                    action setPoint { doc /* Set. */ }
                    action cool { doc /* Cool. */ }

                    first start;
                    then decide;
                    then switchOn;
                    then selfCheck;
                    then setPoint;
                    then cool;
                    then done;
                }
            }
        }
        """)
        self.assertEqual(len(model["activities"]), 1)
        a = model["activities"][0]
        self.assertEqual(a["owner"], "P::Deliver")
        self.assertEqual(a["name"], "go")
        self.assertEqual(
            a["flow"],
            ["start", "decide", "switchOn", "selfCheck", "setPoint", "cool", "done"],
        )
        self.assertEqual(
            {(l["role"], l["type"], l["action"]) for l in a["lanes"]},
            {
                ("device", "Device", "selfCheck"),
                ("device", "Device", "cool"),
                ("surgeon", "Surgeon", "decide"),
                ("anesthesiologist", "Anesthesiologist", "switchOn"),
                ("anesthesiologist", "Anesthesiologist", "setPoint"),
            },
        )
        # actor/subject swimlanes must not invent composition edges
        self.assertEqual(edges_of(model, "composition"), [])
        # …but inside a use case def they do become associations to the
        # actor/subject types (so the BDD can show who participates)
        self.assertEqual(
            {(e["from"], e["to"], e["label"])
             for e in edges_of(model, "association")},
            {
                ("P::Deliver", "P::Device", "device"),
                ("P::Deliver", "P::Surgeon", "surgeon"),
                ("P::Deliver", "P::Anesthesiologist", "anesthesiologist"),
            },
        )

    def test_ref_part_refers_to_an_instance_owned_elsewhere(self):
        model = parse_sysml("""
        package P {
            part def Surgeon;

            part def Context {
                part surgeon : Surgeon;
            }

            part def Interaction {
                ref part surgeon : Surgeon {
                    perform go.request;
                }

                perform action go {
                    action request { doc /* Request. */ }
                    first start;
                    then request;
                    then done;
                }
            }
        }
        """)
        # only the composing def contributes a usage node, so the surgeon
        # stays a singleton and is not shown twice
        self.assertEqual(
            [n["id"] for n in model["nodes"] if n.get("usageOwner")],
            ["P::Context::surgeon"],
        )
        self.assertNotIn(
            "P::Interaction",
            [e["from"] for e in edges_of(model, "composition")],
        )
        # the reference still carries its swimlane assignment
        act = next(a for a in model["activities"] if a["owner"] == "P::Interaction")
        self.assertEqual(
            [(l["role"], l["type"], l["action"]) for l in act["lanes"]],
            [("surgeon", "Surgeon", "request")],
        )
        self.assertEqual(model["warnings"], [])


class StandardActivityTests(unittest.TestCase):
    """A use case owns its process: perform inside each actor, first/then
    for order, fork/join and decide/merge for control, flow for an item."""

    SAMPLE = """
    package Surgery {
        part def Surgeon;
        part def Nurse;
        use case def PerformSurgery {
            actor surgeon : Surgeon {
                perform 'Assess Patient';
                perform 'Perform Surgery';
            }
            actor nurse : Nurse {
                perform 'Prepare OR';
            }
            action 'Prepare OR';
            action 'Assess Patient';
            action 'Perform Surgery';
            action 'Monitor Vital Signs';
            fork fork1;
            join join1;
            decide decide1;
            merge merge1;
            attribute stable : Boolean;
            first start then 'Prepare OR';
            first 'Prepare OR' then 'Assess Patient';
            first 'Assess Patient' then decide1;
            if stable then 'Perform Surgery';
            else 'Monitor Vital Signs';
            first 'Perform Surgery' then merge1;
            first 'Monitor Vital Signs' then merge1;
            first merge1 then fork1;
            first fork1 then 'Perform Surgery';
            first fork1 then 'Monitor Vital Signs';
            first 'Perform Surgery' then join1;
            first 'Monitor Vital Signs' then join1;
            first join1 then done;
            flow 'Assess Patient'.payload to 'Perform Surgery'.payload;
        }
    }
    """

    def test_lanes_fork_decision_and_flow(self):
        model = parse_sysml(self.SAMPLE)
        self.assertEqual(model["warnings"], [])
        act = model["activities"][0]
        self.assertEqual(act["owner"], "Surgery::PerformSurgery")
        self.assertEqual(act["forks"], ["fork1"])
        self.assertEqual(act["joins"], ["join1"])
        self.assertEqual(act["decisions"], ["decide1"])
        self.assertEqual(act["merges"], ["merge1"])
        edges = {(e["from"], e["to"], e["label"]) for e in act["edges"]}
        self.assertIn(("fork1", "Perform Surgery", ""), edges)
        self.assertIn(("fork1", "Monitor Vital Signs", ""), edges)
        self.assertIn(("decide1", "Perform Surgery", "stable"), edges)
        self.assertIn(("decide1", "Monitor Vital Signs", "no"), edges)
        self.assertEqual(act["flows"][0]["from"], "Assess Patient")
        self.assertEqual(act["flows"][0]["to"], "Perform Surgery")
        self.assertIn(("nurse", "Nurse", "Prepare OR"),
                      {(l["role"], l["type"], l["action"]) for l in act["lanes"]})

    def test_editor_builds_the_surgery_scenario_and_check_is_clean(self):
        from system_explorer.activity_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "surgery.sysml").write_text(
                "package Surgery {\n    use case def PerformSurgery {}\n}\n",
                encoding="utf-8",
            )
            owner = "PerformSurgery"
            steps = [
                {"op": "add-lane", "owner": owner, "name": "Surgeon"},
                {"op": "add-lane", "owner": owner, "name": "Nurse"},
                {"op": "add-lane", "owner": owner, "name": "Anesthesiologist"},
                {"op": "add-action", "owner": owner, "name": "Prepare OR",
                 "lane": "Nurse", "after": "start", "splice": True},
                {"op": "add-action", "owner": owner, "name": "Assess Patient",
                 "lane": "Surgeon", "after": "Prepare OR", "splice": True},
                {"op": "add-action", "owner": owner, "name": "Administer Anesthesia",
                 "lane": "Anesthesiologist", "after": "Assess Patient", "splice": True},
                {"op": "add-fork", "owner": owner, "after": "Administer Anesthesia",
                 "branches": [
                     {"name": "Perform Surgery", "lane": "Surgeon"},
                     {"name": "Monitor Vital Signs", "lane": "Anesthesiologist"},
                 ]},
                {"op": "add-action", "owner": owner, "name": "Request Instrument",
                 "lane": "Surgeon", "after": "Perform Surgery", "splice": True},
                {"op": "add-action", "owner": owner, "name": "Provide Instrument",
                 "lane": "Nurse", "after": "Request Instrument", "splice": True},
                {"op": "add-action", "owner": owner, "name": "Close Incision",
                 "lane": "Surgeon", "after": "join1", "splice": True},
                {"op": "add-action", "owner": owner, "name": "Recover Patient",
                 "lane": "Nurse", "after": "Close Incision", "splice": True},
                {"op": "add-decision", "owner": owner, "after": "Assess Patient",
                 "guard": "stable", "yes": "Administer Anesthesia",
                 "no": "Stabilise Patient", "yesLane": "Anesthesiologist",
                 "noLane": "Surgeon"},
            ]
            for step in steps:
                apply_edit(folder, step)
            text = (folder / "surgery.sysml").read_text(encoding="utf-8")
            self.assertIn("actor surgeon : Surgeon", text)
            self.assertIn("perform 'Perform Surgery'", text)
            self.assertIn("first fork1 then 'Perform Surgery'", text)
            self.assertIn("first fork1 then 'Monitor Vital Signs'", text)
            self.assertIn("if stable then 'Administer Anesthesia'", text)
            self.assertIn("else 'Stabilise Patient'", text)
            self.assertIn("first merge1 then fork1", text)
            self.assertNotIn("perform 'Administer Anesthesia' by", text)
            self.assertNotIn("activity def", text)
            model = parse_sysml(text)
            self.assertEqual(model["warnings"], [])
            edges = {(e["from"], e["to"]) for e in model["activities"][0]["edges"]}
            self.assertIn(("merge1", "fork1"), edges)
            self.assertNotIn(("Administer Anesthesia", "fork1"), edges)
            env = dict(os.environ, PYTHONPATH=str(SRC))
            out = subprocess.run(
                [sys.executable, "-m", "system_explorer", str(folder), "--check"],
                capture_output=True, text=True, timeout=30, env=env,
            )
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_editor_asks_when_the_lane_is_missing(self):
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "surgery.sysml").write_text(
                "package Surgery {\n    use case def PerformSurgery {}\n}\n",
                encoding="utf-8",
            )
            with self.assertRaises(ActivityEditError) as ctx:
                apply_edit(folder, {
                    "op": "add-action", "owner": "PerformSurgery",
                    "name": "Prepare OR",
                })
            self.assertIn("Who does", str(ctx.exception))
            self.assertNotIn("perform", (folder / "surgery.sysml").read_text())

    def test_http_edit_writes_the_file_and_rejects_a_vague_step(self):
        text = "package Surgery {\n    use case def PerformSurgery {}\n}\n"
        srv = ServerFixture(text, views={})
        try:
            created = json.loads(srv.post("/api/activity", {
                "op": "add-action", "owner": "PerformSurgery",
                "name": "Prepare OR", "lane": "Nurse",
                "after": "start", "splice": True,
            }))
            self.assertTrue(created["ok"])
            written = (srv.folder / "model.sysml").read_text(encoding="utf-8")
            self.assertIn("perform 'Prepare OR'", written)
            self.assertIn("part def Nurse", written)
            snaps = created["snapshots"]
            self.assertEqual([s["name"] for s in snaps], ["model.sysml"])
            self.assertNotIn("Prepare OR", snaps[0]["before"])
            self.assertIn("perform 'Prepare OR'", snaps[0]["after"])
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                srv.post("/api/activity", {
                    "op": "add-action", "owner": "PerformSurgery",
                    "name": "Next step",
                })
            self.assertEqual(ctx.exception.code, 400)
            body = json.loads(ctx.exception.read().decode())
            self.assertIn("Who does", body["error"])
        finally:
            srv.close()


class ActivityDirectEditTests(unittest.TestCase):
    """Click, drag, and arrow-insert on a swimlane activity. See spec 0006.

    The gestures post the same /api/activity ops the diagram uses, and
    Undo posts restore_files with the snapshot from that response.
    """

    LINEAR = """
    package Clinic {
        part def Nurse;
        part def Surgeon;
        use case def Treat {
            doc /* A visit */
            actor nurse : Nurse {
                perform Prepare;
            }
            actor surgeon : Surgeon {
                perform Assess;
            }
            action Prepare;
            action Assess;
            first start then Prepare;
            first Prepare then Assess;
            first Assess then done;
        }
    }
    """

    DECISION = """
    package Clinic {
        part def Nurse;
        part def Surgeon;
        use case def Treat {
            doc /* A visit */
            actor nurse : Nurse {
                perform Prepare;
                perform Recover;
            }
            actor surgeon : Surgeon {
                perform Assess;
                perform TreatPatient;
                perform 'Call Help';
            }
            action Prepare;
            action Assess {
                out item payload;
            }
            action TreatPatient {
                in item payload;
            }
            action 'Call Help';
            action Recover;
            decide decide1;
            merge merge1;
            attribute stable : Boolean;
            first start then Prepare;
            first Prepare then Assess;
            first Assess then decide1;
            if stable then TreatPatient;
            else 'Call Help';
            first TreatPatient then merge1;
            first 'Call Help' then merge1;
            first merge1 then Recover;
            first Recover then done;
            flow Assess.payload to TreatPatient.payload;
        }
    }
    """

    FORK = """
    package Clinic {
        part def Nurse;
        part def Surgeon;
        use case def Treat {
            actor nurse : Nurse {
                perform Prepare;
                perform Monitor;
            }
            actor surgeon : Surgeon {
                perform Cut;
                perform Recover;
            }
            action Prepare;
            action Cut;
            action Monitor;
            action Recover;
            fork fork1;
            join join1;
            first start then Prepare;
            first Prepare then fork1;
            first fork1 then Cut;
            first fork1 then Monitor;
            first Cut then join1;
            first Monitor then join1;
            first join1 then Recover;
            first Recover then done;
        }
    }
    """

    def edit(self, text, *commands):
        from system_explorer.activity_edit import apply_edit
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        path = folder / "treat.sysml"
        path.write_text(text, encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        results = [apply_edit(folder, command) for command in commands]
        written = path.read_text(encoding="utf-8")
        model = parse_sysml(written)
        return folder, before, written, model, results

    def edges(self, model):
        self.assertEqual(model["warnings"], [], model["warnings"])
        act = model["activities"][0]
        return {(e["from"], e["to"], e["label"]) for e in act["edges"]}

    def actor_body(self, text, role):
        match = re.search(
            rf"actor {role} : \w+ \{{([^}}]*)\}}", text)
        self.assertIsNotNone(match, text)
        return match.group(1)

    def test_rename_updates_successions_performs_and_flows(self):
        _folder, _before, text, model, _results = self.edit(self.DECISION, {
            "op": "rename", "owner": "Treat",
            "name": "Assess", "newName": "Examine",
        })
        self.assertNotIn("Assess", text)
        self.assertIn("action Examine", text)
        self.assertIn("perform Examine", self.actor_body(text, "surgeon"))
        self.assertIn("first Prepare then Examine", text)
        self.assertIn("first Examine then decide1", text)
        self.assertIn("flow Examine.payload to TreatPatient.payload", text)
        self.assertIn("A visit", text)
        self.assertNotIn("activity", text)
        edges = self.edges(model)
        self.assertIn(("Prepare", "Examine", ""), edges)
        self.assertIn(("Examine", "decide1", ""), edges)
        self.assertIn(("decide1", "TreatPatient", "stable"), edges)
        self.assertEqual(model["activities"][0]["flows"][0]["from"], "Examine")

    def test_delete_last_step_of_a_lane_keeps_the_lane(self):
        # Spec 0041: deleting a stakeholder's only step left the old
        # `actor { perform ... }` block in the file (a perform of a step
        # that no longer exists), at column 0 and ahead of the other actors.
        _folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "delete", "owner": "Treat", "name": "Assess",
        })
        self.assertNotIn("Assess", text)
        self.assertIn("        actor surgeon : Surgeon;", text)
        self.assertLess(text.index("actor nurse"), text.index("actor surgeon"))
        self.assertIn("            perform Prepare;", self.actor_body(text, "nurse"))
        self.assertIn("        doc /* A visit */", text)
        self.assertEqual(self.edges(model), {
            ("start", "Prepare", ""), ("Prepare", "done", ""),
        })
        roles = [lane["role"] for lane in model["activities"][0]["lanes"]]
        self.assertEqual(roles[:2], ["nurse", "surgeon"])

    def test_remove_lane_drops_an_empty_stakeholder(self):
        # Spec 0090: a lane header click offers Remove stakeholder.
        _folder, _before, text, model, results = self.edit(self.LINEAR, {
            "op": "delete", "owner": "Treat", "name": "Assess",
        }, {
            "op": "remove-lane", "owner": "Treat", "name": "Surgeon",
        })
        self.assertNotIn("actor surgeon", text)
        self.assertIn("part def Surgeon;", text)
        self.assertIn("            perform Prepare;", self.actor_body(text, "nurse"))
        roles = [lane["role"] for lane in model["activities"][0]["lanes"]]
        self.assertEqual(roles, ["nurse"])
        self.assertEqual(model["warnings"], [], model["warnings"])
        self.assertIn("Removed the Surgeon lane", results[-1]["message"])

    def test_remove_lane_refuses_a_lane_with_a_step(self):
        # Spec 0090: only a stakeholder with no activity assigned goes.
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "treat.sysml"
            path.write_text(self.LINEAR, encoding="utf-8")
            with self.assertRaises(ActivityEditError) as caught:
                apply_edit(Path(tmp), {
                    "op": "remove-lane", "owner": "Treat", "name": "Surgeon",
                })
            self.assertIn("no activity is assigned", str(caught.exception))
            self.assertEqual(path.read_text(encoding="utf-8"), self.LINEAR)

    def test_step_in_a_new_lane_defines_the_person_once(self):
        # Spec 0041: a step added to a lane nobody had yet wrote
        # `part def Visitor;` twice.
        _folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "add-action", "owner": "Treat", "name": "Wave",
            "lane": "Visitor", "after": "Assess",
        })
        self.assertEqual(text.count("part def Visitor;"), 1, text)
        self.assertEqual(model["warnings"], [], model["warnings"])

    def test_apostrophe_in_a_step_name_is_dropped_consistently(self):
        # q() cannot write an apostrophe inside a quoted name; the name
        # checked and reported is now the one written, so a later edit that
        # uses the name as typed finds the step.
        _folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "rename", "owner": "Treat",
            "name": "Assess", "newName": "Surgeon's check",
        }, {
            "op": "add-action", "owner": "Treat", "name": "Close",
            "lane": "Surgeon", "after": "Surgeon's check",
        })
        self.assertIn("action 'Surgeons check';", text)
        self.assertIn("first 'Surgeons check' then Close;", text)
        names = [a["name"] for a in model["activities"][0]["actions"]]
        self.assertIn("Surgeons check", names)

    def test_add_flow_is_refused(self):
        # Spec 0031: item flows are not offered. The op is unknown and the
        # file is left as it was; the flow already in the model stays.
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "treat.sysml"
            path.write_text(self.DECISION, encoding="utf-8")
            with self.assertRaises(ActivityEditError) as ctx:
                apply_edit(folder, {
                    "op": "add-flow", "owner": "Treat",
                    "source": "Prepare", "target": "Recover",
                })
            self.assertIn("Unknown edit 'add-flow'", str(ctx.exception))
            self.assertEqual(path.read_text(encoding="utf-8"), self.DECISION)
        from assistant import agent
        tool = next(t for t in agent.TOOLS
                    if t["function"]["name"] == "edit_activity")
        params = tool["function"]["parameters"]["properties"]
        self.assertNotIn("add-flow", params["op"]["enum"])
        self.assertNotIn("item", params)

    def test_rename_refuses_a_name_already_on_the_diagram(self):
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "treat.sysml"
            path.write_text(self.DECISION, encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            with self.assertRaises(ActivityEditError) as ctx:
                apply_edit(folder, {
                    "op": "rename", "owner": "Treat",
                    "name": "Assess", "newName": "TreatPatient",
                })
            self.assertIn("already on the diagram", str(ctx.exception))
            with self.assertRaises(ActivityEditError):
                apply_edit(folder, {
                    "op": "rename", "owner": "Treat",
                    "name": "Assess", "newName": "decide1",
                })
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_move_lane_moves_perform_and_keeps_successions(self):
        before_edges = self.edges(parse_sysml(self.DECISION))
        _folder, _before, text, model, _results = self.edit(self.DECISION, {
            "op": "move-lane", "owner": "Treat",
            "name": "Prepare", "lane": "Surgeon",
        })
        self.assertNotIn("Prepare", self.actor_body(text, "nurse"))
        self.assertIn("perform Recover", self.actor_body(text, "nurse"))
        self.assertIn("perform Prepare", self.actor_body(text, "surgeon"))
        self.assertLess(text.index("actor nurse"), text.index("actor surgeon"))
        self.assertEqual(self.edges(model), before_edges)
        self.assertNotIn("activity", text)

    def test_move_lane_keeps_an_empty_stakeholder(self):
        _folder, _before, text, model, _results = self.edit(
            self.LINEAR,
            {"op": "move-lane", "owner": "Treat", "name": "Prepare", "lane": "Surgeon"},
        )
        self.assertIn("actor nurse : Nurse;", text)
        self.assertNotIn("actor nurse : Nurse {", text)
        self.assertIn("perform Prepare", self.actor_body(text, "surgeon"))
        self.assertIn(("start", "Prepare", ""), self.edges(model))
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with self.assertRaises(ActivityEditError) as ctx:
            apply_edit(_folder, {
                "op": "move-lane", "owner": "Treat",
                "name": "Prepare", "lane": "Anesthesiologist",
            })
        self.assertIn("no lane", str(ctx.exception))

    def test_reorder_splices_the_step_into_the_new_succession(self):
        _folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "reorder", "owner": "Treat", "name": "Prepare",
            "source": "Assess", "target": "done",
        })
        self.assertEqual(self.edges(model), {
            ("start", "Assess", ""),
            ("Assess", "Prepare", ""),
            ("Prepare", "done", ""),
        })
        self.assertIn("first start then Assess", text)
        self.assertIn("first Assess then Prepare", text)
        self.assertIn("first Prepare then done", text)
        self.assertNotIn("activity", text)

    def test_reorder_can_cross_a_decision_without_touching_it(self):
        _folder, _before, text, model, _results = self.edit(self.DECISION, {
            "op": "reorder", "owner": "Treat", "name": "Prepare",
            "source": "Recover", "target": "done",
        })
        edges = self.edges(model)
        self.assertIn(("start", "Assess", ""), edges)
        self.assertIn(("Recover", "Prepare", ""), edges)
        self.assertIn(("Prepare", "done", ""), edges)
        self.assertNotIn(("start", "Prepare", ""), edges)
        self.assertIn(("Assess", "decide1", ""), edges)
        self.assertIn(("decide1", "TreatPatient", "stable"), edges)
        self.assertIn(("decide1", "Call Help", "no"), edges)
        self.assertIn(("TreatPatient", "merge1", ""), edges)
        self.assertIn(("Call Help", "merge1", ""), edges)
        self.assertIn(("merge1", "Recover", ""), edges)
        self.assertIn("A visit", text)

    def test_reorder_refuses_a_decision_branch_and_a_guarded_arrow(self):
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "treat.sysml"
            path.write_text(self.DECISION, encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            refused = [
                {"op": "reorder", "owner": "Treat", "name": "TreatPatient",
                 "source": "start", "target": "Prepare"},
                {"op": "reorder", "owner": "Treat", "name": "Prepare",
                 "source": "decide1", "target": "TreatPatient"},
                {"op": "reorder", "owner": "Treat", "name": "Prepare",
                 "source": "TreatPatient", "target": "merge1"},
                {"op": "reorder", "owner": "Treat", "name": "Call Help",
                 "source": "merge1", "target": "Recover"},
            ]
            for command in refused:
                with self.subTest(command=command):
                    with self.assertRaises(ActivityEditError) as ctx:
                        apply_edit(folder, command)
                    self.assertEqual(
                        str(ctx.exception),
                        "That move would break the branch structure.",
                    )
                    self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_reorder_refuses_a_fork_branch(self):
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "treat.sysml"
            path.write_text(self.FORK, encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            for command in (
                {"op": "reorder", "owner": "Treat", "name": "Cut",
                 "source": "Recover", "target": "done"},
                {"op": "reorder", "owner": "Treat", "name": "Prepare",
                 "source": "Cut", "target": "join1"},
                {"op": "reorder", "owner": "Treat", "name": "Monitor",
                 "source": "start", "target": "Prepare"},
            ):
                with self.subTest(name=command["name"], target=command["target"]):
                    with self.assertRaises(ActivityEditError) as ctx:
                        apply_edit(folder, command)
                    self.assertIn("branch structure", str(ctx.exception))
            self.assertEqual(path.read_text(encoding="utf-8"), before)
            apply_edit(folder, {
                "op": "reorder", "owner": "Treat", "name": "Prepare",
                "source": "Recover", "target": "done",
            })
            model = parse_sysml(path.read_text(encoding="utf-8"))
            edges = self.edges(model)
            self.assertIn(("start", "fork1", ""), edges)
            self.assertIn(("Recover", "Prepare", ""), edges)
            self.assertIn(("Prepare", "done", ""), edges)
            self.assertIn(("fork1", "Cut", ""), edges)
            self.assertIn(("fork1", "Monitor", ""), edges)
            self.assertIn(("Cut", "join1", ""), edges)
            self.assertIn(("join1", "Recover", ""), edges)

    def test_insert_activity_splices_a_step_and_keeps_a_guard(self):
        _folder, _before, text, model, _results = self.edit(self.DECISION, {
            "op": "insert-action", "owner": "Treat", "name": "Wash Hands",
            "source": "decide1", "target": "TreatPatient", "lane": "Surgeon",
        })
        self.assertIn("action 'Wash Hands'", text)
        self.assertIn("perform 'Wash Hands'", self.actor_body(text, "surgeon"))
        self.assertIn("if stable then 'Wash Hands'", text)
        self.assertIn("first 'Wash Hands' then TreatPatient", text)
        self.assertIn("else 'Call Help'", text)
        edges = self.edges(model)
        self.assertIn(("decide1", "Wash Hands", "stable"), edges)
        self.assertIn(("Wash Hands", "TreatPatient", ""), edges)
        self.assertNotIn(("decide1", "TreatPatient", "stable"), edges)
        self.assertNotIn("activity", text)

    def test_insert_activity_defaults_to_the_source_lane(self):
        _folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "insert-action", "owner": "Treat", "name": "Greet",
            "source": "Prepare", "target": "Assess",
        })
        self.assertIn("perform Greet", self.actor_body(text, "nurse"))
        self.assertNotIn("Greet", self.actor_body(text, "surgeon"))
        self.assertEqual(self.edges(model), {
            ("start", "Prepare", ""),
            ("Prepare", "Greet", ""),
            ("Greet", "Assess", ""),
            ("Assess", "done", ""),
        })

    def test_insert_decision_matches_the_decision_tool(self):
        folder, _before, text, model, _results = self.edit(self.LINEAR, {
            "op": "insert-decision", "owner": "Treat",
            "source": "Assess", "target": "done",
        })
        self.assertIn("decide decide1", text)
        self.assertIn("merge merge1", text)
        self.assertIn("attribute yes : Boolean", text)
        self.assertIn("action Yes", text)
        self.assertIn("action No", text)
        self.assertIn("if yes then Yes", text)
        self.assertIn("else No", text)
        self.assertIn("first Assess then decide1", text)
        self.assertIn("first Yes then merge1", text)
        self.assertIn("first No then merge1", text)
        self.assertIn("first merge1 then done", text)
        self.assertIn("perform Yes", self.actor_body(text, "surgeon"))
        self.assertIn("perform No", self.actor_body(text, "surgeon"))
        self.assertNotIn("activity", text)
        edges = self.edges(model)
        self.assertIn(("decide1", "Yes", "yes"), edges)
        self.assertIn(("decide1", "No", "no"), edges)
        self.assertIn(("merge1", "done", ""), edges)
        self.assertNotIn(("Assess", "done", ""), edges)
        env = dict(os.environ, PYTHONPATH=str(SRC))
        out = subprocess.run(
            [sys.executable, "-m", "system_explorer", str(folder), "--check"],
            capture_output=True, text=True, timeout=30, env=env,
        )
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        from system_explorer.activity_edit import ActivityEditError, apply_edit
        with self.assertRaises(ActivityEditError) as ctx:
            apply_edit(folder, {
                "op": "insert-decision", "owner": "Treat",
                "source": "decide1", "target": "Yes",
            })
        self.assertIn("guarded", str(ctx.exception))

    def test_viewer_keeps_the_activity_bar_and_offers_direct_edits(self):
        page = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        for label in ("Add stakeholder", "New activity", ">Rename<",
                      ">Decision<", ">Fork<"):
            self.assertIn(label, page)
        # Spec 0031: no item flows on the activity bar or on the canvas.
        self.assertNotIn("Item flow", page)
        self.assertNotIn("actFlowBtn", page)
        self.assertNotIn('op: "add-flow"', page)
        self.assertNotIn("itemflow", page)
        self.assertIn('id="edgePopover"', page)
        self.assertIn("Insert activity", page)
        self.assertIn("Insert decision", page)
        self.assertIn('op: "move-lane"', page)
        self.assertIn('op: "reorder"', page)
        self.assertIn('op: "insert-action"', page)
        self.assertIn('op: "insert-decision"', page)
        self.assertIn('id="insertMark"', page)

    def test_http_undo_of_each_direct_edit(self):
        cases = [
            ("rename", {
                "op": "rename", "owner": "Treat",
                "name": "Assess", "newName": "Examine",
            }, "Examine"),
            ("move-lane", {
                "op": "move-lane", "owner": "Treat",
                "name": "Prepare", "lane": "Surgeon",
            }, "perform Prepare"),
            ("reorder", {
                "op": "reorder", "owner": "Treat", "name": "Prepare",
                "source": "Assess", "target": "done",
            }, "first Assess then Prepare"),
            ("insert-action", {
                "op": "insert-action", "owner": "Treat", "name": "Greet",
                "source": "Prepare", "target": "Assess", "lane": "Nurse",
            }, "perform Greet"),
            ("insert-decision", {
                "op": "insert-decision", "owner": "Treat",
                "source": "Assess", "target": "done", "lane": "Surgeon",
            }, "decide decide1"),
        ]
        for name, command, needle in cases:
            with self.subTest(name=name):
                srv = ServerFixture(text=self.LINEAR, views={})
                try:
                    before = (srv.folder / "model.sysml").read_text(encoding="utf-8")
                    created = json.loads(srv.post("/api/activity", command))
                    self.assertTrue(created["ok"], created)
                    self.assertTrue(created["snapshots"])
                    written = (srv.folder / "model.sysml").read_text(encoding="utf-8")
                    self.assertIn(needle, written)
                    self.assertNotEqual(written, before)
                    self.assertEqual(
                        [snap["before"] for snap in created["snapshots"]],
                        [before],
                    )
                    restored = json.loads(srv.post("/api/model/edit", {
                        "action": "restore_files",
                        "files": [
                            {"name": snap["name"], "text": snap["before"]}
                            for snap in created["snapshots"]
                        ],
                    }))
                    self.assertTrue(restored["ok"], restored)
                    # restore_files keeps a trailing newline; the model text
                    # is the snapshot from before the edit.
                    self.assertEqual(
                        (srv.folder / "model.sysml").read_text(encoding="utf-8").strip(),
                        before.strip(),
                    )
                finally:
                    srv.close()


class ValidationTests(unittest.TestCase):
    """Parser validation warnings: syntax trouble, name collisions, and
    unresolved references are reported under model["warnings"] instead of
    being dropped silently."""

    def warnings_of(self, text):
        return parse_sysml(text)["warnings"]

    def test_clean_model_has_no_warnings(self):
        self.assertEqual(parse_sysml(SAMPLE)["warnings"], [])

    def test_cross_package_name_collision_warns(self):
        w = self.warnings_of(
            "package A { part def M; } package B { part def M; }")
        self.assertEqual(len(w), 1)
        self.assertIn("ambiguous name 'M'", w[0])
        self.assertIn("A::M", w[0])
        self.assertIn("B::M", w[0])

    def test_short_name_collision_warns(self):
        w = self.warnings_of("""
        package P {
            requirement def Req;
            requirement <'R-1'> A : Req;
            requirement <'R-1'> B : Req;
        }
        """)
        self.assertTrue(any("ambiguous short name 'R-1'" in x for x in w), w)

    def test_duplicate_element_warns(self):
        w = self.warnings_of("package A { part def M; part def M; }")
        self.assertEqual(len(w), 1)
        self.assertIn("duplicate element 'A::M'", w[0])

    def test_qualified_reference_resolves_exactly_despite_collision(self):
        model = parse_sysml("""
        package A { part def M; }
        package B { part def M; part def K :> B::M; }
        """)
        specs = edges_of(model, "specialization")
        self.assertEqual([(e["from"], e["to"]) for e in specs],
                         [("B::K", "B::M")])

    def test_unresolved_satisfy_warns_and_drops_edge(self):
        model = parse_sysml("package P { part def A { satisfy NOPE; } }")
        self.assertEqual(edges_of(model, "satisfy"), [])
        self.assertEqual(len(model["warnings"]), 1)
        self.assertIn("unresolved satisfy target 'NOPE' (from P::A)",
                      model["warnings"][0])

    def test_unresolved_specialization_warns(self):
        w = self.warnings_of("package P { part def A :> Ghost; }")
        self.assertTrue(
            any("unresolved specialization target 'Ghost'" in x for x in w), w)

    def test_typo_keyword_warns_as_unrecognized(self):
        w = self.warnings_of("package P { part def A { atribute x : Real; } }")
        self.assertEqual(len(w), 1)
        self.assertIn("unrecognized statement", w[0])
        self.assertIn("atribute x : Real", w[0])

    def test_known_but_unrendered_constructs_stay_silent(self):
        # constraints, states, subjects, ... are valid SysML the tool
        # doesn't render — skipping them is not a validation problem
        w = self.warnings_of("""
        package P {
            part def A {
                subject : A;
                constraint c { x > 1 }
                state def Off;
                perform action go;
            }
        }
        """)
        self.assertEqual(w, [])

    def test_unclosed_brace_warns(self):
        w = self.warnings_of("package P { part def A {")
        self.assertTrue(any("unclosed '{'" in x for x in w), w)

    def test_unexpected_closing_brace_warns_with_line(self):
        w = self.warnings_of("package P { }\n}")
        self.assertEqual(len(w), 1)
        self.assertIn("unexpected '}' at line 2", w[0])

    def test_warnings_prefixed_with_file_name(self):
        w = parse_models(
            ["package P { part def A { satisfy NOPE; } }",
             "package Q { blob X; }"],
            names=["arch.sysml", "reqs.sysml"],
        )["warnings"]
        self.assertTrue(any(x.startswith("reqs.sysml: unrecognized") for x in w), w)
        # resolution happens after the merge, so unresolved-reference
        # warnings are model-level (no file prefix) but name the source id
        self.assertTrue(
            any("unresolved satisfy target 'NOPE' (from P::A)" in x for x in w), w)


class MultiFileTests(unittest.TestCase):
    ARCH = "package Arch { part def Frame { satisfy O-1; } }"
    REQS = """
    package OtherReqs {
        requirement def OReq;
        requirement <'O-1'> Light : OReq { doc /* Shall be light. */ }
    }
    """

    def test_cross_file_satisfy_resolves_after_merge(self):
        model = parse_models([self.ARCH, self.REQS])
        self.assertEqual(model["package"], "Arch + OtherReqs")
        sats = edges_of(model, "satisfy")
        self.assertEqual(
            [(e["from"], e["to"]) for e in sats],
            [("Arch::Frame", "OtherReqs::Light")],
        )

    def test_unresolved_satisfy_is_dropped_not_fatal(self):
        model = parse_models([self.ARCH])  # requirements file not loaded
        self.assertEqual(edges_of(model, "satisfy"), [])


class CliFolderTests(unittest.TestCase):
    """The CLI takes a folder, not explicit file paths: every .sysml file
    directly inside it (not recursive) is merged into one model."""

    def run_print(self, folder):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        return subprocess.run(
            [sys.executable, "-m", "system_explorer", str(folder), "--print"],
            capture_output=True, text=True, timeout=30, env=env,
        )

    def test_print_merges_all_sysml_files_in_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.sysml").write_text(MultiFileTests.ARCH, encoding="utf-8")
            (Path(d) / "b.sysml").write_text(MultiFileTests.REQS, encoding="utf-8")
            out = self.run_print(d)
            self.assertEqual(out.returncode, 0, out.stderr)
            model = json.loads(out.stdout)
            names = {n["name"] for n in model["nodes"]}
            self.assertEqual(names, {"Frame", "OReq", "Light"})

    def test_subfolder_sysml_files_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "top.sysml").write_text(MultiFileTests.ARCH, encoding="utf-8")
            nested = Path(d) / "nested"
            nested.mkdir()
            (nested / "deep.sysml").write_text(MultiFileTests.REQS, encoding="utf-8")
            out = self.run_print(d)
            model = json.loads(out.stdout)
            names = {n["name"] for n in model["nodes"]}
            self.assertEqual(names, {"Frame"})

    def test_empty_folder_errors_out(self):
        with tempfile.TemporaryDirectory() as d:
            out = self.run_print(d)
            self.assertNotEqual(out.returncode, 0)

    def run_check(self, folder):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        return subprocess.run(
            [sys.executable, "-m", "system_explorer", str(folder), "--check"],
            capture_output=True, text=True, timeout=30, env=env,
        )

    def test_check_passes_clean_model(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "m.sysml").write_text(SAMPLE, encoding="utf-8")
            out = self.run_check(d)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("no warnings", out.stdout)

    def test_check_reports_warnings_and_fails(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "m.sysml").write_text(
                "package P { part def A { satisfy NOPE; } }", encoding="utf-8")
            out = self.run_check(d)
            self.assertEqual(out.returncode, 1)
            self.assertIn("unresolved satisfy target 'NOPE'", out.stdout)
            self.assertIn("1 warning(s)", out.stderr)

    def test_missing_folder_errors_out(self):
        out = self.run_print("no_such_folder_xyz")
        self.assertNotEqual(out.returncode, 0)


@unittest.skipUnless(
    os.environ.get("SYSML_OFFICIAL_CHECK_TEST"),
    "set SYSML_OFFICIAL_CHECK_TEST=1 to run the official-parser test "
    "(kernel startup can take many minutes)")
@unittest.skipUnless(shutil.which("conda"), "conda not found; skipping official-parser test")
class OfficialParserCheckTests(unittest.TestCase):
    """official_check.py drives the OMG pilot implementation (the reference
    SysML v2 parser) through its Jupyter kernel, expected in a conda env
    named "sysml" (see docs/validation.md, "Setting up the validation parsers").
    Opt-in via SYSML_OFFICIAL_CHECK_TEST=1 because kernel startup
    (standard-library loading, antivirus scanning) can take 10+ minutes —
    too slow for the default suite; skips anyway when conda or the env is
    missing."""

    # run by file path: it imports nothing from the package, so the conda
    # env doesn't need system_explorer installed for this test
    SCRIPT = str(SRC / "system_explorer" / "official_check.py")

    @classmethod
    def setUpClass(cls):
        # resolve the env's python via a short-lived `conda run` probe, then
        # invoke it DIRECTLY for the real check: a long-running `conda run`
        # never drains the kernel JVM's console output, the pipe fills, and
        # the whole run deadlocks (observed twice, 30-minute hangs)
        conda = shutil.which("conda")
        probe = subprocess.run(
            [conda, "run", "-n", "sysml", "python", "-c",
             "import jupyter_client, sys; print(sys.executable)"],
            capture_output=True, text=True, timeout=120,
        )
        if probe.returncode != 0 or not probe.stdout.strip():
            raise unittest.SkipTest(
                "conda env 'sysml' with the official kernel not found")
        cls.python = probe.stdout.strip().splitlines()[-1]

    def test_reference_diagnostics_per_file_and_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            # "block" is SysML v1 — the official grammar must reject it
            (Path(d) / "bad.sysml").write_text(
                "package Q { block B; }", encoding="utf-8")
            (Path(d) / "good.sysml").write_text(
                "package P { part def A; }", encoding="utf-8")
            out = subprocess.run(
                [self.python, self.SCRIPT, d],
                capture_output=True, text=True, timeout=1800,
            )
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("good.sysml: OK", out.stdout)
        self.assertIn("bad.sysml", out.stdout)
        self.assertIn("ERROR", out.stdout + out.stderr)


class ValidatorModuleTests(unittest.TestCase):
    """The two external-parser validators ship inside the package and run
    as modules (`python -m system_explorer.<name>`), so a model repo only
    needs the package installed. Their real checks need Node.js + the JamieD
    extension, or the OMG kernel; these tests cover what runs without."""

    def run_module(self, name, *args):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        return subprocess.run(
            [sys.executable, "-m", f"system_explorer.{name}", *args],
            capture_output=True, text=True, timeout=60, env=env,
        )

    def test_jamied_check_without_arguments_prints_usage(self):
        out = self.run_module("jamied_check")
        self.assertEqual(out.returncode, 2)
        self.assertIn("python -m system_explorer.jamied_check", out.stderr)

    def test_official_check_help_runs_without_jupyter(self):
        out = self.run_module("official_check", "--help")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("folder", out.stdout)

    def test_jamied_check_fails_only_on_errors(self):
        from system_explorer.jamied_check import _extract_diags
        # soft warnings (e.g. unused-definition false positives) don't fail
        self.assertEqual(_extract_diags({"valid": True, "semanticIssues": [
            {"severity": "warning", "message": "unused"}]}), [])
        self.assertEqual(
            _extract_diags({"syntaxErrors": [{"message": "bad", "line": 3}]}),
            [{"message": "bad", "line": 3, "severity": "error"}])
        self.assertEqual(len(_extract_diags({"valid": False})), 1)


_AUTO_VIEWS = object()  # sentinel: auto-seed one "Default" view with every element


class ServerFixture:
    """Serves a model from every .sysml file in a temp folder, on an
    ephemeral port.

    By default seeds a single View (id "default") containing every element
    parsed from `text`/`extra`, mirroring what the real server bootstraps on
    first launch — most tests just want *something* on the canvas. Pass
    `views={}` for an empty <folder>/views/ (e.g. to test the bootstrap
    itself), or `views={id: content, ...}` for specific View content.
    """

    def __init__(self, text=SAMPLE, extra=None, views=_AUTO_VIEWS):
        self.dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.dir.name)
        self.model_path = self.folder / "model.sysml"
        self.model_path.write_text(text, encoding="utf-8")
        if extra is not None:
            (self.folder / "extra.sysml").write_text(extra, encoding="utf-8")
        self.layout_path = self.folder / "layout.json"
        self.views_dir = self.folder / "views"

        if views is _AUTO_VIEWS:
            texts = [text] + ([extra] if extra is not None else [])
            elements = [n["id"] for n in parse_models(texts)["nodes"]]
            views = {"default": {"name": "Default", "elements": elements,
                                  "nodes": {}, "hiddenEdges": [], "view": None,
                                  "options": {}}}
        if views:
            self.views_dir.mkdir(parents=True, exist_ok=True)
            for view_id, content in views.items():
                (self.views_dir / f"{view_id}.json").write_text(
                    json.dumps(content), encoding="utf-8"
                )

        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.folder, self.layout_path)
        )
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=10) as r:
            return r.read().decode("utf-8")

    def get_raw(self, path):
        with urllib.request.urlopen(self.url + path, timeout=10) as r:
            return r.status, r.headers, r.read()

    def post(self, path, data):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read().decode("utf-8")

    def put(self, path, data):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read().decode("utf-8")

    def delete(self, path):
        req = urllib.request.Request(self.url + path, method="DELETE")
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read().decode("utf-8")

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def test_root_serves_viewer(self):
        self.assertIn("<svg", self.srv.get("/"))

    def test_toolbar_has_projects_and_no_example_button(self):
        page = self.srv.get("/")
        self.assertIn('id="projectsBtn"', page)
        self.assertIn('id="unlockForm"', page)
        self.assertIn(">Projects<", page)
        # Spec 0053: the examples are in the Projects menu, which the page
        # fills from /api/projects. There is no Example button or menu.
        for gone in ('id="exampleBtn"', 'id="exampleMenu"', 'id="exampleWrap"',
                     ">Example<"):
            self.assertNotIn(gone, page)
        self.assertIn('heading.textContent = "Examples"', page)
        self.assertIn("btn.dataset.example = example.id", page)
        listed = json.loads(self.srv.get("/api/projects"))
        self.assertEqual(
            [item["name"] for item in listed["examples"]],
            ["Insulin pump", "Infusion pump (SysML v2 Masterclass)"])
        # The menu opens to the right of its button, which is near the left
        # edge, and is placed inside the window each time it opens.
        self.assertIn("#projectMenu { left: 0; right: auto;", page)
        self.assertIn("max-width: calc(100vw - 16px);", page)
        self.assertIn("fitMenuToWindow(menu);", page)
        # an open menu is above the notices and bars under the header, and
        # its divider is a line across it, not the header's upright divider
        self.assertIn("#toolbar:has(.menu-panel.open) { z-index: 40; }", page)
        self.assertIn(".menu-panel .sep, #toolbar .menu-panel .sep {", page)
        # One toolbar: the project, Projects, then Undo, Redo, the status
        # and Save (spec 0050 put the project first).
        order = [
            'id="projectLabel"', 'id="projectsBtn"', 'id="copyLinkBtn"',
            'id="undoBtn"', 'id="redoBtn"', 'id="status"', 'id="saveBtn"',
        ]
        positions = [page.index(token) for token in order]
        self.assertEqual(positions, sorted(positions))
        src = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn("function leaveProject()", src)
        self.assertIn("resetHistory();", src)
        self.assertIn("function askProjectName(", src)
        self.assertIn('"New Project"', src)
        self.assertIn('"/api/projects/rename"', src)
        self.assertIn('textContent = "Rename"', src)

    def test_version_has_a_single_source(self):
        # pyproject.toml reads the version from version.py, so there is no
        # second copy to keep in sync by hand
        pyproject = (SRC.parent / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('dynamic = ["version"]', pyproject)
        self.assertIn('attr = "system_explorer.version.__version__"', pyproject)
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        self.assertEqual(app_mod.__version__, __version__)

    def test_toolbar_has_no_title_or_version_chrome(self):
        # the view switcher already names what's on screen, so the toolbar's
        # left edge carries neither an app title nor a version label
        page = self.srv.get("/")
        self.assertNotIn('id="appVersion"', page)
        self.assertNotIn('id="title"', page)
        self.assertNotIn("{{EXPLORER_VERSION}}", page)

    def test_no_auto_layout_command(self):
        # automatic placement still seeds unpositioned elements, but nothing
        # in the UI throws away a hand-arranged View in one click
        page = self.srv.get("/")
        self.assertNotIn('id="autoBtn"', page)
        self.assertNotIn("Auto-layout", page)

    def test_model_endpoint_includes_explorer_version(self):
        model = json.loads(self.srv.get("/api/model"))
        self.assertEqual(model["explorerVersion"], __version__)

    def test_root_serves_click_to_highlight_feature(self):
        # click-to-highlight can't be exercised via a real mouse event in
        # these tests (see ViewerRenderingTests docstring for why), so check
        # that the highlighting machinery is shipped in the page: the
        # selection functions and the .sel/.hl CSS rules they toggle.
        page = self.srv.get("/")
        self.assertIn("function selectNode(id)", page)
        self.assertIn("function selectEdge(key)", page)
        self.assertIn("function clearSelection()", page)
        self.assertIn(".node.sel rect.body", page)
        self.assertIn(".node.hl rect.body", page)
        self.assertIn(".edge.sel line.wire", page)
        self.assertIn(".edge.hl line.wire", page)

    def test_root_opens_on_a_view_not_a_home_page(self):
        # The explorer opens on a view. The old landing screen is gone.
        page = self.srv.get("/")
        self.assertIn('id="navViews"', page)
        self.assertNotIn('id="home"', page)
        self.assertNotIn('id="homeBtn"', page)
        self.assertNotIn("function renderHome()", page)

    def test_detail_card_shows_no_sysml_keyword(self):
        # spec 0091: the card leads the name with the short id and shows
        # no «part def» line, in the explorer and on the published page
        published = (SRC / "system_explorer" / "publish_viewer.html").read_text(
            encoding="utf-8")
        for page in (self.srv.get("/"), published):
            self.assertNotIn('id="sheetKind"', page)
            self.assertIn('n.shortName ? n.shortName + " " : ""', page)

    def test_reader_chrome_matches_the_published_viewer(self):
        # the explorer looks like the published Viewer; Expert is the extra
        # (spec 0044)
        page = self.srv.get("/")
        self.assertIn('id="viewTitle"', page)
        self.assertIn('id="zoombar"', page)
        self.assertIn('id="zoomIn"', page)
        self.assertIn('id="zoomOut"', page)
        self.assertIn('id="sheet"', page)
        self.assertIn('id="sheetName"', page)
        self.assertIn('id="navViews"', page)
        self.assertIn(">Expert<", page)
        # no Edit mode switch in the header (the detail sheet's Edit
        # button edits one element, spec 0072)
        header = page[page.index('<div id="toolbar">'):page.index('id="linkNotice"')]
        self.assertNotIn(">Edit<", header)
        self.assertIn("function showSheet(id)", page)
        self.assertIn("function zoomBy(factor)", page)
        self.assertIn("function zoomAtClient(", page)
        self.assertIn("body:not(.expert) .expert-only", page)
        self.assertNotIn("edit-only", page)
        # phone: pinch zoom, pan while the detail sheet is open, and the
        # sheet itself never covers more than half the screen
        self.assertIn('name="viewport"', page)
        self.assertIn("touch-action: none", page)
        self.assertIn("max-height: 50%", page)
        self.assertIn("max-height: 50dvh", page)
        self.assertNotIn("72vh", page)
        self.assertIn("function touchDistance(", page)
        self.assertIn("gestureMoved", page)
        for el_id in ("saveBtn", "revertBtn"):
            m = re.search(r'<button[^>]*id="%s"[^>]*>' % el_id, page)
            self.assertIsNotNone(m, el_id)
            self.assertIn("expert-only", m.group(0))

    def test_root_serves_doc_link_file_browser(self):
        # "Add documentation link" opens a modal with a folder browser
        # (see openDocDialog/openFileBrowser in viewer.html) instead of a
        # plain prompt(); check the machinery shipped in the page.
        page = self.srv.get("/")
        self.assertIn("function openDocDialog(id, initial)", page)
        self.assertIn("function openFileBrowser(onPick, onCancel)", page)
        self.assertIn("/api/browse?path=", page)
        self.assertIn('id="modalOverlay"', page)
        # spec 0064: the dialog offers the cloud drives first
        self.assertIn("const DOC_CLOUDS = [", page)
        self.assertIn("https://drive.google.com/", page)
        self.assertIn("https://www.dropbox.com/", page)

    def test_root_serves_clarity_sprint_chrome(self):
        # Phase-1 explorer chrome: Display/More menus, tree search + kind
        # chips, empty-view hint, and per-View display option helpers.
        page = self.srv.get("/")
        self.assertIn('id="displayMenu"', page)
        self.assertIn('id="moreMenu"', page)
        self.assertIn('id="treeSearch"', page)
        self.assertIn('id="treeKinds"', page)
        self.assertIn('id="emptyHint"', page)
        self.assertIn("function displayOpts()", page)
        self.assertIn("function applyDisplayOpts(opts)", page)
        self.assertIn("function updateEmptyHint()", page)
        self.assertIn("const VIEW_VERSION = 1", page)
        self.assertIn("const LAYOUT_VERSION = 1", page)
        self.assertIn('id="keywordsCb"', page)
        self.assertIn('id="packagesCb"', page)
        self.assertIn('id="docsOnNodeCb"', page)

    def test_model_endpoint_parses_file(self):
        model = json.loads(self.srv.get("/api/model"))
        self.assertEqual(model["package"], "TestPkg")
        self.assertEqual(model["file"], "model.sysml")

    def test_model_endpoint_includes_warnings(self):
        # SAMPLE is a clean model: the warnings key is present and empty
        model = json.loads(self.srv.get("/api/model"))
        self.assertEqual(model["warnings"], [])

    def test_model_endpoint_warnings_carry_file_name(self):
        with ServerFixture(text="package P { part def A { blob x; } }") as srv:
            model = json.loads(srv.get("/api/model"))
            self.assertEqual(len(model["warnings"]), 1)
            self.assertIn("model.sysml: unrecognized statement",
                          model["warnings"][0])

    def test_layout_roundtrip(self):
        # /api/layout holds only the global state now (Views are separate
        # files); the server round-trips whatever blob it's given
        self.assertEqual(json.loads(self.srv.get("/api/layout")), {})
        layout = {"docs": {}, "treeOpen": True, "activeView": "default"}
        saved = json.loads(self.srv.post("/api/layout", layout))
        self.assertTrue(saved["ok"])
        self.assertTrue(saved.get("modelRevision"))
        self.assertEqual(json.loads(self.srv.get("/api/layout")), layout)
        self.assertTrue(self.srv.layout_path.exists())

    def test_multiple_files_served_as_one_model(self):
        # files directly in the folder are merged, name-sorted
        # ("extra.sysml" < "model.sysml")
        srv = ServerFixture(text=MultiFileTests.ARCH, extra=MultiFileTests.REQS)
        try:
            model = json.loads(srv.get("/api/model"))
            self.assertEqual(model["package"], "OtherReqs + Arch")
            self.assertEqual(model["file"], "extra.sysml, model.sysml")
            names = {n["name"] for n in model["nodes"]}
            self.assertEqual(names, {"Frame", "OReq", "Light"})
        finally:
            srv.close()

    def test_new_file_in_folder_picked_up_without_restart(self):
        # /api/model re-globs the folder on every request, so a file added
        # after the server started shows up on the next fetch
        srv = ServerFixture()
        try:
            before = json.loads(srv.get("/api/model"))
            self.assertEqual(before["file"], "model.sysml")
            (srv.folder / "extra.sysml").write_text(
                MultiFileTests.REQS, encoding="utf-8"
            )
            after = json.loads(srv.get("/api/model"))
            self.assertEqual(after["file"], "extra.sysml, model.sysml")
        finally:
            srv.close()

    def test_subfolder_sysml_files_not_loaded(self):
        # only .sysml files directly in the folder count; nested ones don't
        srv = ServerFixture()
        try:
            nested = srv.folder / "nested"
            nested.mkdir()
            (nested / "deep.sysml").write_text(MultiFileTests.REQS, encoding="utf-8")
            model = json.loads(srv.get("/api/model"))
            self.assertEqual(model["file"], "model.sysml")
        finally:
            srv.close()

    def test_doc_endpoint_serves_relative_pdf(self):
        pdf = b"%PDF-1.4 dummy content"
        (Path(self.srv.dir.name) / "spec.pdf").write_bytes(pdf)
        status, headers, body = self.srv.get_raw("/api/doc?path=spec.pdf")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/pdf")
        # inline + filename: render in the browser tab, name it if saved
        self.assertEqual(headers["Content-Disposition"],
                         'inline; filename="spec.pdf"')
        self.assertEqual(body, pdf)

    def test_doc_endpoint_answers_head_requests(self):
        pdf = b"%PDF-1.4 head test"
        (Path(self.srv.dir.name) / "head.pdf").write_bytes(pdf)
        req = urllib.request.Request(
            self.srv.url + "/api/doc?path=head.pdf", method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.headers["Content-Type"], "application/pdf")
            self.assertEqual(r.headers["Content-Length"], str(len(pdf)))
            self.assertEqual(r.read(), b"")

    def test_doc_endpoint_serves_large_file_completely(self):
        # regression: unbuffered wfile.write() truncated payloads beyond one
        # socket send(), so real-world PDFs arrived incomplete and hung
        pdf = b"%PDF-1.4 " + os.urandom(1_500_000)
        (Path(self.srv.dir.name) / "big.pdf").write_bytes(pdf)
        status, _, body = self.srv.get_raw("/api/doc?path=big.pdf")
        self.assertEqual(status, 200)
        self.assertEqual(len(body), len(pdf))
        self.assertEqual(body, pdf)

    def test_doc_endpoint_missing_file_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/doc?path=nope.pdf")
        self.assertEqual(ctx.exception.code, 404)

    def test_browse_endpoint_lists_root_folder(self):
        # the model folder always has model.sysml (from ServerFixture) plus
        # a views/ subfolder (auto-seeded); dirs sort before files
        data = json.loads(self.srv.get("/api/browse?path="))
        self.assertEqual(data["path"], "")
        names = {e["name"]: e["isDir"] for e in data["entries"]}
        self.assertTrue(names.get("views"))
        self.assertIn("model.sysml", names)
        self.assertFalse(names["model.sysml"])

    def test_browse_endpoint_lists_subfolder(self):
        srv = ServerFixture()
        try:
            sub = Path(srv.dir.name) / "docs"
            sub.mkdir()
            (sub / "spec.pdf").write_bytes(b"%PDF-1.4")
            data = json.loads(srv.get("/api/browse?path=docs"))
            self.assertEqual(data["path"], "docs")
            self.assertEqual(
                [e["name"] for e in data["entries"]], ["spec.pdf"])
        finally:
            srv.close()

    def test_browse_endpoint_rejects_path_traversal(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/browse?path=..")
        self.assertEqual(ctx.exception.code, 404)

    def test_browse_endpoint_missing_folder_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/browse?path=nope")
        self.assertEqual(ctx.exception.code, 404)

    def test_browse_endpoint_rejects_file_path(self):
        # path must resolve to a directory, not a file
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/browse?path=model.sysml")
        self.assertEqual(ctx.exception.code, 404)

    def test_model_endpoint_reports_parse_trouble_as_json(self):
        # endpoint must always answer JSON, never a 500 page
        self.srv.model_path.write_text("part def {{{", encoding="utf-8")
        try:
            json.loads(self.srv.get("/api/model"))  # no exception raised
        finally:
            self.srv.model_path.write_text(SAMPLE, encoding="utf-8")


class ViewApiTests(unittest.TestCase):
    """CRUD for /api/views: each View is its own JSON file in
    <folder>/views/<id>.json, where the id is a stable slug derived from
    the name at creation time (renaming only changes the `name` field)."""

    def setUp(self):
        self.srv = ServerFixture(views={})  # start with no views at all

    def tearDown(self):
        self.srv.close()

    def test_no_views_initially(self):
        self.assertEqual(json.loads(self.srv.get("/api/views")), [])

    def test_create_view_returns_slug_id(self):
        created = json.loads(self.srv.post("/api/views", {"name": "Logical Architecture"}))
        self.assertTrue(created.pop("modelRevision"))
        self.assertEqual(created, {"id": "logical-architecture",
                                    "name": "Logical Architecture",
                                    "description": "", "elementCount": 0,
                                    "kind": "bdd", "activityOwner": None,
                                    "order": OTHER_VIEWS})
        self.assertTrue((self.srv.views_dir / "logical-architecture.json").exists())

    def test_listing_carries_home_page_card_fields(self):
        # the home page renders a card per View from this one request
        self.srv.views_dir.mkdir(parents=True, exist_ok=True)
        (self.srv.views_dir / "ctx.json").write_text(json.dumps({
            "version": 1, "name": "Context", "description": "Who uses it.",
            "elements": ["TestPkg::Motor", "TestPkg::Robot"],
        }), encoding="utf-8")
        self.assertEqual(json.loads(self.srv.get("/api/views")), [
            {"id": "ctx", "name": "Context", "description": "Who uses it.",
             "elementCount": 2, "kind": "bdd", "activityOwner": None,
             "order": OTHER_VIEWS},
        ])

    def test_listing_defaults_card_fields_for_a_view_without_them(self):
        self.srv.views_dir.mkdir(parents=True, exist_ok=True)
        (self.srv.views_dir / "bare.json").write_text(
            json.dumps({"name": "Bare"}), encoding="utf-8")
        self.assertEqual(json.loads(self.srv.get("/api/views")), [
            {"id": "bare", "name": "Bare", "description": "",
             "elementCount": 0, "kind": "bdd", "activityOwner": None,
             "order": OTHER_VIEWS},
        ])

    def test_description_round_trips_through_put(self):
        # no UI writes it (it is authored content), so saving a View from
        # the viewer must not drop it
        created = json.loads(self.srv.post("/api/views", {"name": "V"}))
        content = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        content["description"] = "One sentence on what this View is for."
        self.srv.put(f"/api/views/{created['id']}", content)
        back = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        self.assertEqual(back["description"],
                         "One sentence on what this View is for.")

    def test_create_activity_view_stores_kind_and_owner(self):
        created = json.loads(self.srv.post("/api/views", {
            "name": "Activity — Interaction",
            "kind": "activity",
            "activityOwner": "ActPkg::Interaction",
            "description": "Swimlane activity diagram.",
        }))
        self.assertTrue(created.pop("modelRevision"))
        self.assertEqual(created, {
            "id": "activity-interaction",
            "name": "Activity — Interaction",
            "description": "Swimlane activity diagram.",
            "elementCount": 0,
            "kind": "activity",
            "activityOwner": "ActPkg::Interaction",
            "order": SCENARIOS_RANK,
        })
        view = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        self.assertEqual(view["kind"], "activity")
        self.assertEqual(view["activityOwner"], "ActPkg::Interaction")
        listed = json.loads(self.srv.get("/api/views"))
        self.assertEqual(listed[0]["kind"], "activity")
        self.assertEqual(listed[0]["activityOwner"], "ActPkg::Interaction")

    def test_creating_an_activity_view_that_exists_returns_the_one_on_disk(self):
        """REQ-VIEW-050 (spec 0079): the assistant wrote the activity view
        while the page held an older list; opening the activity must not
        make activity-interaction-2."""
        self.srv.views_dir.mkdir(parents=True, exist_ok=True)
        (self.srv.views_dir / "activity-interaction.json").write_text(json.dumps({
            "version": 1, "name": "Activity — Interaction", "kind": "activity",
            "activityOwner": "ActPkg::Interaction", "elements": [],
            "nodes": {"ActPkg::Interaction::act::a": {"x": 5, "y": 6}},
        }), encoding="utf-8")
        before = (self.srv.views_dir / "activity-interaction.json").read_text(encoding="utf-8")
        created = json.loads(self.srv.post("/api/views", {
            "name": "Activity — Interaction",
            "kind": "activity",
            "activityOwner": "ActPkg::Interaction",
            "description": "Swimlane activity diagram.",
        }))
        self.assertEqual(created["id"], "activity-interaction")
        self.assertEqual(created["activityOwner"], "ActPkg::Interaction")
        self.assertEqual(sorted(p.name for p in self.srv.views_dir.glob("*.json")),
                         ["activity-interaction.json"])
        self.assertEqual(
            (self.srv.views_dir / "activity-interaction.json").read_text(encoding="utf-8"),
            before)
        # another use case still gets its own view
        other = json.loads(self.srv.post("/api/views", {
            "name": "Activity — Other", "kind": "activity",
            "activityOwner": "ActPkg::Other"}))
        self.assertEqual(other["id"], "activity-other")

    def test_a_save_from_an_older_copy_keeps_what_the_file_has_since(self):
        """REQ-VIEW-045: the assistant regenerated the view while the page
        held the old copy; a pan or a drag in that page must not put the
        old element list back."""
        created = json.loads(self.srv.post("/api/views", {"name": "Decomposition"}))
        path = f"/api/views/{created['id']}"
        page = json.loads(self.srv.get(path))
        page["elements"] = ["P::Whole", "P::A"]
        page["nodes"] = {"P::Whole": {"x": 1, "y": 1}, "P::A": {"x": 2, "y": 2}}
        saved = json.loads(self.srv.put(path, page))
        self.assertNotIn("merged", saved)
        page["revision"] = saved["revision"]
        # an activity rewrites the file: one more element, new positions
        file = self.srv.folder / "views" / f"{created['id']}.json"
        regenerated = json.loads(file.read_text(encoding="utf-8"))
        regenerated["elements"] = ["P::Whole", "P::A", "P::B"]
        regenerated["nodes"] = {"P::Whole": {"x": 9, "y": 9}, "P::A": {"x": 9, "y": 9},
                                "P::B": {"x": 30, "y": 30}}
        file.write_text(json.dumps(regenerated), encoding="utf-8")
        # the page pans and moves A, from its old copy
        page["view"] = {"tx": 5, "ty": 6, "s": 0.5}
        page["nodes"]["P::A"] = {"x": 77, "y": 77}
        answer = json.loads(self.srv.put(path, page))
        self.assertTrue(answer["merged"])
        on_disk = json.loads(file.read_text(encoding="utf-8"))
        self.assertNotIn("revision", on_disk)
        self.assertEqual(on_disk["elements"], ["P::Whole", "P::A", "P::B"])
        self.assertEqual(on_disk["nodes"], {"P::Whole": {"x": 1, "y": 1},
                                            "P::A": {"x": 77, "y": 77},
                                            "P::B": {"x": 30, "y": 30}})
        self.assertEqual(on_disk["view"], {"tx": 5, "ty": 6, "s": 0.5})
        self.assertEqual(answer["view"], on_disk)
        # with the new revision the next save is written as sent
        page = dict(answer["view"], revision=answer["revision"])
        page["elements"] = ["P::Whole"]
        page["nodes"] = {"P::Whole": {"x": 1, "y": 1}}
        self.assertNotIn("merged", json.loads(self.srv.put(path, page)))
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["elements"],
                         ["P::Whole"])
        # a save without a revision (a script) is written as before
        page.pop("revision")
        page["elements"] = []
        self.assertNotIn("merged", json.loads(self.srv.put(path, page)))
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["elements"], [])

    def test_created_view_is_seeded_empty(self):
        created = json.loads(self.srv.post("/api/views", {"name": "Empty"}))
        view = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        self.assertRegex(view.pop("revision"), r"^[0-9a-f]{16}$")
        stamp = view.pop("created")
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")
        self.assertEqual(view, {"version": 1, "name": "Empty", "elements": [],
                                 "nodes": {}, "hiddenEdges": [], "view": None,
                                 "options": {}})

    def test_listing_follows_the_activity_order_not_the_alphabet(self):
        # REQ-VIEW-015: the views the guided activities make come in the
        # order the activities make them; an activity view (one per use
        # case) sits with the scenarios activity; the team's own views
        # come last
        self.srv.views_dir.mkdir(parents=True, exist_ok=True)
        files = {
            "interconnections": {"name": "Interconnections"},
            "a-team-view": {"name": "A team view"},
            "system-requirements": {"name": "System requirements"},
            "activity-deliver": {"name": "Activity — Deliver",
                                 "kind": "activity"},
            "decomposition": {"name": "Decomposition"},
            "context": {"name": "Context"},
            "stakeholders": {"name": "Stakeholders"},
        }
        for view_id, data in files.items():
            (self.srv.views_dir / f"{view_id}.json").write_text(
                json.dumps(data), encoding="utf-8")
        listed = json.loads(self.srv.get("/api/views"))
        self.assertEqual([v["id"] for v in listed], [
            "stakeholders", "context", "activity-deliver",
            "system-requirements", "decomposition", "interconnections",
            "a-team-view",
        ])
        orders = [v["order"] for v in listed]
        self.assertEqual(orders, sorted(orders))

    def test_views_made_in_the_explorer_list_in_creation_order(self):
        for name in ("Zulu", "Alpha", "Mike"):
            self.srv.post("/api/views", {"name": name})
        listed = json.loads(self.srv.get("/api/views"))
        self.assertEqual([v["name"] for v in listed], ["Zulu", "Alpha", "Mike"])

    def test_viewer_keeps_the_server_order_of_views(self):
        # the dropdown used to re-sort by name after every load and create
        page = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertNotIn("views.sort((a, b) => a.name.localeCompare(b.name))", page)
        self.assertIn("function sortViews()", page)

    def test_create_view_includes_schema_version(self):
        created = json.loads(self.srv.post("/api/views", {"name": "V"}))
        view = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        self.assertEqual(view["version"], 1)

    def test_duplicate_name_gets_a_distinct_slug(self):
        first = json.loads(self.srv.post("/api/views", {"name": "My View"}))
        second = json.loads(self.srv.post("/api/views", {"name": "My View"}))
        self.assertEqual(first["id"], "my-view")
        self.assertEqual(second["id"], "my-view-2")

    def test_get_missing_view_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/views/no-such-view")
        self.assertEqual(ctx.exception.code, 404)

    def test_get_rejects_invalid_id_as_not_found(self):
        # ids are slugs (lowercase/digits/hyphen only); anything else can
        # never resolve to a real file, regardless of what's on disk
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw("/api/views/UPPERCASE")
        self.assertEqual(ctx.exception.code, 404)

    def test_put_updates_existing_view(self):
        created = json.loads(self.srv.post("/api/views", {"name": "V"}))
        updated = {"name": "V", "elements": ["TestPkg::Motor"],
                   "nodes": {"TestPkg::Motor": {"x": 5, "y": 6}},
                   "hiddenEdges": [], "view": {"tx": 1, "ty": 2, "s": 1},
                   "options": {"attrs": False}}
        self.srv.put(f"/api/views/{created['id']}", updated)
        got = json.loads(self.srv.get(f"/api/views/{created['id']}"))
        got.pop("revision")  # the file's fingerprint (REQ-VIEW-045)
        self.assertEqual(got, updated)

    def test_put_to_new_id_creates_it(self):
        # PUT is an idempotent create-or-replace, not update-only — the
        # client relies on this for the auto-seeded bootstrap View
        content = {"name": "Fresh", "elements": [], "nodes": {},
                   "hiddenEdges": [], "view": None, "options": {}}
        self.srv.put("/api/views/fresh", content)
        got = json.loads(self.srv.get("/api/views/fresh"))
        got.pop("revision")  # the file's fingerprint (REQ-VIEW-045)
        self.assertEqual(got, content)

    def test_put_rejects_invalid_id(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.put("/api/views/UPPERCASE", {"name": "x"})
        self.assertEqual(ctx.exception.code, 400)

    def test_delete_removes_view(self):
        created = json.loads(self.srv.post("/api/views", {"name": "Gone"}))
        self.srv.delete(f"/api/views/{created['id']}")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.get_raw(f"/api/views/{created['id']}")
        self.assertEqual(ctx.exception.code, 404)

    def test_delete_missing_view_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.srv.delete("/api/views/no-such-view")
        self.assertEqual(ctx.exception.code, 404)

    def test_list_reflects_created_and_deleted_views(self):
        a = json.loads(self.srv.post("/api/views", {"name": "A"}))
        b = json.loads(self.srv.post("/api/views", {"name": "B"}))
        listed = {v["id"] for v in json.loads(self.srv.get("/api/views"))}
        self.assertEqual(listed, {a["id"], b["id"]})
        self.srv.delete(f"/api/views/{a['id']}")
        listed = {v["id"] for v in json.loads(self.srv.get("/api/views"))}
        self.assertEqual(listed, {b["id"]})


def find_edge():
    """Headless Chromium for the DOM tests. Edge on Windows, or Chrome."""
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            p = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if p.exists():
                return str(p)
    # google-chrome-stable before google-chrome: some machines put a wrapper
    # named google-chrome first on PATH that forces a shared profile, and
    # --dump-dom then never returns.
    for name in ("msedge", "microsoft-edge", "microsoft-edge-stable",
                 "google-chrome-stable", "google-chrome", "chromium",
                 "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def edge_renders(edge):
    """True when headless `edge` can dump a one-line page.

    In some shells (a sandboxed agent session) the browser starts and exits
    with no output. Every DOM test would then fail on an empty page, which
    says nothing about the viewer, so they are skipped instead.
    """
    if not edge:
        return False
    try:
        out = subprocess.run(
            [edge, "--headless", "--disable-gpu", "--dump-dom",
             "data:text/html,<p id=probe>edge-ok</p>"],
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "edge-ok" in (out or "")


EDGE = find_edge()
if EDGE and not edge_renders(EDGE):
    print(
        f"warning: {EDGE} does not render a page in this environment; "
        "the DOM tests are skipped. Run the suite in a normal terminal.",
        file=sys.stderr,
    )
    EDGE = None


def dump_dom(url):
    # server URLs are bare origins and need the trailing slash; a file:// URL
    # of a harness page (see run_js) is already complete. A query string is
    # already a complete request and must not gain a slash.
    if "?" not in url and not url.endswith(("/", ".html")):
        url += "/"
    out = subprocess.run(
        [EDGE, "--headless", "--disable-gpu", "--virtual-time-budget=3000",
         "--dump-dom", url],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    return out.stdout


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ChatOpenByDefaultTests(unittest.TestCase):
    """Spec 0052: the chat is open when the page opens, and Fit puts the
    diagram in the canvas the chat does not cover."""

    FIT_JS = None

    @classmethod
    def setUpClass(cls):
        cls.FIT_JS = viewer_js("// The extent of what is drawn", "// A camera is stored")

    def test_chat_opens_with_the_page(self):
        with ServerFixture() as srv:
            dom = dump_dom(srv.url + "/?view=default")
        body = re.search(r'<body(?: class="([^"]*)")?', dom).group(1) or ""
        self.assertIn("assistant-open", body.split())
        self.assertRegex(dom, r'<button id="assistantToggle"[^>]*'
                              r'aria-expanded="true"[^>]*>Close</button>')
        self.assertRegex(dom, r'<div id="assistantPanel"[^>]*class="[^"]*\bopen\b')

    def test_fit_leaves_room_for_the_chat(self):
        setup = self.FIT_JS + """
document.body.insertAdjacentHTML("beforeend",
  '<div id="assistantPanel" style="width:400px;height:10px"></div>');
const TREE_WIDTH = 260;
let tree = false;
const treeVisible = () => tree;
const chromeTop = () => 50;
const canvasTop = () => 50;
const applyView = () => {};
const view = { s: 1, tx: 0, ty: 0 };
const svg = { clientWidth: 1200, clientHeight: 850 };
let mode = "bdd";
let laneBoxes = [];
let nodes = { a: { x: 0, y: 0, w: 100, h: 100 },
              b: { x: 900, y: 300, w: 100, h: 100 } };
function fitted(width) {
  fitView();
  return { left: view.tx, right: view.tx + (width || 1000) * view.s,
           area: visibleArea().right };
}
"""
        got = run_js(setup, """(() => {
            const closed = fitted();
            document.body.classList.add("assistant-open");
            const open = fitted();
            tree = true;
            const withTree = fitted();
            tree = false;
            // an activity: the lanes reach past the steps and are fitted too
            mode = "activity";
            nodes = { a: { x: 100, y: 100, w: 100, h: 60 } };
            laneBoxes = [{ x: 0, y: 0, w: 1000, h: 400 }];
            const lanes = fitted(1000);
            mode = "bdd"; laneBoxes = [];
            nodes = { a: { x: 0, y: 0, w: 100, h: 100 },
                      b: { x: 900, y: 300, w: 100, h: 100 } };
            svg.clientWidth = 560;   // a narrow window: no room beside the chat
            const narrow = fitted();
            return { closed, open, withTree, lanes, narrow };
        })()""")
        # chat closed: centred on the canvas left of the zoom buttons
        self.assertEqual(got["closed"]["area"], 1200 - 64)
        self.assertAlmostEqual(got["closed"]["left"] + got["closed"]["right"],
                               1200 - 64, 3)
        # chat open: centred left of it and of the zoom buttons, none behind
        self.assertEqual(got["open"]["area"], 1200 - 400 - 64)
        self.assertAlmostEqual(got["open"]["left"] + got["open"]["right"],
                               1200 - 400 - 64, 3)
        self.assertLessEqual(got["open"]["right"], 1200 - 400 - 64)
        self.assertGreaterEqual(got["open"]["left"], 0)
        # and between the tree and the chat
        self.assertGreaterEqual(got["withTree"]["left"], 260)
        self.assertLessEqual(got["withTree"]["right"], 1200 - 400 - 64)
        # the swimlanes, not only the steps, stay clear of the chat
        self.assertGreaterEqual(got["lanes"]["left"], 0)
        self.assertLessEqual(got["lanes"]["right"], 1200 - 400 - 64)
        # a window too narrow to keep the canvas beside the chat ignores it
        self.assertAlmostEqual(got["narrow"]["left"] + got["narrow"]["right"],
                               560 - 64, 3)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ProjectsMenuTests(unittest.TestCase):
    """Spec 0053: the examples are listed in the Projects menu, and the
    menu is placed inside the window when it opens."""

    def test_examples_are_listed_in_the_projects_menu(self):
        with ServerFixture() as srv:
            dom = dump_dom(srv.url + "/?view=default")
        self.assertNotIn('id="exampleBtn"', dom)
        menu = dom.split('id="projectMenu"')[1].split('id="copyLinkBtn"')[0]
        heading = menu.index('id="projectMenuExamples">Examples</div>')
        insulin = menu.index('data-example="example">Insulin pump</button>')
        infusion = menu.index(
            'data-example="infusion">Infusion pump (SysML v2 Masterclass)</button>')
        # after the projects, under the heading, insulin pump first
        self.assertLess(menu.index('class="item current"'), heading)
        self.assertLess(heading, insulin)
        self.assertLess(insulin, infusion)

    def test_menu_is_placed_inside_the_window(self):
        setup = viewer_js("function fitMenuToWindow(menu)",
                          "// end of the menu placement") + """
document.body.style.margin = "0";
document.body.insertAdjacentHTML("beforeend",
  '<div id="wrap" style="position:absolute;top:40px;width:80px;height:30px">'
  + '<div id="menu" style="position:absolute;top:100%;box-sizing:border-box;'
  + 'overflow:auto"><div id="fill"></div></div></div>');
const wrap = document.getElementById("wrap");
const menu = document.getElementById("menu");
const fill = document.getElementById("fill");
const W = document.documentElement.clientWidth;
const H = document.documentElement.clientHeight;
function placed(wrapLeft, width, height, start) {
  wrap.style.left = wrapLeft + "px";
  fill.style.width = width + "px";
  fill.style.height = height + "px";
  // how the menu stood before: under the button, or hanging off its right edge
  menu.style.left = start === "right" ? "auto" : "0px";
  menu.style.right = start === "right" ? "0px" : "auto";
  fitMenuToWindow(menu);
  const box = menu.getBoundingClientRect();
  return { left: box.left, right: box.right, top: box.top, bottom: box.bottom,
           width: box.width };
}
"""
        got = run_js(setup, """(() => ({
            W, H,
            nearLeft: placed(20, 260, 100),
            wasCutOff: placed(20, 260, 100, "right"),
            nearRight: placed(W - 90, 260, 100),
            tall: placed(20, 260, 5000),
        }))()""")
        width, height = got["W"], got["H"]
        self.assertGreater(width, 400)
        # near the left edge the menu stays under its button
        self.assertEqual(got["nearLeft"]["left"], 20)
        # a menu that hung off the button's right edge started left of the
        # window; it is put back inside
        self.assertEqual(got["wasCutOff"]["left"], 20)
        # near the right edge it moves left, clear of the edge
        self.assertEqual(got["nearRight"]["right"], width - 8)
        for case in ("nearLeft", "wasCutOff", "nearRight", "tall"):
            box = got[case]
            self.assertGreaterEqual(box["left"], 8, case)
            self.assertLessEqual(box["right"], width - 8, case)
            self.assertLessEqual(box["bottom"], height - 8, case)
        # the menu keeps its width; only its place changes
        for case in ("nearLeft", "wasCutOff", "nearRight"):
            self.assertEqual(got[case]["width"], 260, case)
        # a long list fills the room below the button and scrolls
        self.assertEqual(got["tall"]["bottom"], height - 8)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ViewerRenderingTests(unittest.TestCase):
    """Load the page headless and check what the filters leave in the DOM."""

    ATTR_LINE = "torque = 42.0"   # top-level attribute (BigMotor)
    PART_LINE = "drive : BigMotor"  # part line (Robot)
    REDEF_LINE = "length = 55.0"  # attribute redef nested under a part (Robot)

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def render(self, attrs, parts):
        # overwrite the auto-seeded "default" View's options; its membership
        # (every element) stays the same — filters are what's under test
        all_elements = [n["id"] for n in parse_sysml(SAMPLE)["nodes"]
                        if not n.get("usageOwner")]
        view = {"name": "Default", "elements": all_elements, "nodes": {},
                "hiddenEdges": [], "view": None,
                "options": {"attrs": attrs, "parts": parts}}
        (self.srv.views_dir / "default.json").write_text(
            json.dumps(view), encoding="utf-8")
        return dump_dom(self.srv.url)

    def check(self, dom, attr_shown, part_shown, redef_shown):
        self.assertGreater(dom.count('class="node'), 5, "nodes did not render")
        self.assertEqual(self.ATTR_LINE in dom, attr_shown, "top-level attribute")
        self.assertEqual(self.PART_LINE in dom, part_shown, "part line")
        self.assertEqual(self.REDEF_LINE in dom, redef_shown, "nested attr redef")

    def test_all_shown(self):
        self.check(self.render(True, True), True, True, True)

    def test_kind_keywords_hidden_by_default(self):
        # Display → keywords defaults to false: no keyword header lines
        # (the only class="stereo" texts) while node titles still render.
        # Don't grep for «part def» itself — the JS source in the dump
        # legitimately mentions it in a comment / checkbox label.
        dom = self.render(True, True)
        self.assertNotIn('class="stereo"', dom)
        self.assertIn(">Robot</text>", dom)

    def test_package_paths_hidden_by_default(self):
        # Display → package paths off by default (DISPLAY_DEFAULTS.packages).
        # Match SVG node package lines only — the element tree also uses
        # class="pkg" for package *headers*, which must still render.
        dom = self.render(True, True)
        self.assertNotIn('<text class="pkg"', dom)

    def test_keywords_option_shows_stereo(self):
        all_elements = [n["id"] for n in parse_sysml(SAMPLE)["nodes"]
                        if not n.get("usageOwner")]
        view = {"name": "Default", "elements": all_elements, "nodes": {},
                "hiddenEdges": [], "view": None,
                "options": {"attrs": True, "parts": True, "keywords": True}}
        (self.srv.views_dir / "default.json").write_text(
            json.dumps(view), encoding="utf-8")
        dom = dump_dom(self.srv.url)
        self.assertIn('class="stereo"', dom)

    def test_attrs_off_hides_nested_redefs_too(self):
        # regression: nested redefs used to survive the attributes filter
        self.check(self.render(False, True), False, True, False)

    def test_parts_off_hides_parts_and_their_redefs(self):
        self.check(self.render(True, False), True, False, False)

    def test_both_off_leaves_names_only(self):
        dom = self.render(False, False)
        self.check(dom, False, False, False)
        self.assertIn(">Robot<", dom)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ViewRenderingTests(unittest.TestCase):
    """Views: an element is on the canvas iff it's a member of the active
    View; an edge only renders when both endpoints are members; hiddenEdges/
    docs/title reflect the active View/model."""

    def names(self, dom):
        # node titles are the class="name" text elements. Requirement
        # titles carry a short-name prefix ("R-1 Fast"), so keep the last
        # token only.
        found = re.findall(r'"name"[^>]*>([^<]+)</text>', dom)
        return {t.split()[-1] for t in found}

    def make_view(self, name, elements, **overrides):
        v = {"name": name, "elements": elements, "nodes": {}, "hiddenEdges": [],
             "view": None, "options": {}}
        v.update(overrides)
        return v

    def serve(self, views, active, extra_layout=None, text=SAMPLE):
        srv = ServerFixture(text=text, views=views)
        layout = {"activeView": active}
        if extra_layout:
            layout.update(extra_layout)
        srv.layout_path.write_text(json.dumps(layout), encoding="utf-8")
        return srv

    def test_view_shows_only_its_member_elements(self):
        views = {"v": self.make_view(
            "V", ["TestPkg::Reqs::Req", "TestPkg::Reqs::Fast"])}
        with self.serve(views, "v") as srv:
            self.assertEqual(self.names(dump_dom(srv.url)), {"Req", "Fast"})

    def test_empty_view_shows_nothing(self):
        views = {"v": self.make_view("V", [])}
        with self.serve(views, "v") as srv:
            self.assertEqual(dump_dom(srv.url).count('class="node'), 0)

    def test_satisfy_edge_rendered_when_both_endpoints_are_members(self):
        views = {"v": self.make_view("V", ["TestPkg::Motor", "TestPkg::Reqs::Fast"])}
        with self.serve(views, "v") as srv:
            self.assertIn('class="edge satisfy"', dump_dom(srv.url))

    def test_edge_not_rendered_when_one_endpoint_missing(self):
        views = {"v": self.make_view("V", ["TestPkg::Reqs::Fast"])}
        with self.serve(views, "v") as srv:
            self.assertNotIn('class="edge satisfy"', dump_dom(srv.url))

    def test_connector_edge_rendered_when_both_connected_defs_are_members(self):
        views = {"v": self.make_view("V", ["TestPkg::BigMotor", "TestPkg::Chassis"])}
        with self.serve(views, "v") as srv:
            self.assertIn('class="edge connector"', dump_dom(srv.url))

    def test_nested_connector_renders_between_the_parts_on_the_view(self):
        # Spec 0096: the interconnections view lists the nested parts, not
        # the subsystems the old resolver stopped on.
        text = """
        package Bike {
            part def TorqueSensor;
            part def MotorController;
            part def DriveSubsystem {
                part torqueSensor : TorqueSensor;
                part motorController : MotorController;
            }
            part def BikeArchitecture {
                part driveSubsystem : DriveSubsystem;
                connect driveSubsystem.torqueSensor to driveSubsystem.motorController {
                    doc /* Torque (signal). */
                }
            }
        }
        """
        views = {"v": self.make_view(
            "Interconnections",
            ["Bike::TorqueSensor", "Bike::MotorController"])}
        with self.serve(views, "v", text=text) as srv:
            dom = dump_dom(srv.url)
        # Standard mode spells the identifiers as words (REQ-VIEW-059).
        self.assertIn(">Torque sensor</text>", dom)
        self.assertIn(">Motor controller</text>", dom)
        self.assertIn('class="edge connector"', dom)
        self.assertIn("Torque (signal).", dom)

    def test_connector_edge_label_shown_even_though_other_labels_are_not(self):
        # unlike composition/typing/satisfy, a connector's label is its only
        # informational content, so it's exempt from the edge-labels Display
        # toggle that hides other edge kinds' labels by default (see
        # test_edge_labels_hidden_by_default above)
        views = {"v": self.make_view("V", ["TestPkg::BigMotor", "TestPkg::Chassis"])}
        with self.serve(views, "v") as srv:
            self.assertIn(">driveLink · shaft · mount</text>", dump_dom(srv.url))

    def test_context_view_connector_has_no_label(self):
        # spec 0034: on the context view the connector line is drawn, but
        # without the connection's label, even with edge labels on
        views = {"v": self.make_view(
            "Context", ["TestPkg::BigMotor", "TestPkg::Chassis"],
            options={"edgeLabels": True})}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertIn('class="edge connector"', dom)
            self.assertNotIn(">driveLink · shaft · mount</text>", dom)

    def test_decomposition_view_draws_no_connector(self):
        # spec 0035: the decomposition view shows composition only; the
        # connector between two chunks is left to the interconnections view
        elements = ["TestPkg::Robot", "TestPkg::BigMotor", "TestPkg::Chassis"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            self.assertIn('class="edge connector"', dump_dom(srv.url))
        views = {"v": self.make_view("Decomposition", elements)}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertNotIn('class="edge connector"', dom)
            self.assertIn('class="edge composition"', dom)

    def test_decomposition_view_lines_have_no_label(self):
        # spec 0073: the composition line is drawn, but without the role
        # name, even with edge labels on; another view keeps the label
        elements = ["TestPkg::Robot", "TestPkg::BigMotor"]
        options = {"edgeLabels": True}
        views = {"v": self.make_view("V", elements, options=options)}
        with self.serve(views, "v") as srv:
            self.assertIn(">drive</text>", dump_dom(srv.url))
        views = {"v": self.make_view("Decomposition", elements, options=options)}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertIn('class="edge composition"', dom)
            self.assertNotIn(">drive</text>", dom)

    def test_published_decomposition_view_draws_no_connector(self):
        # spec 0035: the published page applies the same rule
        page = (SRC / "system_explorer" / "publish_viewer.html").read_text(
            encoding="utf-8")
        self.assertIn('viewText.includes("decomposition")', page)
        self.assertIn('!(noConnectors && d.kind === "connector")', page)

    def test_traceability_view_draws_no_connector(self):
        # spec 0045: the connections between logical elements belong on the
        # interconnections view, not on the traceability view
        elements = ["TestPkg::Robot", "TestPkg::BigMotor", "TestPkg::Chassis"]
        views = {"v": self.make_view("Traceability", elements)}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertNotIn('class="edge connector"', dom)
            self.assertIn('class="edge composition"', dom)

    def test_published_traceability_view_draws_no_connector(self):
        # spec 0045: the published page applies the same rule
        page = (SRC / "system_explorer" / "publish_viewer.html").read_text(
            encoding="utf-8")
        self.assertIn('viewText.includes("trace")', page)

    def test_interconnections_view_draws_no_composition(self):
        # spec 0068: the interconnections view shows the connectors between
        # chunks; the chunk-to-part composition is the decomposition view's
        elements = ["TestPkg::Robot", "TestPkg::BigMotor", "TestPkg::Chassis"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            self.assertIn('class="edge composition"', dump_dom(srv.url))
        views = {"v": self.make_view("Interconnections", elements)}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertNotIn('class="edge composition"', dom)
            self.assertIn('class="edge connector"', dom)

    def test_published_interconnections_view_draws_no_composition(self):
        # spec 0068: the published page applies the same rule
        page = (SRC / "system_explorer" / "publish_viewer.html").read_text(
            encoding="utf-8")
        self.assertIn('viewText.includes("interconnection")', page)
        self.assertIn('!(noComposition && d.kind === "composition")', page)

    def test_connector_edge_not_rendered_when_one_connected_def_missing(self):
        views = {"v": self.make_view("V", ["TestPkg::BigMotor"])}
        with self.serve(views, "v") as srv:
            self.assertNotIn('class="edge connector"', dump_dom(srv.url))

    def test_hidden_edge_in_view_is_not_rendered(self):
        elements = ["TestPkg::Robot", "TestPkg::BigMotor", "TestPkg::Chassis"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            all_edges = dump_edge_count(dump_dom(srv.url))
        views2 = {"v": self.make_view(
            "V", elements,
            hiddenEdges=["composition|TestPkg::Robot|TestPkg::BigMotor|drive"])}
        with self.serve(views2, "v") as srv2:
            self.assertEqual(dump_edge_count(dump_dom(srv2.url)), all_edges - 1)

    def test_title_shows_active_view_name(self):
        views = {"v": self.make_view("Logical Architecture", ["TestPkg::Motor"])}
        with self.serve(views, "v") as srv:
            self.assertIn("Logical Architecture", dump_dom(srv.url))

    def test_empty_view_shows_hint(self):
        views = {"v": self.make_view("Blank", [])}
        with self.serve(views, "v") as srv:
            dom = dump_dom(srv.url)
            # hint element is present and not hidden when the View has no members
            self.assertRegex(dom, r'<div id="emptyHint"(?! class="hidden")[^>]*>')
            # spec 0036: the method fills a View, not the tree
            self.assertIn("The method activity that owns it adds its elements", dom)
            self.assertNotIn("Check elements in the tree", dom)

    def test_nonempty_view_hides_empty_hint(self):
        views = {"v": self.make_view("V", ["TestPkg::Motor"])}
        with self.serve(views, "v") as srv:
            self.assertIn('id="emptyHint" class="hidden"', dump_dom(srv.url))

    def test_doc_link_marker_rendered(self):
        views = {"v": self.make_view("V", ["TestPkg::Robot"])}
        with self.serve(views, "v", {"docs": {"TestPkg::Robot": "specs/robot.pdf"}}) as srv:
            self.assertEqual(dump_dom(srv.url).count('<text class="docicon"'), 1)

    def test_element_menu_has_no_remove_from_view(self):
        # spec 0036: a View's members come from its method, so the
        # element menu offers no way to drop one. Right-click can't be
        # simulated headless; check the page ships no such item and the
        # menu builder never edits the membership list.
        views = {"v": self.make_view("V", ["TestPkg::Motor"])}
        with self.serve(views, "v") as srv:
            self.assertNotIn("Remove from view", dump_dom(srv.url))
        menu = viewer_js("function nodeMenuItems", "function edgeMenuItems")
        self.assertNotIn("activeView.elements", menu)

    def test_context_menu_container_present_and_empty(self):
        views = {"v": self.make_view("V", ["TestPkg::Motor"])}
        with self.serve(views, "v") as srv:
            self.assertIn('<div id="ctxmenu"></div>', dump_dom(srv.url))

    def test_edges_expose_data_key_for_click_selection(self):
        elements = ["TestPkg::Robot", "TestPkg::BigMotor"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            self.assertIn(
                'data-key="composition|TestPkg::Robot|TestPkg::BigMotor|drive"',
                dump_dom(srv.url))

    def test_singleton_usage_collapsed_when_def_also_a_member(self):
        # BigMotor has one usage (drive). Both members → only the def box.
        elements = ["TestPkg::Robot", "TestPkg::Robot::drive", "TestPkg::BigMotor"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertNotIn('data-id="TestPkg::Robot::drive"', dom)
            self.assertIn('data-id="TestPkg::BigMotor"', dom)
            # type-level composition kept (usage not drawn)
            self.assertIn(
                'data-key="composition|TestPkg::Robot|TestPkg::BigMotor|drive"',
                dom)
            self.assertNotIn('data-key="typing|TestPkg::Robot::drive'
                             '|TestPkg::BigMotor|"', dom)

    def test_singleton_usage_shown_when_def_not_a_member(self):
        elements = ["TestPkg::Robot", "TestPkg::Robot::drive"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertIn('data-id="TestPkg::Robot::drive"', dom)
            self.assertIn('data-key="composition|TestPkg::Robot'
                          '|TestPkg::Robot::drive|"', dom)

    def test_multi_usage_type_still_draws_each_usage_with_def(self):
        # Thermistor has two usages — both stay visible next to the def.
        elements = [
            "P::Reservoir",
            "P::Reservoir::inputTempSensor",
            "P::Reservoir::outputTempSensor",
            "P::Thermistor",
        ]
        with self.serve(
                {"v": self.make_view("V", elements)}, "v",
                text=UsageNodeTests.MODEL) as srv:
            dom = dump_dom(srv.url)
            self.assertIn('data-id="P::Reservoir::inputTempSensor"', dom)
            self.assertIn('data-id="P::Reservoir::outputTempSensor"', dom)
            self.assertIn('data-id="P::Thermistor"', dom)
            self.assertIn(
                'data-key="typing|P::Reservoir::inputTempSensor|P::Thermistor|"',
                dom)

    def test_usage_node_looks_like_part_def_and_hides_type_in_header(self):
        # part usages share part-def styling; header is role only. Omit the
        # type def so singleton collapse does not hide the usage node.
        elements = ["TestPkg::Robot::drive"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertRegex(
                dom,
                r'<g class="node"[^>]*data-id="TestPkg::Robot::drive"')
            self.assertNotRegex(
                dom,
                r'<g class="node usage"[^>]*data-id="TestPkg::Robot::drive"')
            self.assertIn(">drive</text>", dom)
            self.assertNotIn("drive : BigMotor", dom)

    def test_type_level_edge_dropped_once_multi_usage_node_is_shown(self):
        # singleton collapse would keep the type-level edge; use a type with
        # two usages so drawing one usage actually drops its type-level edge.
        type_key = (
            'data-key="composition|P::Reservoir|P::Thermistor|inputTempSensor"')
        elements = ["P::Reservoir", "P::Thermistor"]
        with self.serve(
                {"v": self.make_view("V", elements)}, "v",
                text=UsageNodeTests.MODEL) as srv:
            self.assertIn(type_key, dump_dom(srv.url))
        with self.serve(
                {"v": self.make_view(
                    "V", elements + ["P::Reservoir::inputTempSensor"])}, "v",
                text=UsageNodeTests.MODEL) as srv:
            self.assertNotIn(type_key, dump_dom(srv.url))

    def test_edge_labels_shown_and_parts_hidden_by_default(self):
        # Spec 0033: Display → edge labels defaults to true (role name on
        # the composition edge) and parts to false (no "drive : BigMotor"
        # compartment line).
        elements = ["TestPkg::Robot", "TestPkg::BigMotor"]
        with self.serve({"v": self.make_view("V", elements)}, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertIn(">drive</text>", dom)
            self.assertNotIn(">drive : BigMotor</text>", dom)
        # A View that turns them back the other way keeps its choice.
        view = self.make_view("V", elements,
                              options={"edgeLabels": False, "parts": True})
        with self.serve({"v": view}, "v") as srv:
            dom = dump_dom(srv.url)
            self.assertNotIn(">drive</text>", dom)
            self.assertIn(">drive : BigMotor</text>", dom)

    @staticmethod
    def legend_rows(dom):
        # count only inside the legend div (it precedes the canvas svg);
        # the raw JS source later in the dump also contains the row markup
        segment = dom.split('id="legend"')[1].split('<svg id="canvas"')[0]
        return segment.count('<div class="lrow">')

    def test_legend_lists_only_visible_edge_kinds(self):
        all_elements = [n["id"] for n in parse_sysml(SAMPLE)["nodes"]
                        if not n.get("usageOwner")]
        with self.serve({"v": self.make_view("All", all_elements)}, "v") as srv:
            # specialization, composition, typing, satisfy, and now connector
            # (BigMotor/Chassis's derived connector edge — see ConnectionParserTests)
            self.assertEqual(self.legend_rows(dump_dom(srv.url)), 5)
        # Reqs subpackage only: Req/Fast, connected by a single typing edge
        reqs = {"v": self.make_view(
            "Reqs", ["TestPkg::Reqs::Req", "TestPkg::Reqs::Fast"])}
        with self.serve(reqs, "v") as srv2:
            dom = dump_dom(srv2.url)
            self.assertEqual(self.legend_rows(dom), 1)
            self.assertIn("is a", dom.split('id="legend"')[1][:400])

    def test_bootstrap_creates_traceability_view(self):
        # a folder with no views/ at all gets the Traceability view on
        # first launch (spec 0040), not a Default view of every def
        with ServerFixture(text=TRACE_SAMPLE, views={}) as srv:
            dom = dump_dom(srv.url)
            listed = json.loads(srv.get("/api/views"))
            self.assertEqual([v["id"] for v in listed], ["traceability"])
            self.assertEqual(listed[0]["name"], "Traceability")
            self.assertEqual(listed[0]["kind"], "traceability")
            self.assertEqual(listed[0]["elementCount"], 9)
        self.assertEqual(dom.count('class="node'), 9)
        self.assertIn('data-id="Verification::StopTest"', dom)
        self.assertNotIn('data-id="Stakeholders::Pump"', dom)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class WarningBannerRenderingTests(unittest.TestCase):
    """Validation warnings surface in the viewer: a ⚠ counter in the
    toolbar and the messages in the (initially hidden) warnings banner."""

    def test_warning_counter_and_banner_content(self):
        bad = "package P { part def A { satisfy MISSING; } }"
        with ServerFixture(text=bad) as srv:
            dom = dump_dom(srv.url)
        self.assertIn("⚠ 1", dom)
        self.assertIn("unresolved satisfy target 'MISSING'", dom)

    def test_clean_model_hides_warning_button(self):
        with ServerFixture() as srv:  # SAMPLE is warning-free
            dom = dump_dom(srv.url)
        # button stays hidden and empty: no "⚠ <count>" text anywhere
        self.assertNotRegex(dom, r"⚠ \d")


def dump_edge_count(dom):
    return dom.count('class="edge')


def node_segment(dom, node_id):
    """Slice of the DOM covering one node's <g class="node...">, from its
    own opening tag up to the next node's opening tag (or the layer's end).
    Good enough for a containment check (e.g. "does this node have the
    activity icon") without a full HTML parser."""
    starts = [m.start() for m in re.finditer(r'<g class="node[^"]*" data-id="', dom)]
    idx = dom.index(f'data-id="{node_id}"')
    start = max(s for s in starts if s <= idx)
    later = [s for s in starts if s > start]
    end = min(later) if later else len(dom)
    return dom[start:end]


def tree_classes(dom):
    m = re.search(r'<div id="tree"(?: class="([^"]*)")?', dom)
    assert m, "tree div not found"
    return (m.group(1) or "").split()


def elem_row(dom, name):
    """The tree row <div class="elem ..."> for the element labeled `name`
    (rows have no nested <div>, so the first </div> closes the row)."""
    for row in re.findall(r'<div class="elem[^"]*"[^>]*>.*?</div>', dom, re.S):
        if f">{name}</span>" in row:
            return row
    raise AssertionError(f"tree row for {name!r} not found")


def pkg_row(dom, name):
    """The tree package header <div class="pkg">...</div> for package
    `name` (its own </div> closes it — the sibling .pkg-body is appended
    after, not nested inside, so this can't overrun into the body)."""
    for row in re.findall(r'<div class="pkg"[^>]*>.*?</div>', dom, re.S):
        if row.endswith(f"{name}</div>"):
            return row
    raise AssertionError(f"tree package header for {name!r} not found")


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ElementTreeRenderingTests(unittest.TestCase):
    """Left-side element tree: lists every model element grouped by
    package and shows whether each is a member of the active View (and
    thus on the canvas). Read-only: its checkboxes are disabled (spec
    0036)."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()  # auto-seeded "Default" view with all 8 elements

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def render(self, layout=None):
        if layout is None:
            self.srv.layout_path.unlink(missing_ok=True)
        else:
            self.srv.layout_path.write_text(json.dumps(layout), encoding="utf-8")
        return dump_dom(self.srv.url)

    def test_tree_open_and_enabled_by_default(self):
        # "open" is the default preference, but the panel only reaches the
        # screen in Expert mode, which is never on when the page opens
        # (spec 0047) — see ExpertModeRenderingTests for the panel showing
        classes = tree_classes(self.render())
        self.assertNotIn("disabled", classes)
        page = self.srv.get("/")
        self.assertIn("let treeOpen = true", page)
        self.assertIn('setTreeOpen("treeOpen" in layout ? layout.treeOpen : true);',
                      page)

    def test_tree_panel_hidden_via_saved_option(self):
        classes = tree_classes(self.render({"treeOpen": False}))
        self.assertIn("hidden", classes)

    def test_tree_lists_every_element_and_package_header(self):
        dom = self.render()
        # singleton part usages (robot1, drive, …) are hidden — defs only
        for name in ["Motor", "BigMotor", "Wheel", "Chassis", "Robot",
                     "Req", "Fast"]:
            elem_row(dom, name)  # raises if the row is missing
        with self.assertRaises(AssertionError):
            elem_row(dom, "robot1")
        self.assertIn(">Reqs<", dom.split('id="tree"')[1].split('<svg id="canvas"')[0])

    def test_checkbox_checked_for_view_member(self):
        dom = self.render()  # default view = every element
        row = elem_row(dom, "Motor")
        self.assertIn("checked", row)
        self.assertNotIn("dimmed", row)

    def test_checkbox_unchecked_and_dimmed_for_non_member(self):
        views = {"v": {"name": "V", "elements": ["TestPkg::Motor"], "nodes": {},
                        "hiddenEdges": [], "view": None, "options": {}}}
        with ServerFixture(views=views) as srv:
            srv.layout_path.write_text(json.dumps({"activeView": "v"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            motor_row = elem_row(dom, "Motor")
            self.assertIn("checked", motor_row)
            self.assertNotIn("dimmed", motor_row)
            wheel_row = elem_row(dom, "Wheel")
            self.assertNotIn("checked", wheel_row)
            self.assertIn("dimmed", wheel_row)

    def test_tree_checkboxes_are_read_only(self):
        # spec 0036: every element and package checkbox only shows
        # membership; none can be ticked
        dom = self.render()
        tree = dom.split('id="tree"')[1].split('<svg id="canvas"')[0]
        boxes = re.findall(r'<input type="checkbox"[^>]*>', tree)
        self.assertTrue(boxes)
        for box in boxes:
            self.assertIn("disabled", box)

    def test_dot_classes_reflect_element_kind(self):
        dom = self.render()
        self.assertIn("k-req", elem_row(dom, "Fast"))
        # parts match part defs (uncolored); no k-usage tint
        self.assertNotIn("k-req", elem_row(dom, "Motor"))
        self.assertNotIn("k-usage", elem_row(dom, "Motor"))

    def test_tree_hides_singleton_part_usages_keeps_multi_usages(self):
        with ServerFixture(text=UsageNodeTests.MODEL, views={
            "v": {"name": "V", "elements": ["P::Thermistor"], "nodes": {},
                  "hiddenEdges": [], "view": None, "options": {}},
        }) as srv:
            srv.layout_path.write_text(
                json.dumps({"activeView": "v"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            # two Thermistor roles stay listed; a one-off Controller role
            # would be hidden — Controller has no usage in this fixture
            elem_row(dom, "inputTempSensor")
            elem_row(dom, "outputTempSensor")
            elem_row(dom, "Thermistor")

    def test_package_checkbox_checked_when_all_descendants_are_members(self):
        dom = self.render()  # default view = every element
        self.assertIn("checked", pkg_row(dom, "Reqs"))
        # TestPkg is the top-level package covering all 8 elements incl. Reqs
        self.assertIn("checked", pkg_row(dom, "TestPkg"))

    def test_package_checkbox_unchecked_when_no_descendants_are_members(self):
        views = {"v": {"name": "V", "elements": ["TestPkg::Motor"], "nodes": {},
                        "hiddenEdges": [], "view": None, "options": {}}}
        with ServerFixture(views=views) as srv:
            srv.layout_path.write_text(json.dumps({"activeView": "v"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertNotIn("checked", pkg_row(dom, "Reqs"))

    def test_package_checkbox_reflects_nested_subpackage_membership(self):
        # a view containing only the Reqs subpackage's elements: Reqs itself
        # is fully covered, but the outer TestPkg (which also has Motor,
        # Robot, ...) is only partially covered, so it must NOT read checked
        views = {"v": {"name": "V",
                        "elements": ["TestPkg::Reqs::Req", "TestPkg::Reqs::Fast"],
                        "nodes": {}, "hiddenEdges": [], "view": None, "options": {}}}
        with ServerFixture(views=views) as srv:
            srv.layout_path.write_text(json.dumps({"activeView": "v"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn("checked", pkg_row(dom, "Reqs"))
            self.assertNotIn("checked", pkg_row(dom, "TestPkg"))


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ExpertModeRenderingTests(unittest.TestCase):
    """Spec 0044: the page opens in Standard mode, which already edits
    (drag, the edit bars, the right-click menu). The Expert button adds
    the element tree, Display, More, Save, Revert, and new view.
    Spec 0047: Expert is a choice for the open page. It is never saved,
    and a flag an older layout.json saved is ignored."""

    EXPERT_ONLY_IDS = ["treeBtn", "newViewBtn", "saveBtn", "revertBtn"]
    EXPERT_ONLY_MENUS = ["displayWrap", "moreWrap"]

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def render(self, layout=None):
        if layout is None:
            self.srv.layout_path.unlink(missing_ok=True)
        else:
            self.srv.layout_path.write_text(json.dumps(layout), encoding="utf-8")
        return dump_dom(self.srv.url)

    def body_classes(self, dom):
        m = re.search(r'<body(?: class="([^"]*)")?', dom)
        assert m, "body tag not found"
        return (m.group(1) or "").split()

    def test_standard_mode_by_default_and_hides_the_tree(self):
        dom = self.render()
        self.assertNotIn("expert", self.body_classes(dom))
        # the tree is an Expert control, so it is off screen even though
        # treeOpen (the user's preference) is still true
        self.assertIn("hidden", tree_classes(dom))

    def test_a_saved_expert_flag_still_opens_in_standard_mode(self):
        # spec 0047: layout.json belongs to the project, so what an older
        # version saved there does not decide how the page opens
        dom = self.render({"expertMode": True})
        self.assertNotIn("expert", self.body_classes(dom))
        self.assertIn("hidden", tree_classes(dom))
        self.assertRegex(
            dom, r'<button[^>]*id="expertBtn"[^>]*aria-pressed="false"')

    # The Expert button itself, run standalone: --dump-dom cannot click.
    def expert_harness(self, tree_open, steps):
        setup = "\n".join([
            "document.body.innerHTML += '<div id=\"tree\" class=\"hidden\"></div>"
            "<button id=\"expertBtn\" aria-pressed=\"false\"></button>';",
            "const treeEl = document.getElementById('tree');",
            "const TREE_WIDTH = 260;",
            "let expertMode = false, treeOpen = %s;" % json.dumps(tree_open),
            "let rebuilds = 0, dirtied = 0;",
            "function chromeTop() {}",
            "function updateEmptyHint() {}",
            "function syncActivityBar() {}",
            "function rebuild() { rebuilds++; }",
            "function setDirty() { dirtied++; }",
            viewer_js("function treeVisible()", "function updateEmptyHint()"),
            viewer_js('document.getElementById("expertBtn").addEventListener',
                      'document.getElementById("treeBtn").addEventListener'),
            "const btn = document.getElementById('expertBtn');",
            "function snap() {",
            "  return { expert: document.body.classList.contains('expert'),",
            "           treeHidden: treeEl.classList.contains('hidden'),",
            "           pressed: btn.getAttribute('aria-pressed'),",
            "           on: btn.classList.contains('on'), rebuilds, dirtied };",
            "}",
            "const out = [];",
            "setExpertMode(expertMode); out.push(snap());",   # as init() does
        ] + ["btn.click(); out.push(snap());"] * steps)
        return run_js(setup, "out")

    def test_expert_button_shows_the_tree_and_back(self):
        opened, on, off = self.expert_harness(True, 2)
        self.assertEqual((opened["expert"], opened["treeHidden"]), (False, True))
        self.assertEqual((on["expert"], on["treeHidden"]), (True, False))
        self.assertEqual((off["expert"], off["treeHidden"]), (False, True))
        self.assertEqual([opened["rebuilds"], on["rebuilds"], off["rebuilds"]],
                         [0, 1, 2])

    def test_expert_mode_respects_the_tree_open_preference(self):
        _, on = self.expert_harness(False, 1)
        self.assertTrue(on["expert"])
        self.assertTrue(on["treeHidden"])

    def test_expert_mode_is_not_written_to_the_layout(self):
        # spec 0047: nothing of the choice is saved, so the button leaves
        # the layout clean and save() has no expertMode to write
        _, on, off = self.expert_harness(True, 2)
        self.assertEqual((on["dirtied"], off["dirtied"]), (0, 0))
        page = self.srv.get("/")
        self.assertNotIn("layout.expertMode", page)
        stale = page.split("const STALE_LAYOUT_KEYS")[1].split("];")[0]
        self.assertIn('"expertMode"', stale)

    def test_expert_controls_are_marked_expert_only(self):
        dom = self.render()
        for el_id in self.EXPERT_ONLY_IDS:
            m = re.search(r'<button[^>]*id="%s"[^>]*>' % el_id, dom)
            self.assertIsNotNone(m, f"{el_id} not found")
            self.assertIn("expert-only", m.group(0), el_id)
        # Display and More are hidden as whole menus
        for wrap_id in self.EXPERT_ONLY_MENUS:
            m = re.search(r'<div[^>]*id="%s"[^>]*>' % wrap_id, dom)
            self.assertIsNotNone(m, f"{wrap_id} not found")
            self.assertIn("expert-only", m.group(0), wrap_id)
        display = dom.split('id="displayWrap"')[1].split('id="moreWrap"')[0]
        more = dom.split('id="moreWrap"')[1].split('class="grow"')[0]
        self.assertIn('id="displayBtn"', display)
        for item_id in ["moreBtn", "reloadBtn", "renameViewBtn",
                        "deleteViewBtn", "unhideBtn"]:
            self.assertIn('id="%s"' % item_id, more, item_id)
        self.assertNotIn("edit-only", dom)

    def test_standard_controls_stay_available(self):
        dom = self.render()
        for el_id in ["fitBtn", "expertBtn", "zoomIn", "zoomOut", "copyLinkBtn",
                      "projectsBtn", "undoBtn", "redoBtn",
                      "assistantToggle"]:
            m = re.search(r'<button[^>]*id="%s"[^>]*>' % el_id, dom)
            self.assertIsNotNone(m, f"{el_id} not found")
            self.assertNotIn("expert-only", m.group(0), el_id)
        # the views panel is not an Expert control either
        panel = re.search(r'<nav[^>]*id="nav"[^>]*>', dom)
        self.assertIsNotNone(panel, "views panel not found")
        self.assertNotIn("expert-only", panel.group(0))
        self.assertIn("has-nav", self.body_classes(dom))
        self.assertNotIn("expert", self.body_classes(dom))
        # the menus open below the header when Expert shows them
        self.assertNotIn("overflow-x: auto", dom)

    def test_toggle_button_present_and_reflects_state(self):
        off = self.render()
        self.assertRegex(off, r'<button[^>]*id="expertBtn"[^>]*aria-pressed="false"[^>]*>Expert</button>')
        _, on, back = self.expert_harness(True, 2)
        self.assertEqual((on["pressed"], on["on"]), ("true", True))
        self.assertEqual((back["pressed"], back["on"]), ("false", False))

    def test_edit_bars_show_in_standard_mode(self):
        # Standard mode edits: no CSS rule hides an edit bar outside
        # Expert mode, and the gestures do not wait for it
        dom = self.render()
        self.assertNotIn("body:not(.expert) #activityBar", dom)
        self.assertNotIn("body:not(.expert) #contextBar", dom)
        self.assertNotIn("body:not(.expert) #stakeholderBar", dom)
        page = self.srv.get("/")
        self.assertNotIn("if (!expertMode) return;", page)
        self.assertNotIn("&& expertMode", page)
        self.assertIn("function swallowClick()", page)

    def test_empty_view_hint_points_at_the_method(self):
        # spec 0036: the hint does not depend on the mode, because neither
        # mode adds elements from the tree any more
        views = {"v": {"name": "V", "elements": [], "nodes": {},
                       "hiddenEdges": [], "view": None, "options": {}}}
        with ServerFixture(views=views) as srv:
            srv.layout_path.write_text(
                json.dumps({"activeView": "v"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn(
                "The method activity that owns it adds its elements.", dom)
            self.assertNotIn("Turn Edit on to add elements.", dom)
        hint = viewer_js("function updateEmptyHint()", "function openChat()")
        self.assertNotIn("expertMode", hint)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ElementTreeReadOnlyTests(unittest.TestCase):
    """Spec 0036: the element tree cannot change a View. Ticking or
    unticking a checkbox leaves the members and positions as they were."""

    TREE_JS = None
    SETUP = (
        'let mode = "bdd";\n'
        'let activeView = { elements: ["TestPkg::Motor"],\n'
        '                    nodes: { "TestPkg::Motor": { x: 111, y: 222 } } };\n'
        'let nodes = {};\n'
        'let dirty = false;\n'
        'function posMap() { return activeView.nodes; }\n'
        'function rebuild() {}\n'
        'function setDirty(v) { dirty = v; }\n'
        'function finishHistory() {}\n'
        'function treeDotClass() { return ""; }\n'
        'function selectNode() {}\n'
        'function centerOn() {}\n'
    )
    RESULT = "{ elements: activeView.elements, nodes: activeView.nodes, dirty, " \
             "disabled: [...document.querySelectorAll('input')].map(c => c.disabled) }"

    @classmethod
    def setUpClass(cls):
        cls.TREE_JS = viewer_js("function renderTreeElem", "function renderTree()")

    def tick(self, render_call, checked):
        js = (self.SETUP + self.TREE_JS + "\n" + render_call + "\n"
              "for (const cb of document.querySelectorAll('input[type=checkbox]')) {\n"
              f"  cb.checked = {'true' if checked else 'false'};\n"
              "  cb.dispatchEvent(new Event('change'));\n"
              "}\n")
        return run_js(js, self.RESULT)

    def assert_unchanged(self, out):
        self.assertEqual(out["elements"], ["TestPkg::Motor"])
        self.assertEqual(out["nodes"], {"TestPkg::Motor": {"x": 111, "y": 222}})
        self.assertFalse(out["dirty"])
        self.assertTrue(out["disabled"])
        self.assertTrue(all(out["disabled"]))

    def test_ticking_an_element_checkbox_changes_nothing(self):
        for name, checked in (("Motor", False), ("Wheel", True)):
            with self.subTest(name=name):
                call = (f'renderTreeElem({{ id: "TestPkg::{name}", name: "{name}",'
                        ' kind: "part def" }, document.body);')
                self.assert_unchanged(self.tick(call, checked))

    def test_ticking_a_package_checkbox_changes_nothing(self):
        call = ('renderTreePkg("TestPkg", { children: new Map(), elems: ['
                '{ id: "TestPkg::Motor", name: "Motor", kind: "part def" },'
                '{ id: "TestPkg::Wheel", name: "Wheel", kind: "part def" }] },'
                ' document.body, false);')
        for checked in (True, False):
            with self.subTest(checked=checked):
                self.assert_unchanged(self.tick(call, checked))


CONNECTOR_SAMPLE = """
package ConnPkg {
    part def Pump;
    part def Valve;
    part def Box {
        part pump : Pump;
        part valve : Valve;
        connection flowRate : pump.out to valve.in;
    }
}
"""


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ConnectorRenderingTests(unittest.TestCase):
    """A `connect`/`connection` statement inside a part def is really a
    relationship between the part defs it wires together, so it surfaces as
    a connector edge directly in the block definition diagram — no separate
    drilldown mode needed to see it."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture(text=CONNECTOR_SAMPLE)

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def test_connector_edge_and_legend_row_shown_in_bdd_view(self):
        dom = dump_dom(self.srv.url)
        self.assertIn('class="edge connector"', dom)
        legend = dom.split('id="legend"')[1].split('<svg id="canvas"')[0]
        self.assertIn("connector", legend)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class UseCaseRenderingTests(unittest.TestCase):
    """Actors, use cases and their associations render in the ordinary
    block definition diagram (there is no separate use case diagram mode)."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture(USE_CASE_SAMPLE)
        cls.dom = dump_dom(cls.srv.url)

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def test_nested_actor_and_subject_render_as_association_edges(self):
        # Start->System, Start->Operator, Stop->Operator; Helper has none
        self.assertEqual(self.dom.count('class="edge association"'), 3)

    def test_association_legend_row_shown(self):
        legend = self.dom.split('id="legend"')[1].split('<svg id="canvas"')[0]
        self.assertIn("association (actor/subject ↔ use case)", legend)

    def test_actor_and_usecase_defs_get_distinct_css_classes(self):
        self.assertIn('class="node actor"', self.dom)
        self.assertIn('class="node usecase"', self.dom)

    def test_no_use_case_diagram_chrome(self):
        self.assertNotIn("drilldownBackBtn", self.dom)
        self.assertNotIn("ucdicon", self.dom)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ActivityRenderingTests(unittest.TestCase):
    """Activity diagrams are first-class Views. Tests open one the way a
    saved session does: `activeView` in layout.json names the activity View
    the viewer auto-creates on startup ("Activity — Interaction")."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture(ACTIVITY_SAMPLE)

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def render(self, layout):
        self.srv.layout_path.write_text(json.dumps(layout), encoding="utf-8")
        return dump_dom(self.srv.url)

    ACTIVITY_LAYOUT = {"activeView": "activity-interaction"}
    BDD_LAYOUT = {"nodes": {}, "selectedPackage": None}

    def test_activity_shows_action_and_control_boxes_not_the_owner(self):
        dom = self.render(self.ACTIVITY_LAYOUT)
        self.assertIn(">Step one</text>", dom)
        self.assertIn(">Step two</text>", dom)
        self.assertIn('class="node start"', dom)
        self.assertIn('class="node end"', dom)
        self.assertNotIn(">▶ start</text>", dom)
        self.assertNotIn(">Interaction</text>", dom)

    def test_flow_edges_connect_the_succession_chain(self):
        # start->stepOne, stepOne->stepTwo, stepTwo->done
        dom = self.render(self.ACTIVITY_LAYOUT)
        self.assertEqual(dom.count('class="edge flow"'), 3)

    def test_item_flows_are_not_drawn(self):
        # Spec 0031: a `flow` line in the model loads but is not drawn.
        sample = """
        package Clinic {
            part def Nurse;
            use case def Treat {
                actor nurse : Nurse {
                    perform Assess;
                    perform TreatPatient;
                }
                action Assess {
                    out item payload;
                }
                action TreatPatient {
                    in item payload;
                }
                first start then Assess;
                first Assess then TreatPatient;
                first TreatPatient then done;
                flow Assess.payload to TreatPatient.payload;
            }
        }
        """
        srv = ServerFixture(sample)
        try:
            srv.layout_path.write_text(json.dumps(
                {"activeView": "activity-treat"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn(">Assess</text>", dom)
            self.assertEqual(dom.count('class="edge flow"'), 3)
            self.assertNotIn("itemflow", dom)
            self.assertNotIn(">payload</text>", dom)
        finally:
            srv.close()

    def test_decision_diamond_and_yes_no_labels(self):
        sample = """
        package DecPkg {
            part def Interaction {
                perform action go {
                    action yesPath;
                    then done;
                    first start;
                    then decide;
                      if yes then yesPath;
                      else done;
                }
            }
        }
        """
        srv = ServerFixture(sample)
        try:
            srv.layout_path.write_text(json.dumps(
                {"activeView": "activity-interaction"}), encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn('class="node decision', dom)
            self.assertIn(">yes</text>", dom)
            self.assertIn(">no</text>", dom)
            # start->decide, decide->yesPath, decide->done, yesPath->done
            self.assertEqual(dom.count('class="edge flow"'), 4)
        finally:
            srv.close()

    def test_lane_labels_shown_for_performing_roles(self):
        dom = self.render(self.ACTIVITY_LAYOUT)
        self.assertIn(">Alice<", dom)
        self.assertIn(">Bob<", dom)

    def test_lanes_are_vertical_columns(self):
        # each swimlane is a tall column (height > width), not a wide row
        dom = self.render(self.ACTIVITY_LAYOUT)
        rects = re.findall(
            r'<g class="lane">\s*<rect[^>]*\bwidth="([^"]+)"[^>]*\bheight="([^"]+)"'
            r'|<g class="lane">\s*<rect[^>]*\bheight="([^"]+)"[^>]*\bwidth="([^"]+)"',
            dom,
        )
        self.assertGreaterEqual(len(rects), 2, "expected alice and bob lanes")
        for m in rects:
            w = float(m[0] or m[3])
            h = float(m[1] or m[2])
            self.assertGreater(h, w, f"lane should be vertical (h={h} w={w})")

    def test_actions_locked_to_distinct_lane_x(self):
        # alice/stepOne and bob/stepTwo get different data-lane-x. A horizontal
        # drag of an action moves it to the lane under the pointer.
        dom = self.render(self.ACTIVITY_LAYOUT)
        step_one = node_segment(dom, "ActPkg::Interaction::act::stepOne")
        step_two = node_segment(dom, "ActPkg::Interaction::act::stepTwo")
        x1 = re.search(r'data-lane-x="([^"]+)"', step_one)
        x2 = re.search(r'data-lane-x="([^"]+)"', step_two)
        self.assertIsNotNone(x1, step_one)
        self.assertIsNotNone(x2, step_two)
        self.assertNotEqual(x1.group(1), x2.group(1))

    def test_activity_view_listed_and_dropdown_stays_enabled(self):
        # first-class View, not a drilldown: the view picker stays usable
        # and lists the auto-created Activity — <owner> entry
        act_dom = self.render(self.ACTIVITY_LAYOUT)
        panel = act_dom.split('<nav id="nav"')[1].split("</nav>")[0]
        m = re.search(r'<button[^>]*>'
                      r'<span class="ov-name">Activity — Interaction</span>'
                      r'<span class="ov-kind">Activity</span>', panel)
        self.assertIsNotNone(m, "the activity view is not in the views panel")
        self.assertNotIn("disabled", m.group(0))
        listed = json.loads(self.srv.get("/api/views"))
        self.assertTrue(any(v.get("kind") == "activity" and
                            v.get("activityOwner") == "ActPkg::Interaction"
                            for v in listed))

    def test_unknown_active_view_falls_back_to_the_first_bdd_view(self):
        dom = self.render({"activeView": "no-such-view"})
        self.assertIn('data-id="ActPkg::Interaction"', dom)
        self.assertNotIn('data-id="ActPkg::Interaction::act::', dom)

    def test_activity_icon_shown_on_owner_element(self):
        dom = self.render(self.BDD_LAYOUT)
        self.assertIn('class="activityicon"',
                       node_segment(dom, "ActPkg::Interaction"))

    def test_activity_icon_not_shown_on_element_without_activity(self):
        dom = self.render(self.BDD_LAYOUT)
        self.assertNotIn('class="activityicon"', node_segment(dom, "ActPkg::Alice"))


# A use case whose two decisions have their branches stacked in one lane:
# the "else" arrow of `decide1` would run straight down through GrabAndPlace,
# and GrabAndPlace's arrow to `merge1` through PlaceOnUnknownShelf.
STACKED_BRANCHES_SAMPLE = """
package Daycare {
    part def Staff;
    part def Vacuum;
    use case def CleanClassroom {
        actor staff : Staff {
            perform OpenCloset;
            perform RetrieveVacuum;
        }
        actor vacuum : Vacuum {
            perform StartVacuum;
            perform CheckDatabase;
            perform GrabAndPlace;
            perform PlaceOnUnknownShelf;
            perform CheckForDamage;
            perform SendPictureToDirector;
            perform PlaceOnDangerousShelf;
            perform ContinueScanning;
        }
        action OpenCloset;
        action RetrieveVacuum;
        action StartVacuum;
        action CheckDatabase;
        action GrabAndPlace;
        action PlaceOnUnknownShelf;
        action CheckForDamage;
        action SendPictureToDirector;
        action PlaceOnDangerousShelf;
        action ContinueScanning;
        decide decide1;
        decide decide2;
        merge merge1;
        merge merge2;
        attribute identified : Boolean;
        attribute damaged : Boolean;
        first start then OpenCloset;
        first OpenCloset then RetrieveVacuum;
        first RetrieveVacuum then StartVacuum;
        first StartVacuum then CheckDatabase;
        first CheckDatabase then decide1;
        if identified then GrabAndPlace;
        else PlaceOnUnknownShelf;
        first GrabAndPlace then merge1;
        first PlaceOnUnknownShelf then merge1;
        first merge1 then CheckForDamage;
        first CheckForDamage then decide2;
        if damaged then SendPictureToDirector;
        else merge2;
        first SendPictureToDirector then PlaceOnDangerousShelf;
        first PlaceOnDangerousShelf then merge2;
        first merge2 then ContinueScanning;
        first ContinueScanning then done;
    }
}
"""


def activity_geometry(dom):
    """Node boxes {id: (x, y, w, h)} and flow arrows [(from, to, points)]
    read back from a dumped activity view."""
    boxes = {}
    for m in re.finditer(
            r'<g class="node[^"]*" data-id="([^"]+)"[^>]*'
            r'transform="translate\(([-\d.]+),([-\d.]+)\)"', dom):
        seg = node_segment(dom, m.group(1))
        x, y = float(m.group(2)), float(m.group(3))
        rect = re.search(r'<rect class="(?:body|bar)"[^>]*>', seg)
        poly = re.search(r'<polygon class="body" points="([^"]+)"', seg)
        circle = re.search(r'<circle[^>]*\br="([\d.]+)"', seg)
        if rect:
            w = float(re.search(r'\bwidth="([\d.]+)"', rect.group(0)).group(1))
            h = float(re.search(r'\bheight="([\d.]+)"', rect.group(0)).group(1))
        elif poly:
            pts = [float(v) for v in re.split(r"[ ,]+", poly.group(1).strip())]
            w, h = max(pts[0::2]), max(pts[1::2])
        else:
            w = h = 2 * float(circle.group(1)) + 2
        boxes[m.group(1)] = (x, y, w, h)
    arrows = []
    for m in re.finditer(
            r'<g class="edge flow" data-key="flow\|([^|]+)\|([^|]+)\|[^"]*">'
            r'.*?<path class="wire"[^>]*\bd="([^"]+)"', dom, re.S):
        nums = [float(v) for v in re.findall(r"-?[\d.]+", m.group(3))]
        arrows.append((m.group(1), m.group(2), list(zip(nums[0::2], nums[1::2]))))
    return boxes, arrows


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ActivityLayoutTests(unittest.TestCase):
    """Spec 0054: rows 1.5 step heights apart, and arrows that neither cross
    a step nor lie on top of another arrow."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture(STACKED_BRANCHES_SAMPLE)
        cls.srv.layout_path.write_text(json.dumps(
            {"activeView": "activity-cleanclassroom"}), encoding="utf-8")
        cls.boxes, cls.arrows = activity_geometry(dump_dom(cls.srv.url))

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def box(self, name):
        return self.boxes["Daycare::CleanClassroom::act::" + name]

    def test_gap_between_steps_is_one_and_a_half_step_heights(self):
        self.assertEqual(len(self.arrows), 17, self.arrows)
        for upper, lower in (("OpenCloset", "RetrieveVacuum"),
                             ("SendPictureToDirector", "PlaceOnDangerousShelf")):
            _, y1, _, h1 = self.box(upper)
            _, y2, _, _ = self.box(lower)
            self.assertEqual(y2 - (y1 + h1), 1.5 * h1, (upper, lower))

    def test_steps_of_a_lane_line_up_on_one_axis(self):
        centers = {self.box(n)[0] + self.box(n)[2] / 2
                   for n in ("StartVacuum", "CheckDatabase", "decide1",
                             "GrabAndPlace", "PlaceOnUnknownShelf", "merge1")}
        self.assertEqual(len(centers), 1, centers)

    def test_arrows_do_not_cross_steps(self):
        for src, dst, pts in self.arrows:
            for node_id, (x, y, w, h) in self.boxes.items():
                if node_id in (src, dst):
                    continue
                for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                    crosses = (max(x1, x2) > x and min(x1, x2) < x + w
                               and max(y1, y2) > y and min(y1, y2) < y + h)
                    self.assertFalse(crosses, f"{src} -> {dst} crosses {node_id}")

    def test_arrows_do_not_overlap_each_other(self):
        segs = []
        for src, dst, pts in self.arrows:
            for p, q in zip(pts, pts[1:]):
                segs.append(((src, dst), p, q))
        for i, (e1, p, q) in enumerate(segs):
            for e2, s, u in segs[i + 1:]:
                if e1 == e2:
                    continue
                for axis in (0, 1):
                    other = 1 - axis
                    if not (p[axis] == q[axis] == s[axis] == u[axis]):
                        continue
                    lo = max(min(p[other], q[other]), min(s[other], u[other]))
                    hi = min(max(p[other], q[other]), max(s[other], u[other]))
                    self.assertLessEqual(hi - lo, 0, f"{e1} overlaps {e2}")


VIEWER_HTML = SRC / "system_explorer" / "viewer.html"


def viewer_js(start_marker, end_marker):
    """The slice of viewer.html's script between two source markers.

    Lets a test run a piece of the viewer's own JavaScript standalone,
    against stubs, instead of only asserting that its source is shipped.
    """
    src = VIEWER_HTML.read_text(encoding="utf-8")
    start = src.index(start_marker)
    return src[start:src.index(end_marker, start)]


def _without_options(name, text):
    """A generated file for comparing with the example.

    Spec 0033: a generator leaves a new View's options empty, and the
    example Views carry the display defaults. The options are the
    reader's display choice, not generated content, so a View is
    compared without them.
    """
    name = str(name).replace("\\", "/")
    if not (name.startswith("views/") and name.endswith(".json")):
        return text
    data = json.loads(text)
    data.pop("options", None)
    return data


def run_js(setup, expr):
    """Evaluate `expr` in a headless page with `setup` JS run first.

    Returns the parsed JSON of `expr`. The page is a local file, so no
    server is involved — used for viewer logic that a right-click would
    normally drive (which --dump-dom can't simulate).
    """
    page = (
        # The file is written as UTF-8. Say so, or the browser may guess
        # another encoding and a character such as "·" comes back changed.
        "<!doctype html><meta charset=\"utf-8\"><body><pre id=\"out\"></pre><script>\n"
        + setup
        + "\ndocument.getElementById('out').textContent = "
        + f"JSON.stringify({expr});\n</script></body>"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "harness.html"
        path.write_text(page, encoding="utf-8")
        dom = dump_dom(path.resolve().as_uri())
    body = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S).group(1)
    for esc, ch in (("&quot;", '"'), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&")):
        body = body.replace(esc, ch)
    return json.loads(body)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class DocCloudLinkTests(unittest.TestCase):
    """Spec 0064: the documentation-link dialog guides the user to a
    Google Drive, SharePoint / OneDrive or Dropbox share link. The
    dialog's own code runs standalone against stub modal elements."""

    DOC_JS = None

    @classmethod
    def setUpClass(cls):
        cls.DOC_JS = viewer_js("// Cloud drives a documentation link can come from",
                               "// Folder-tree browser rooted")

    STUBS = (
        "document.body.insertAdjacentHTML('beforeend',"
        " '<div id=\"modalOverlay\" class=\"hidden\"><div id=\"modalHead\"></div>"
        "<div id=\"modalBody\"></div><div id=\"modalFoot\"></div></div>');\n"
        "const modalHead = document.getElementById('modalHead');\n"
        "const modalBody = document.getElementById('modalBody');\n"
        "const modalFoot = document.getElementById('modalFoot');\n"
        "const modalOverlay = document.getElementById('modalOverlay');\n"
        "const layout = { docs: {} };\n"
        "const opened = [];\n"
        "window.open = (url, target) => { opened.push([url, target]); return null; };\n"
        "function escapeHtml(s) { return String(s).replace(/&/g,'&amp;')"
        ".replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;'); }\n"
        "let dirty = false, closed = false;\n"
        "function rebuild() {}\n"
        "function setDirty(v) { dirty = v; }\n"
        "function closeModal() { closed = true; }\n"
        "function finishHistory() {}\n"
        "function openFileBrowser() {}\n"
    )

    def run_doc(self, expr):
        return run_js(self.STUBS + self.DOC_JS, expr)

    def test_provider_is_recognized_from_the_link(self):
        got = self.run_doc("""[
          "https://drive.google.com/file/d/abc/view?usp=sharing",
          "https://docs.google.com/document/d/abc/edit",
          "https://contoso.sharepoint.com/:b:/s/team/EabC?e=x",
          "https://contoso-my.sharepoint.com/personal/a/Documents/x.pdf",
          "https://1drv.ms/b/s!abc",
          "https://www.dropbox.com/scl/fi/abc/spec.pdf?dl=0",
          "https://example.com/spec.pdf",
          "https://notgoogle.com.evil.net/x",
          "docs/spec.pdf",
        ].map(l => (docCloudOf(l) || {id: null}).id)""")
        self.assertEqual(got, ["gdrive", "gdrive", "sharepoint", "sharepoint",
                               "sharepoint", "dropbox", None, None, None])

    def test_menu_label_names_the_drive(self):
        got = self.run_doc("""[
          docLinkLabel("https://drive.google.com/file/d/abc/view?usp=sharing"),
          docLinkLabel("https://www.dropbox.com/scl/fi/abc/spec.pdf?dl=0"),
          docLinkLabel("https://example.com/spec.pdf"),
          docLinkLabel("docs/spec.pdf"),
        ]""")
        self.assertEqual(got, ["Google Drive", "Dropbox", "", "spec.pdf"])

    def test_dialog_offers_the_drives_and_their_steps(self):
        got = self.run_doc("""(() => {
          openDocDialog("Pump", "");
          const buttons = [...modalBody.querySelectorAll(".docCloudBtn")]
            .map(b => b.textContent);
          const stepsHiddenAtFirst = document.getElementById("docCloudSteps")
            .classList.contains("hidden");
          modalBody.querySelector('[data-cloud="sharepoint"]').click();
          const steps = document.getElementById("docCloudSteps");
          const input = document.getElementById("docPathInput");
          input.value = "https://www.dropbox.com/scl/fi/abc/spec.pdf?dl=0";
          input.dispatchEvent(new Event("input"));
          const hint = document.getElementById("docLinkHint").textContent;
          document.getElementById("docOkBtn").click();
          return {
            head: modalHead.textContent, buttons, stepsHiddenAtFirst,
            stepsShown: !steps.classList.contains("hidden"),
            steps: steps.textContent.replace(/\\s+/g, " "),
            opened, hint, focused: document.activeElement === input,
            browse: !!document.getElementById("browseBtn"),
            stored: layout.docs.Pump, dirty, closed,
          };
        })()""")
        self.assertEqual(got["head"], "Add documentation link")
        self.assertEqual(got["buttons"],
                         ["Google Drive", "SharePoint / OneDrive", "Dropbox"])
        self.assertTrue(got["stepsHiddenAtFirst"])
        self.assertTrue(got["stepsShown"])
        self.assertIn("Sign in to SharePoint / OneDrive", got["steps"])
        self.assertIn("Share", got["steps"])
        self.assertIn("paste the link", got["steps"])
        self.assertEqual(got["opened"],
                         [["https://www.office.com/launch/sharepoint", "_blank"]])
        self.assertEqual(got["hint"], "✓ Dropbox link")
        self.assertTrue(got["browse"], "the local-file browser is still offered")
        self.assertEqual(got["stored"],
                         "https://www.dropbox.com/scl/fi/abc/spec.pdf?dl=0")
        self.assertTrue(got["dirty"])
        self.assertTrue(got["closed"])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class LaneHeaderMenuTests(unittest.TestCase):
    """Spec 0090: a click on a lane header offers Remove stakeholder; a
    lane with a step shows a warning and posts nothing. The connection
    menu no longer offers Hide connection."""

    def run_menu(self, expr):
        js = viewer_js("// Spec 0090: the stakeholder name at the top of a lane.",
                       "function selectedStep()")
        setup = "\n".join([
            "let mode = 'activity';",
            "let activityOwner = 'P::Treat';",
            "const posted = [];",
            "const hint = { textContent: '', classList: { add() { hint.bad = true; } } };",
            "const byId = document.getElementById.bind(document);",
            "document.getElementById = id => id === 'activityHint' ? hint : byId(id);",
            "function activityFor() { return { lanes: [",
            "  { role: 'nurse', type: 'Nurse', action: 'Prepare' },",
            "  { role: 'surgeon', type: 'Surgeon', action: '' } ] }; }",
            "function activityEdit(body) { posted.push(body); }",
            "let laneBoxes = [",
            "  { role: 'nurse', label: 'Nurse', x: 0, y: 0, w: 220, h: 300 },",
            "  { role: 'surgeon', label: 'Surgeon', x: 220, y: 0, w: 220, h: 300 } ];",
            js,
        ])
        return run_js(setup, expr)

    def test_header_hit_only_on_the_name_band(self):
        got = self.run_menu(
            "[laneHeadAt({x: 300, y: 10}) && laneHeadAt({x: 300, y: 10}).role,"
            " laneHeadAt({x: 300, y: 80})]")
        self.assertEqual(got, ["surgeon", None])

    def test_empty_lane_is_removed(self):
        got = self.run_menu(
            "(() => { const items = laneMenuItems(laneBoxes[1]);"
            " items[0].action(); return [items[0].label, posted]; })()")
        self.assertEqual(got[0], 'Remove stakeholder "Surgeon"')
        self.assertEqual(got[1], [{"op": "remove-lane", "owner": "P::Treat",
                                   "name": "Surgeon"}])

    def test_lane_with_a_step_warns_and_posts_nothing(self):
        got = self.run_menu(
            "(() => { laneMenuItems(laneBoxes[0])[0].action();"
            " return [posted.length, hint.textContent, !!hint.bad]; })()")
        self.assertEqual(got[0], 0)
        self.assertIn("no activity is assigned", got[1])
        self.assertTrue(got[2])

    def test_connection_menu_has_no_hide_connection(self):
        self.assertNotIn('"Hide connection"', VIEWER_HTML.read_text(encoding="utf-8"))


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ElementMenuTests(unittest.TestCase):
    """Spec 0076: an element's right-click menu offers Rename… and Change
    description…, and no "Show ..." entries: the tool decides what a View
    shows. The menu code runs standalone against stubs."""

    def labels(self, mode="bdd", editable=True, expr=None):
        js = viewer_js("// future element actions", "function edgeMenuItems")
        setup = "\n".join([
            f"let mode = {json.dumps(mode)};",
            "const nodes = { 'P::Motor': { data: { id: 'P::Motor' } } };",
            "let layout = { docs: {} };",
            "let activityOwner = null;",
            "const asked = [];",
            "function activityTargetFor() { return null; }",
            "function activityStepName() { return null; }",
            "function docLinkLabel() { return ''; }",
            f"function overviewEditable() {{ return {json.dumps(editable)}; }}",
            "function editElement(id, only) { asked.push([id, only]); }",
            js,
        ])
        return run_js(setup, expr or "nodeMenuItems('P::Motor').filter(i => !i.sep)"
                                     ".map(i => i.label)")

    def test_menu_offers_rename_and_description_and_no_show_entries(self):
        labels = self.labels()
        self.assertIn("Rename…", labels)
        self.assertIn("Change description…", labels)
        self.assertFalse([l for l in labels if l.startswith("Show ")], labels)

    def test_no_edit_entries_when_the_project_cannot_be_edited_or_on_an_activity(self):
        self.assertNotIn("Rename…", self.labels(editable=False))
        self.assertNotIn("Rename…", self.labels(mode="activity"))

    def test_each_entry_asks_for_its_own_field(self):
        got = self.labels(expr=(
            "(() => { const items = nodeMenuItems('P::Motor');"
            " items.find(i => i.label === 'Rename…').action();"
            " items.find(i => i.label === 'Change description…').action();"
            " return asked; })()"))
        self.assertEqual(got, [["P::Motor", "name"], ["P::Motor", "doc"]])

    def test_one_field_dialog_keeps_the_other_value(self):
        js = viewer_js(
            "// ------------------------------------------------------- detail sheet",
            "// ------------------------------------------------------- detail sheet end")
        setup = "\n".join([
            "let shown = null, sent = null;",
            "function formModal(title, fields, onSubmit, validate) {",
            "  shown = { title, ids: fields.map(f => f.id), onSubmit, validate }; }",
            js,
            "commitElementEdit = (id, info, values, only) => { sent = { id, values, only }; };",
        ])
        got = run_js(setup, (
            "(() => { const info = { name: 'Motor', doc: 'Spins.' };"
            " const values = { name: 'Motor', doc: 'Spins.' };"
            " openElementDialog('P::Motor', info, values, '', 'doc');"
            " const doc = { title: shown.title, ids: shown.ids,"
            "   ok: shown.validate({ doc: 'Turns.' }) };"
            " shown.onSubmit({ doc: 'Turns.' });"
            " const docSent = sent;"
            " openElementDialog('P::Motor', info, values, '', 'name');"
            " const name = { title: shown.title, ids: shown.ids,"
            "   bad: shown.validate({ name: 'two words' }) };"
            " shown.onSubmit({ name: 'Engine' });"
            " return { doc, docSent, name, nameSent: sent }; })()"))
        self.assertEqual(got["doc"], {"title": "Description of Motor", "ids": ["doc"],
                                      "ok": None})
        self.assertEqual(got["docSent"], {"id": "P::Motor", "only": "doc",
                                          "values": {"name": "Motor", "doc": "Turns."}})
        self.assertEqual(got["name"]["title"], "Rename Motor")
        self.assertEqual(got["name"]["ids"], ["name"])
        self.assertEqual(got["name"]["bad"]["field"], "name")
        self.assertEqual(got["nameSent"]["values"], {"name": "Engine", "doc": "Spins."})


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class RevertTests(unittest.TestCase):
    """**Revert** goes back to the last saved version: it drops the unsaved
    working state and re-runs the boot path, which re-reads layout.json and
    views/*.json from disk. It confirms first, and offers itself only while
    there is something to go back to."""

    REVERT_JS = None
    SET_DIRTY_JS = None

    @classmethod
    def setUpClass(cls):
        cls.REVERT_JS = viewer_js("async function revert", "function fillViewSel")
        cls.SET_DIRTY_JS = viewer_js("function setDirty", "function flash")
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def drive(self, dirty, confirmed):
        """Run the viewer's own revert() against stubs for init/setDirty."""
        js = lambda b: "true" if b else "false"
        setup = "\n".join([
            f"let dirty = {js(dirty)};",
            "let layout = { stale: true };",
            'let mode = "activity";',
            'let activityOwner = "TestPkg::Go";',
            'let hiddenEdges = new Set(["e1"]);',
            "let initCalls = 0, flashed = null, confirmCalls = 0;",
            # the page's own dialog (spec 0046), not the browser's confirm
            "async function askConfirm() { confirmCalls++; "
            f"return {js(confirmed)}; }}",
            "async function init() { initCalls++; }",
            "function setDirty(d) { dirty = d; }",
            "function flash(m) { flashed = m; }",
            self.REVERT_JS,
            # revert() settles in a microtask, i.e. after the harness has
            # already written its synchronous result; overwrite it once it
            # does, still long before --dump-dom reads the page back.
            'revert().then(() => {',
            '  document.getElementById("out").textContent = JSON.stringify(',
            "    { initCalls, dirty, flashed, confirmCalls, mode,",
            "      activityOwner, hidden: [...hiddenEdges], layout });",
            "});",
        ])
        return run_js(setup, "null")

    def test_confirmed_revert_reloads_from_disk_and_clears_dirty(self):
        r = self.drive(dirty=True, confirmed=True)
        self.assertEqual(r["initCalls"], 1, "did not re-run the boot path")
        self.assertFalse(r["dirty"])
        self.assertIn("reverted", r["flashed"])
        # the unsaved working state is dropped, so init() repopulates it from
        # the saved files instead of merging into stale values
        self.assertEqual(r["layout"], {})
        self.assertEqual(r["mode"], "bdd")
        self.assertIsNone(r["activityOwner"])
        self.assertEqual(r["hidden"], [])

    def test_declining_the_confirm_changes_nothing(self):
        r = self.drive(dirty=True, confirmed=False)
        self.assertEqual(r["confirmCalls"], 1)
        self.assertEqual(r["initCalls"], 0)
        self.assertTrue(r["dirty"], "unsaved changes were thrown away anyway")
        self.assertEqual(r["layout"], {"stale": True})
        self.assertEqual(r["mode"], "activity")

    def test_clean_state_reverts_without_asking(self):
        # nothing to lose, so no confirm prompt
        r = self.drive(dirty=False, confirmed=False)
        self.assertEqual(r["confirmCalls"], 0)
        self.assertEqual(r["initCalls"], 1)

    def button_disabled(self, dirty):
        js = "true" if dirty else "false"
        setup = "\n".join([
            'const statusEl = document.createElement("span");',
            "let dirty = false;",
            'const btn = document.createElement("button");',
            'btn.id = "revertBtn"; btn.disabled = true;',
            "document.body.appendChild(btn);",
            self.SET_DIRTY_JS,
            f"setDirty({js});",
        ])
        return run_js(setup, 'document.getElementById("revertBtn").disabled')

    def test_button_enables_only_while_there_are_unsaved_changes(self):
        self.assertTrue(self.button_disabled(dirty=False))
        self.assertFalse(self.button_disabled(dirty=True))

    def test_fresh_page_ships_the_button_disabled(self):
        dom = dump_dom(self.srv.url)
        m = re.search(r'<button[^>]*id="revertBtn"[^>]*>', dom)
        self.assertIsNotNone(m, "revertBtn not rendered")
        self.assertIn("disabled", m.group(0))


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class LayoutSaveTests(unittest.TestCase):
    """save() writes only the current global keys to layout.json and drops
    the ones older versions wrote (IBD / use case diagram drilldowns,
    activity mode, the Expert flag of spec 0044), so an old layout.json is
    cleaned up on the next Save."""

    def test_save_drops_stale_layout_keys(self):
        setup = "\n".join([
            viewer_js("const STALE_LAYOUT_KEYS", "const DISPLAY_DEFAULTS"),
            "const LAYOUT_VERSION = 1, VIEW_VERSION = 1;",
            "let nodes = {}, view = { tx: 0, ty: 0, s: 1 };",
            "let activeViewId = 'v', activeView = { nodes: {} };",
            "let hiddenEdges = new Set();",
            # no expertMode here: save() must not read it (spec 0047)
            "let treeOpen = true, homeOpen = false;",
            "let layout = { docs: { 'P::A': 'a.pdf' }, mode: 'ucd',",
            "  expertMode: true,",
            "  ucdOwner: 'P::S', activityOwner: null, ibdOwner: 'P::X',",
            "  drilldownNodes: {}, drilldownHiddenEdges: [], drilldownView: null };",
            "let posted = null;",
            "function posMap() { return activeView.nodes; }",
            "function displayOpts() { return {}; }",
            "function setDirty() {}",
            "function flash() {}",
            "function setSaveStatus() {}",
            "window.fetch = async (url, opts) => {",
            "  if (url === '/api/layout') posted = JSON.parse(opts.body);",
            "  return { ok: true };",
            "};",
            viewer_js("async function save(opts)",
                      '// "Go back to the last saved version"'),
            # save() settles after the harness writes its synchronous result
            "save().then(() => {",
            "  document.getElementById('out').textContent = JSON.stringify(posted);",
            "});",
        ])
        saved = run_js(setup, "null")
        self.assertEqual(sorted(saved), ["activeView", "docs", "treeOpen",
                                         "version"])
        self.assertNotIn("home", saved)
        self.assertEqual(saved["docs"], {"P::A": "a.pdf"})


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ViewDropdownTests(unittest.TestCase):
    """A list of views replaced the home-page overlay. It was a header
    dropdown, and is the panel on the left since spec 0050."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def test_dropdown_lists_the_folder_views(self):
        dom = dump_dom(self.srv.url)
        self.assertIn('id="navViews"', dom)
        self.assertNotIn('id="viewDropdown"', dom)
        self.assertIn(">Default<", dom)
        self.assertNotIn('id="home"', dom)
        self.assertNotIn('id="homeBtn"', dom)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class DetailSheetTests(unittest.TestCase):
    """A click while reading opens the same detail sheet as the published
    Viewer. The sheet-filling code runs standalone against a stub model."""

    SHEET_DOM = (
        '<aside id="sheet"><h2 id="sheetName"></h2>'
        '<p id="sheetKind"></p><p id="sheetDoc"></p>'
        '<a id="docLink"></a>'
        '<h3 id="reqHead"></h3><ul id="reqList"></ul>'
        '<h3 id="byHead"></h3><ul id="byList"></ul>'
        '<h3 id="verHead"></h3><ul id="verList"></ul></aside>'
    )

    def test_sheet_shows_doc_link_and_satisfied_requirements(self):
        js = viewer_js(
            "// ------------------------------------------------------- detail sheet",
            "// ------------------------------------------------------- detail sheet end")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", '
            + json.dumps(self.SHEET_DOM) + ");",
            "let model = " + json.dumps({
                "nodes": [
                    {"id": "P::Motor", "name": "Motor", "kind": "part def",
                     "doc": "Spins."},
                    {"id": "P::Fast", "name": "Fast", "kind": "requirement",
                     "doc": "Must be fast."},
                ],
                "edges": [{"kind": "satisfy", "from": "P::Motor",
                           "to": "P::Fast"}],
            }) + ";",
            "let layout = { docs: { 'P::Motor': 'motor.pdf' } };",
            "let nodes = {};",
            "function docLinkLabel(h) { return h; }",
            "function selectNode() {}",
            "function centerOn() {}",
            js,
            "showSheet('P::Motor');",
            "const reqs = [...document.querySelectorAll('#reqList button')]"
            ".map(b => b.textContent);",
        ])
        got = run_js(setup, "({ name: document.getElementById('sheetName').textContent,"
                     " doc: document.getElementById('sheetDoc').textContent,"
                     " href: document.getElementById('docLink').getAttribute('href'),"
                     " link: document.getElementById('docLink').textContent,"
                     " open: document.body.classList.contains('sheet'),"
                     " reqs })")
        self.assertTrue(got["open"])
        self.assertEqual(got["name"], "Motor")
        self.assertEqual(got["doc"], "Spins.")
        self.assertIn("api/doc", got["href"])
        self.assertIn("motor.pdf", got["href"])
        self.assertIn("motor.pdf", got["link"])
        self.assertTrue(any(r.startswith("Fast") for r in got["reqs"]))

    def test_sheet_shows_short_id_stakeholder_and_derivation(self):
        # Spec 0041: the short id is shown plainly, not as a stereotype, and
        # the sheet follows the thread: who states a need, and what a
        # requirement derives from.
        js = viewer_js(
            "// ------------------------------------------------------- detail sheet",
            "// ------------------------------------------------------- detail sheet end")
        dom = self.SHEET_DOM.replace(
            "<h3 id=\"reqHead\">",
            '<h3 id="stkHead"></h3><ul id="stkList"></ul>'
            '<h3 id="statedHead"></h3><ul id="statedList"></ul>'
            '<h3 id="derivedFromHead"></h3><ul id="derivedFromList"></ul>'
            '<h3 id="derivedHead"></h3><ul id="derivedList"></ul>'
            '<h3 id="reqHead">')
        rows = lambda list_id: (
            f"[...document.querySelectorAll('#{list_id} button')]"
            ".map(b => b.firstChild.textContent)")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", ' + json.dumps(dom) + ");",
            "let model = " + json.dumps({
                "nodes": [
                    {"id": "S::Nurse", "name": "Nurse", "kind": "part def"},
                    {"id": "N::QuickStop", "name": "QuickStop", "kind": "requirement",
                     "shortName": "NEED-2"},
                    {"id": "R::StopOnCommand", "name": "StopOnCommand",
                     "kind": "requirement", "shortName": "REQ-2"},
                ],
                "edges": [
                    {"kind": "stakeholder", "from": "N::QuickStop", "to": "S::Nurse"},
                    {"kind": "derive", "from": "R::StopOnCommand", "to": "N::QuickStop"},
                ],
            }) + ";",
            "let layout = { docs: {} };",
            "let nodes = {};",
            "function selectNode() {}",
            "function centerOn() {}",
            js,
            "showSheet('N::QuickStop');",
            f"const need = {{ name: document.getElementById('sheetName').textContent,"
            " kind: document.getElementById('sheetKind').textContent,"
            f" stk: {rows('stkList')}, derived: {rows('derivedList')},"
            f" from: {rows('derivedFromList')},"
            " fromHidden: document.getElementById('derivedFromHead').classList.contains('hidden') };",
            "showSheet('R::StopOnCommand');",
            f"const req = {{ name: document.getElementById('sheetName').textContent,"
            f" from: {rows('derivedFromList')} }};",
            "showSheet('S::Nurse');",
            f"const person = {{ name: document.getElementById('sheetName').textContent,"
            f" stated: {rows('statedList')} }};",
        ])
        got = run_js(setup, "({ need, req, person })")
        # Spec 0091: the short id leads the name and no «kind» is shown.
        # Standard mode (expertMode unset) spells the identifier as words
        # (spec 0100). The short id stays in front.
        self.assertEqual(got["need"]["name"], "NEED-2 Quick stop")
        self.assertEqual(got["req"]["name"], "REQ-2 Stop on command")
        self.assertEqual(got["person"]["name"], "Nurse")
        self.assertEqual(got["need"]["kind"], "")
        self.assertEqual(got["need"]["stk"], ["Nurse"])
        self.assertEqual(got["need"]["derived"], ["Stop on command"])
        self.assertEqual(got["need"]["from"], [])
        self.assertTrue(got["need"]["fromHidden"])
        self.assertEqual(got["req"]["from"], ["Quick stop"])
        self.assertEqual(got["person"]["stated"], ["Quick stop"])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ExploratoryFixesTests(unittest.TestCase):
    """Spec 0041: usability fixes found by exploratory testing. Each piece
    of viewer code runs standalone against stubs."""

    MODAL_DOM = (
        '<div id="modalOverlay" class="hidden"><div id="modalBox">'
        '<div id="modalHead"></div><div id="modalBody"></div>'
        '<div id="modalFoot"></div></div></div>'
    )

    def modal_setup(self, fields, validate="null"):
        js = viewer_js("function formModal(", "// One text field. Used for a project name")
        return "\n".join([
            'document.body.insertAdjacentHTML("beforeend", ' + json.dumps(self.MODAL_DOM) + ");",
            "const modalOverlay = document.getElementById('modalOverlay');",
            "const modalHead = document.getElementById('modalHead');",
            "const modalBody = document.getElementById('modalBody');",
            "const modalFoot = document.getElementById('modalFoot');",
            "function closeModal() { modalOverlay.classList.add('hidden'); }",
            "function escapeHtml(s) { return String(s).replace(/&/g,'&amp;')"
            ".replace(/</g,'&lt;').replace(/\"/g,'&quot;'); }",
            "let submitted = null;",
            js,
            f"formModal('T', {fields}, v => {{ submitted = v; }}, {validate});",
            "const focused = document.activeElement.id;",
            "const open = () => !modalOverlay.classList.contains('hidden');",
            "const err = () => document.getElementById('formError').textContent;",
        ])

    def test_form_focuses_the_first_empty_text_field(self):
        setup = self.modal_setup(
            "[{id: 'who', label: 'Who', value: 'Nurse', options: [{value: 'Nurse', label: 'Nurse'}]},"
            " {id: 'text', label: 'Need', required: 'Write the need.'}]")
        got = run_js(setup, "({ focused })")
        self.assertEqual(got["focused"], "fld-text")

    def test_form_refuses_an_empty_required_field_and_stays_open(self):
        setup = self.modal_setup(
            "[{id: 'name', label: 'Name', required: 'Type a name.'},"
            " {id: 'note', label: 'Note'}]") + "\n" + "\n".join([
            "document.getElementById('fld-note').value = 'kept';",
            "document.getElementById('formOk').click();",
            "const first = { open: open(), err: err(), submitted,",
            "  note: document.getElementById('fld-note').value,",
            "  focus: document.activeElement.id };",
            "document.getElementById('fld-name').value = 'Pharmacy';",
            "document.getElementById('formOk').click();",
            "const second = { open: open(), submitted };",
        ])
        got = run_js(setup, "({ first, second })")
        self.assertTrue(got["first"]["open"])
        self.assertEqual(got["first"]["err"], "Type a name.")
        self.assertIsNone(got["first"]["submitted"])
        self.assertEqual(got["first"]["note"], "kept")
        self.assertEqual(got["first"]["focus"], "fld-name")
        self.assertFalse(got["second"]["open"])
        self.assertEqual(got["second"]["submitted"], {"name": "Pharmacy", "note": "kept"})

    def test_form_validate_message_keeps_the_dialog_open(self):
        setup = self.modal_setup(
            "[{id: 'name', label: 'Name', required: 'Type a name.'}]",
            "v => v.name === 'Context' ? {field: 'name', message: 'Taken.'} : null",
        ) + "\n" + "\n".join([
            "document.getElementById('fld-name').value = 'Context';",
            "document.getElementById('formOk').click();",
            "const r = { open: open(), err: err(), submitted };",
        ])
        got = run_js(setup, "r")
        self.assertEqual(got, {"open": True, "err": "Taken.", "submitted": None})

    def test_view_names_are_compared_without_case_or_spaces(self):
        js = viewer_js("function viewNameTaken(", "// The in-page dialog, like every other one")
        setup = ("let views = [{id: 'context', name: 'Context'}, {id: 'mine', name: 'Mine'}];\n"
                 + js)
        got = run_js(setup, "[viewNameTaken(' context '), viewNameTaken('Other'),"
                            " viewNameTaken('Mine', 'mine')]")
        self.assertEqual(got, [True, False, False])

    CAMERA_STUBS = "\n".join([
        "const svg = { clientWidth: 1400, clientHeight: 900 };",
        "const TREE_WIDTH = 260;",
        "function treeVisible() { return true; }",
        "function chromeTop() { return 50; }",
        "let view = { tx: 0, ty: 0, s: 1 };",
        "let fitted = 0, centred = null, remembered = 0;",
        "function applyView() {}",
        "function fitView() { fitted += 1; }",
        "function centerOn(id) { centred = id; }",
        "function rememberCamera() { remembered += 1; }",
    ])

    def camera(self, nodes, cam, call):
        js = viewer_js("function chatCover()", "function centerOn(id)")
        setup = "\n".join([
            self.CAMERA_STUBS,
            "let nodes = " + json.dumps(nodes) + ";",
            js,
            f"view = {json.dumps(cam)};",
            call,
        ])
        return run_js(setup, "({ view, fitted, centred, remembered })")

    # Two 200x100 boxes, 600 apart: 800 wide. The area right of the tree,
    # below the header, and left of the zoom buttons is 1076 x 850.
    PAIR = {"a": {"x": 0, "y": 0, "w": 200, "h": 100},
            "b": {"x": 600, "y": 0, "w": 200, "h": 100}}

    def test_a_camera_that_hides_a_fitting_diagram_is_recentred(self):
        got = self.camera(self.PAIR, {"tx": 0, "ty": 0, "s": 1}, "recenterIfClipped();")
        self.assertEqual(got["view"]["s"], 1)
        self.assertAlmostEqual(got["view"]["tx"], 260 + (1076 - 800) / 2)
        self.assertAlmostEqual(got["view"]["ty"], 50 + (850 - 100) / 2)
        self.assertEqual(got["fitted"], 0)

    def test_a_camera_that_shows_everything_stays(self):
        cam = {"tx": 400, "ty": 200, "s": 1}
        got = self.camera(self.PAIR, cam, "recenterIfClipped();")
        self.assertEqual(got["view"], cam)

    def test_a_nearly_fitting_overview_is_fitted(self):
        # 800 * 1.4 = 1120 > 1076, and 1.4 is within a quarter of the fit zoom
        got = self.camera(self.PAIR, {"tx": 0, "ty": 0, "s": 1.4}, "recenterIfClipped();")
        self.assertEqual(got["fitted"], 1)

    def test_a_deliberate_zoom_is_left_alone(self):
        cam = {"tx": -500, "ty": 0, "s": 3}
        got = self.camera(self.PAIR, cam, "recenterIfClipped();")
        self.assertEqual(got["view"], cam)
        self.assertEqual(got["fitted"], 0)

    def test_reveal_pans_only_to_a_hidden_node(self):
        hidden = self.camera(self.PAIR, {"tx": 0, "ty": 0, "s": 1}, "revealNode('a');")
        self.assertEqual(hidden["centred"], "a")
        self.assertEqual(hidden["remembered"], 1)
        shown = self.camera(self.PAIR, {"tx": 400, "ty": 200, "s": 1}, "revealNode('a');")
        self.assertIsNone(shown["centred"])

    def test_a_new_node_is_placed_on_screen_beside_the_others(self):
        # A member far off to the left used to pull the new node off screen.
        js = viewer_js("function placeNewNode(id)", "// The Traceability view (spec 0040)")
        el = "{ setAttribute() {} }"
        setup = "\n".join([
            "let view = { tx: 400, ty: 200, s: 1 };",
            "function visibleArea() { return { left: 260, top: 50, right: 1336, bottom: 900 }; }",
            "const positions = {};",
            "function posMap() { return positions; }",
            "function updateAllEdges() {}",
            "let nodes = {",
            f" far: {{ x: -900, y: 0, w: 200, h: 100, el: {el} }},",
            f" sys: {{ x: 100, y: 100, w: 200, h: 100, el: {el} }},",
            f" fresh: {{ x: 0, y: 0, w: 150, h: 60, el: {el} }} }};",
            js,
            "placeNewNode('fresh');",
        ])
        got = run_js(setup, "({ x: nodes.fresh.x, y: nodes.fresh.y, saved: positions.fresh })")
        sx, sy = got["x"] + 400, got["y"] + 200
        self.assertGreaterEqual(sx, 260)
        self.assertLessEqual(sx + 150, 1336)
        self.assertGreaterEqual(sy, 50)
        self.assertLessEqual(sy + 60, 900)
        self.assertEqual(got["saved"], {"x": got["x"], "y": got["y"]})

    def test_edit_bars_and_banner_sit_right_of_the_tree(self):
        js = viewer_js("function layoutChrome()", "function setTreeOpen(")
        dom = ('<div id="legend" style="position:fixed"></div>'
               '<div id="activityBar" style="position:fixed;height:40px"></div>'
               '<div id="contextBar" style="display:none"></div>'
               '<div id="warnings"></div>')
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", ' + json.dumps(dom) + ");",
            "const TREE_WIDTH = 260;",
            "let open = true;",
            "function treeVisible() { return open; }",
            js,
            "layoutChrome();",
            "const s = id => document.getElementById(id).style;",
            "const withTree = { bar: s('activityBar').left, ctx: s('contextBar').left,"
            " legend: s('legend').left, lift: s('legend').bottom, banner: s('warnings').left };",
            "open = false; layoutChrome();",
            "const without = { bar: s('activityBar').left, banner: s('warnings').left };",
        ])
        got = run_js(setup, "({ withTree, without })")
        self.assertEqual(got["withTree"]["bar"], "")
        self.assertEqual(got["withTree"]["ctx"], "")
        self.assertEqual(got["withTree"]["legend"], "272px")
        self.assertEqual(got["withTree"]["banner"], "260px")
        # spec 0057: the edit bars are at the top centre, so the legend
        # stays in its corner
        self.assertEqual(got["withTree"]["lift"], "10px")
        self.assertEqual(got["without"], {"bar": "", "banner": "0px"})

    def test_an_empty_project_says_where_to_start(self):
        views = {"traceability": {"name": "Traceability", "kind": "traceability",
                                  "elements": [], "nodes": {}}}
        srv = ServerFixture(text="package NewProject {\n}\n", views=views)
        self.addCleanup(srv.close)
        srv.layout_path.write_text(json.dumps({"activeView": "traceability"}),
                                   encoding="utf-8")
        dom = dump_dom(srv.url)
        self.assertRegex(
            dom, r'<div id="emptyHint"(?! class="hidden")[^>]*>'
                 r'<span id="emptyHintText">This project is empty\. '
                 r'Open Chat to start with the stakeholders\.</span>')


class InterfacePolishTests(unittest.TestCase):
    """Spec 0046: one look for the controls, zoom readout and limits, keys,
    toasts, the page's own confirm dialog, and the empty-project button.
    Each piece of viewer code runs standalone against stubs."""

    MODAL_DOM = ExploratoryFixesTests.MODAL_DOM

    def test_every_selection_opens_the_detail_card(self):
        # spec 0086: a click, the tree, a search, a new element: all select
        code = viewer_js("// Spec 0086: selecting an element",
                         "function selectEdge(")
        setup = ("let selection = null; const shown = [];\n"
                 "function applySelection() {}\n"
                 "function showSheet(id) { shown.push(id); }\n" + code
                 + "\nselectNode('Pkg::Pump'); selectNode('Pkg::Nurse');\n")
        got = run_js(setup, "{shown: shown, selection: selection}")
        self.assertEqual(got["shown"], ["Pkg::Pump", "Pkg::Nurse"])
        self.assertEqual(got["selection"], {"type": "node", "id": "Pkg::Nurse"})
        page = VIEWER_HTML.read_text(encoding="utf-8")
        # a press no longer closes the card before the click opens it
        self.assertNotIn("selectNode(nodeEl.dataset.id);\n    hideSheet();", page)

    def test_page_ships_the_polish_chrome(self):
        page = VIEWER_HTML.read_text(encoding="utf-8")
        for el_id in ("zoomLevel", "helpBtn", "toast", "emptyChatBtn"):
            self.assertIn('id="%s"' % el_id, page, el_id)
        # one set of colors, a focus ring, and a primary action
        self.assertIn("--accent:", page)
        self.assertIn(":focus-visible", page)
        self.assertIn("#modalFoot #formOk", page)
        # Fit is a label, not a glyph the size of + and −
        self.assertRegex(page, r"#zoombar #fitBtn[^{]*\{ font-size: 12px")
        # the detail sheet is a card in the lower right corner at every
        # width (spec 0086); the chat panel pushes it left in a wide window
        self.assertIn("@media (min-width: 900px)", page)
        self.assertIn("max-height: 50dvh", page)
        sheet = re.search(r"\n  #sheet \{([^}]*)\}", page).group(1)
        self.assertIn("right: 72px; bottom: 16px;", sheet)
        self.assertIn("left: auto;", sheet)
        self.assertIn("border-radius: 16px;", sheet)
        self.assertNotIn("left: var(--nav)", page.split("#sheet .grab")[0][-3000:])
        # a Connect that waits for its second click shows on the page
        self.assertIn("body.connecting .node", page)
        self.assertIn('classList.toggle("connecting"', page)

    def test_viewer_never_calls_the_native_confirm(self):
        # some embedded browsers block confirm() and answer "no"
        page = VIEWER_HTML.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"(?<![A-Za-z])confirm\(", page))
        self.assertIn("await askConfirm(", page)
        panel = (SRC / "system_explorer" / "assistant_panel.js").read_text(encoding="utf-8")
        self.assertIn("window.askConfirm(question", panel)

    ZOOM_STUBS = "\n".join([
        "let view = { tx: 0, ty: 0, s: 1 };",
        "const svg = { getBoundingClientRect: () => ({ left: 0, top: 0, right: 800,"
        " bottom: 600, width: 800, height: 600 }) };",
        "function applyView() {}",
        "function rememberCamera() {}",
    ])

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_zoom_is_clamped(self):
        js = viewer_js("const ZOOM_MIN", "// 100 %, around the same anchor")
        setup = "\n".join([
            self.ZOOM_STUBS, js,
            "zoomAtClient(400, 300, 100); const most = view.s;",
            "zoomAtClient(400, 300, 0.0001); const least = view.s;",
            # a camera already below the limit (Fit on a very large diagram)
            # can come back up, and does not jump when zoomed out further
            "view = { tx: 0, ty: 0, s: 0.05 };",
            "zoomAtClient(400, 300, 0.5); const stays = view.s;",
            "zoomAtClient(400, 300, 1.5); const back = view.s;",
            # the point under the pointer stays put
            "view = { tx: 100, ty: 50, s: 1 };",
            "zoomAtClient(400, 300, 2);",
            "const anchored = [(400 - view.tx) / view.s, (300 - view.ty) / view.s];",
        ])
        got = run_js(setup, "({ most, least, stays, back, anchored })")
        self.assertEqual(got["most"], 4)
        self.assertAlmostEqual(got["least"], 0.1)
        self.assertEqual(got["stays"], 0.05)
        self.assertAlmostEqual(got["back"], 0.075)
        self.assertEqual(got["anchored"], [300, 250])

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_wheel_zoom_follows_the_wheel_distance(self):
        js = viewer_js("function wheelFactor(evt)", "// Zoom around a client point")
        setup = js + "\n" + "\n".join([
            "const notch = wheelFactor({ deltaY: -100 });",
            "let small = 1; for (let i = 0; i < 10; i++) small *= wheelFactor({ deltaY: -10 });",
            "const out = wheelFactor({ deltaY: 100 });",
            "const lines = wheelFactor({ deltaY: -3, deltaMode: 1 });",
            "const pinch = wheelFactor({ deltaY: -10, ctrlKey: true });",
            "const capped = wheelFactor({ deltaY: -5000 });",
        ])
        got = run_js(setup, "({ notch, small, out, lines, pinch, capped })")
        self.assertAlmostEqual(got["notch"], 1.1618, places=3)
        # a trackpad's ten small steps are one notch, not ten of them
        self.assertAlmostEqual(got["small"], got["notch"], places=6)
        self.assertAlmostEqual(got["out"] * got["notch"], 1.0, places=6)
        self.assertAlmostEqual(got["lines"], 1.1601, places=3)
        self.assertAlmostEqual(got["pinch"], 1.1052, places=3)
        self.assertAlmostEqual(got["capped"], 1.4333, places=3)

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_zoom_readout_follows_the_camera(self):
        js = viewer_js("function gridStep(scale)", "// Zoom stops at these")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend",'
            ' \'<button id="zoomLevel">100%</button>\');',
            "const svg = { style: {} };",
            "let view = { tx: 10, ty: 20, s: 0.75 };",
            js,
            "syncCanvasChrome();",
            "const shown = document.getElementById('zoomLevel').textContent;",
        ])
        got = run_js(setup, "({ shown, pos: svg.style.backgroundPosition,"
                            " size: svg.style.backgroundSize,"
                            " steps: [gridStep(1), gridStep(0.25), gridStep(4), gridStep(0)] })")
        self.assertEqual(got["shown"], "75%")
        self.assertEqual(got["pos"], "10px 20px")
        self.assertEqual(got["size"], "18px 18px")
        # the dots keep their distance: the step doubles or halves
        self.assertEqual(got["steps"], [24, 24, 48, 24])

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_shortcut_keys_map_to_actions(self):
        js = viewer_js("function shortcutAction(evt)", "const SHORTCUT_ROWS")
        setup = "\n".join([
            "let mode = 'activity', activityOwner = 'P::Treat', step = 'Check';",
            "let edge = null; const calls = [];",
            "function selectedStep() { return step; }",
            "function activityEdit(body) { calls.push(body); }",
            "function selectedStakeholderEdge() { return edge; }",
            "function disconnectStakeholderEdge(e) { calls.push({ disconnect: e.id }); }",
            "function zoomBy(f) { calls.push({ zoom: f }); }",
            "function fitView() { calls.push('fit'); }",
            "function rememberCamera() {}",
            "function zoomToActual() { calls.push('actual'); }",
            "function showShortcuts() { calls.push('help'); }",
            js,
            "const key = (k, mods) => shortcutAction(Object.assign({ key: k }, mods || {}));",
            "const map = ['+', '=', '-', '0', '1', '?', 'Delete', 'Backspace', 'a']"
            ".map(k => key(k));",
            "const withCtrl = [key('-', { ctrlKey: true }), key('0', { metaKey: true }),"
            " key('1', { altKey: true })];",
            "const ran = ['zoom-in', 'zoom-out', 'fit', 'actual', 'help', 'nothing']"
            ".map(runShortcut);",
            "const deleted = runShortcut('delete');",
            "step = 'start'; const fixedStep = runShortcut('delete');",
            "step = null; const noStep = runShortcut('delete');",
            "mode = 'bdd'; const noEdge = runShortcut('delete');",
            "edge = { id: 'e1' }; const cut = runShortcut('delete');",
        ])
        got = run_js(setup, "({ map, withCtrl, ran, deleted, fixedStep, noStep,"
                            " noEdge, cut, calls })")
        self.assertEqual(got["map"], ["zoom-in", "zoom-in", "zoom-out", "fit", "actual",
                                      "help", "delete", "delete", None])
        # the browser's own Ctrl+- and Ctrl+0 are left alone
        self.assertEqual(got["withCtrl"], [None, None, None])
        self.assertEqual(got["ran"], [True, True, True, True, True, False])
        self.assertTrue(got["deleted"])
        self.assertFalse(got["fixedStep"], "start cannot be deleted")
        self.assertFalse(got["noStep"])
        self.assertFalse(got["noEdge"])
        self.assertTrue(got["cut"])
        self.assertEqual(got["calls"], [
            {"zoom": 1.25}, {"zoom": 0.8}, "fit", "actual", "help",
            {"op": "delete", "owner": "P::Treat", "name": "Check"},
            {"disconnect": "e1"},
        ])

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_flash_is_a_toast_and_leaves_the_status(self):
        js = viewer_js("function flash(msg)",
                       "// ---------------------------------------------------------------- visibility")
        dom = ('<div id="toast"></div>'
               '<span id="status" class="saved">All changes saved</span>')
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", ' + json.dumps(dom) + ");",
            js,
            "flash('Link copied');",
            "const toast = document.getElementById('toast');",
            "const status = document.getElementById('status');",
        ])
        got = run_js(setup, "({ text: toast.textContent, shown: toast.classList.contains('show'),"
                            " status: status.textContent, cls: status.className })")
        self.assertEqual(got, {"text": "Link copied", "shown": True,
                               "status": "All changes saved", "cls": "saved"})

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_confirm_dialog_resolves_yes_and_no(self):
        close_js = viewer_js("function closeModal()", "modalOverlay.addEventListener(\"mousedown\"")
        ask_js = viewer_js("function askConfirm(message, opts)", "// ---- keys (spec 0046)")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", ' + json.dumps(self.MODAL_DOM) + ");",
            "const modalOverlay = document.getElementById('modalOverlay');",
            "const modalHead = document.getElementById('modalHead');",
            "const modalBody = document.getElementById('modalBody');",
            "const modalFoot = document.getElementById('modalFoot');",
            close_js, ask_js,
            "const open = () => !modalOverlay.classList.contains('hidden');",
            "const yes = askConfirm('Delete the view \"A<b>\"?',"
            " { title: 'Delete view', ok: 'Delete view', danger: true });",
            "const ok = document.getElementById('confirmOk');",
            "const first = { open: open(), title: modalHead.textContent,"
            " text: document.getElementById('confirmText').textContent,"
            " ok: ok.textContent, danger: ok.classList.contains('danger'),"
            " focus: document.activeElement.id };",
            "ok.click();",
            "const afterYes = open();",
            "const no = askConfirm('Start over?');",
            "const plain = { ok: document.getElementById('confirmOk').textContent,"
            " danger: document.getElementById('confirmOk').classList.contains('danger') };",
            "document.getElementById('confirmCancel').click();",
            # Esc and a click outside both go through closeModal()
            "const dismissed = askConfirm('Again?');",
            "closeModal();",
            "Promise.all([yes, no, dismissed]).then(answers => {",
            '  document.getElementById("out").textContent = JSON.stringify(',
            "    { first, afterYes, plain, answers, open: open() });",
            "});",
        ])
        got = run_js(setup, "null")
        self.assertEqual(got["first"], {
            "open": True, "title": "Delete view", "text": 'Delete the view "A<b>"?',
            "ok": "Delete view", "danger": True, "focus": "confirmOk"})
        self.assertFalse(got["afterYes"])
        self.assertEqual(got["plain"], {"ok": "OK", "danger": False})
        self.assertEqual(got["answers"], [True, False, False])
        self.assertFalse(got["open"])

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_empty_project_offers_open_chat(self):
        views = {"traceability": {"name": "Traceability", "kind": "traceability",
                                  "elements": [], "nodes": {}}}
        srv = ServerFixture(text="package NewProject {\n}\n", views=views)
        self.addCleanup(srv.close)
        srv.layout_path.write_text(json.dumps({"activeView": "traceability"}),
                                   encoding="utf-8")
        dom = dump_dom(srv.url)
        self.assertRegex(dom, r'<button type="button" id="emptyChatBtn">Open Chat</button>')
        # an empty view in a project that has elements names no Chat, so no button
        blank = {"v": {"name": "Blank", "elements": [], "nodes": {},
                       "hiddenEdges": [], "view": None, "options": {}}}
        srv2 = ServerFixture(views=blank)
        self.addCleanup(srv2.close)
        dom2 = dump_dom(srv2.url)
        self.assertRegex(dom2, r'<div id="emptyHint"(?! class="hidden")[^>]*>')
        self.assertRegex(dom2, r'<button type="button" id="emptyChatBtn" hidden="">')


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ViewsPanelTests(unittest.TestCase):
    """Spec 0050: the panel on the left holds Overview and the views with
    any page open, the header has no view dropdown, and Chat and Expert
    are alone on the right of the header."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def setUp(self):
        (self.srv.folder / "overview.json").unlink(missing_ok=True)
        self.srv.layout_path.unlink(missing_ok=True)

    def body_classes(self, dom):
        m = re.search(r'<body(?: class="([^"]*)")?', dom)
        assert m, "body tag not found"
        return (m.group(1) or "").split()

    def panel(self, dom):
        return dom.split('<nav id="nav"')[1].split("</nav>")[0]

    def test_panel_lists_the_views_with_a_view_open(self):
        dom = dump_dom(self.srv.url + "/?view=default")
        classes = self.body_classes(dom)
        self.assertIn("has-nav", classes)
        self.assertNotIn("overview-open", classes)
        panel = self.panel(dom)
        self.assertRegex(panel, r'<button type="button" data-view="default" '
                                r'class="current" aria-current="page">'
                                r'<span class="ov-name">Default</span>'
                                r'<span class="ov-kind">Diagram</span>')
        # Overview is the first entry, and not the page that is open
        self.assertLess(panel.index('id="overviewBtn"'), panel.index("data-view="))
        self.assertRegex(panel, r'<button[^>]*id="overviewBtn"[^>]*aria-pressed="false"')
        self.assertIn('<span class="txt">Overview</span>', panel)

    def test_overview_is_the_marked_entry_on_the_overview_page(self):
        dom = dump_dom(self.srv.url)
        self.assertIn("has-nav", self.body_classes(dom))
        self.assertIn("overview-open", self.body_classes(dom))
        panel = self.panel(dom)
        btn = re.search(r'<button[^>]*id="overviewBtn"[^>]*>', panel)
        self.assertIsNotNone(btn)
        self.assertIn('aria-pressed="true"', btn.group(0))
        self.assertIn('class="on"', btn.group(0))
        # no view is the open page there
        self.assertNotIn('class="current"', panel)
        self.assertNotIn("aria-current", panel)
        self.assertIn('data-view="default"', panel)

    def test_header_has_no_dropdown_and_chat_and_expert_are_on_the_right(self):
        page = self.srv.get("/")
        self.assertNotIn("viewDropdown", page)
        bar = page.split('<div id="toolbar">')[1].split('<nav id="nav"')[0]
        self.assertNotIn("<select", bar)
        self.assertNotIn('id="overviewBtn"', bar)
        self.assertEqual(bar.count('class="grow"'), 1)
        left, right = bar.split('class="grow"')
        ids = lambda html: re.findall(r'<button[^>]*\bid="(\w+)"', html)
        # Save version (spec 0082) and Review (spec 0081) start hidden
        self.assertEqual(ids(right), ["saveVersionBtn", "reviewBtn",
                                      "assistantToggle", "expertBtn"])
        self.assertEqual(
            [i for i in ids(left) if i in {
                "navBtn", "projectLabel", "projectsBtn", "exampleBtn",
                "copyLinkBtn", "undoBtn", "redoBtn", "treeBtn", "newViewBtn",
                "saveBtn", "revertBtn", "displayBtn", "moreBtn", "warnBtn"}],
            ["navBtn", "projectLabel", "projectsBtn",
             "copyLinkBtn", "undoBtn", "redoBtn", "treeBtn", "newViewBtn",
             "saveBtn", "revertBtn", "displayBtn", "moreBtn", "warnBtn"])
        self.assertIn('id="status"', left)

    def test_canvas_and_overview_start_right_of_the_panel(self):
        page = self.srv.get("/")
        on = "body.has-nav:not(.noproject):not(.locked)"
        self.assertIn("body { --nav: 0px; }", page)
        self.assertIn(on + " { --nav: 212px; }", page)
        self.assertIn(on + " #nav { display: block; }", page)
        self.assertIn("#canvas { margin-left: var(--nav); "
                      "width: calc(100% - var(--nav)); }", page)
        self.assertIn("#overview { position: fixed; top: var(--bar); "
                      "left: var(--nav, 0px);", page)
        chrome = page.split("/* everything on the canvas starts to the right "
                            "of the panel */")[1].split("#toolbar #navBtn")[0]
        for sel in ["#tree", "#legend", "#activityBar", "#contextBar",
                    "#quickAdd", "#warnings", "#error", "#linkNotice",
                    "#stakeholderBar", "#emptyHint"]:
            self.assertIn(sel, chrome, sel)
        # a phone gets a drawer: closed, with a header button that opens it
        self.assertIn("#toolbar #navBtn { display: none; }", page)
        phone = page.split("/* A phone has no room for a panel")[1]
        phone = phone.split("/* ---- project overview")[0].split("#overview {")[0]
        self.assertIn("@media (max-width: 760px)", phone)
        self.assertIn(on + " { --nav: 0px; }", phone)
        self.assertIn(on + " #nav { display: none; }", phone)
        self.assertIn("body.has-nav.nav-open", phone)
        self.assertIn("#toolbar #navBtn {", phone)
        self.assertRegex(page, r'<button type="button" id="navBtn"[^>]*'
                               r'aria-label="Overview and views"[^>]*'
                               r'aria-expanded="false"')

    def test_an_entry_opens_its_view_and_closes_the_drawer(self):
        setup = "\n".join([
            "document.body.innerHTML += '<div id=\"navViews\"></div>"
            "<button id=\"navBtn\" aria-expanded=\"true\"></button>';",
            "document.body.classList.add('nav-open');",
            "let views = [{ id: 'a', name: 'Alpha' },"
            "             { id: 'b', name: 'Flow', kind: 'activity' }];",
            "let activeViewId = 'a', overviewOpen = false;",
            "const opened = [];",
            "function switchToView(id) { opened.push(id); }",
            "function viewKindLabel(kind) {"
            " return kind === 'activity' ? 'Activity' : 'Diagram'; }",
            viewer_js("function fillViewSel() {", "async function switchToView("),
            "function marks() {",
            "  return [...document.querySelectorAll('#navViews button')].map(",
            "    b => [b.dataset.view, b.className,",
            "          b.getAttribute('aria-current'), b.textContent]);",
            "}",
            "function click(id) {",
            "  document.querySelector('#navViews [data-view=\"' + id + '\"]').click();",
            "}",
            "const body = document.body.classList, out = {};",
            "fillViewSel();",
            "out.open = marks(); out.hasNav = body.contains('has-nav');",
            "click('a'); out.same = opened.slice();",
            "out.drawer = body.contains('nav-open');",
            "out.expanded = document.getElementById('navBtn')"
            ".getAttribute('aria-expanded');",
            "click('b'); out.other = opened.slice();",
            "overviewOpen = true; fillViewSel(); out.overview = marks();",
            "click('a'); out.fromOverview = opened.slice();",
            "views = []; fillViewSel();",
            "out.empty = [marks().length, body.contains('has-nav')];",
        ])
        out = run_js(setup, "out")
        self.assertEqual(out["open"], [
            ["a", "current", "page", "AlphaDiagram"],
            ["b", "", None, "FlowActivity"]])
        self.assertTrue(out["hasNav"])
        # the open view is not opened again, and the drawer still closes
        self.assertEqual(out["same"], [])
        self.assertEqual((out["drawer"], out["expanded"]), (False, "false"))
        self.assertEqual(out["other"], ["b"])
        # on the overview nothing is the open page; the last view is marked
        self.assertEqual(out["overview"], [
            ["a", "last", None, "AlphaDiagram"],
            ["b", "", None, "FlowActivity"]])
        self.assertEqual(out["fromOverview"], ["b", "a"])
        # no project, no panel
        self.assertEqual(out["empty"], [0, False])


class OverviewDataTests(unittest.TestCase):
    """Spec 0048, server side: what the Overview page reads and what may
    be written to overview.json. No browser."""

    MODEL = {
        "nodes": [
            {"id": "P::Stakeholder", "name": "Stakeholder", "kind": "part def",
             "abstract": True},
            {"id": "P::Nurse", "name": "Nurse", "kind": "part def"},
            {"id": "P::Owner", "name": "Owner", "kind": "part def"},
            {"id": "P::Needs::Quiet", "name": "Quiet", "kind": "requirement",
             "packagePath": "P::Needs"},
            {"id": "P::Needs::Light", "name": "Light", "kind": "requirement",
             "packagePath": "P::Needs"},
            {"id": "P::Reqs::Noise", "name": "Noise", "kind": "requirement",
             "packagePath": "P::Reqs"},
            {"id": "P::Reqs::Mass", "name": "Mass", "kind": "requirement",
             "packagePath": "P::Reqs"},
            {"id": "P::Fan", "name": "Fan", "kind": "part def"},
            {"id": "P::NoiseTest", "name": "NoiseTest", "kind": "verification def"},
        ],
        "edges": [
            {"kind": "specialization", "from": "P::Owner", "to": "P::Stakeholder"},
            {"kind": "stakeholder", "from": "P::Needs::Quiet", "to": "P::Nurse"},
            {"kind": "derive", "from": "P::Reqs::Noise", "to": "P::Needs::Quiet"},
            {"kind": "satisfy", "from": "P::Fan", "to": "P::Reqs::Noise"},
            {"kind": "verify", "from": "P::NoiseTest", "to": "P::Reqs::Noise"},
        ],
        "warnings": ["line 3: something odd"],
    }

    def test_status_counts_follow_the_trace(self):
        status = overview_mod.status(self.MODEL)
        self.assertEqual(status["stakeholders"], {"total": 2, "done": 1})
        self.assertEqual(status["needs"], {"total": 2, "done": 1})
        self.assertEqual(status["satisfied"], {"total": 2, "done": 1})
        self.assertEqual(status["verified"], {"total": 2, "done": 1})
        self.assertEqual(status["warnings"], 1)
        self.assertEqual(status["elements"], 9)
        # no model at all still answers, with nothing to count
        empty = overview_mod.status(None)
        self.assertEqual(empty["satisfied"], {"total": 0, "done": 0})

    def test_connect_then_sync_keeps_each_side_s_fields(self):
        data = overview_mod.apply(overview_mod.empty(), {
            "op": "connect",
            "connection": {"name": "Pump  housing", "tool": "Fusion 360",
                           "discipline": "Mechanical",
                           "url": "https://a360.co/abc"}})
        card = data["connections"][0]
        self.assertEqual(card, {"id": "pump-housing", "name": "Pump housing",
                                "tool": "Fusion 360", "discipline": "Mechanical",
                                "url": "https://a360.co/abc"})
        # nothing about synchronization can be typed with the card
        typed = overview_mod.apply(data, {
            "op": "connect",
            "connection": {"name": "Other", "via": "MCP",
                           "lastSync": "2026-01-01T00:00:00Z", "artifacts": 9}})
        self.assertEqual(sorted(typed["connections"][1]),
                         ["discipline", "id", "name", "tool", "url"])

        data = overview_mod.apply(data, {"op": "sync", "id": "pump-housing",
                                         "via": "MCP", "artifacts": 12},
                                  now="2026-12-01T10:00:00Z")
        card = data["connections"][0]
        self.assertEqual((card["via"], card["lastSync"], card["artifacts"]),
                         ("MCP", "2026-12-01T10:00:00Z", 12))
        # a person's edit keeps what the connector reported
        data = overview_mod.apply(data, {
            "op": "connect",
            "connection": {"id": "pump-housing", "name": "Housing",
                           "tool": "Onshape", "url": ""}})
        card = data["connections"][0]
        self.assertEqual((card["name"], card["tool"], card["url"]),
                         ("Housing", "Onshape", ""))
        self.assertEqual((card["via"], card["artifacts"]), ("MCP", 12))
        # and a report keeps what the person typed; `at` is normalized to UTC
        data = overview_mod.apply(data, {"op": "sync", "id": "pump-housing",
                                         "via": "file exchange",
                                         "at": "2026-12-02T12:00:00+02:00"})
        card = data["connections"][0]
        self.assertEqual(card["name"], "Housing")
        self.assertEqual(card["lastSync"], "2026-12-02T10:00:00Z")
        self.assertNotIn("artifacts", card)

        data = overview_mod.apply(data, {"op": "disconnect", "id": "pump-housing"})
        self.assertEqual(data["connections"], [])

    def test_a_second_card_of_the_same_name_gets_its_own_id(self):
        data = overview_mod.empty()
        for _ in range(3):
            data = overview_mod.apply(
                data, {"op": "connect", "connection": {"name": "Board"}})
        self.assertEqual([c["id"] for c in data["connections"]],
                         ["board", "board-2", "board-3"])

    def test_refused_operations(self):
        data = overview_mod.apply(
            overview_mod.empty(), {"op": "connect", "connection": {"name": "A"}})
        refused = [
            {"op": "connect", "connection": {"name": "  "}},
            {"op": "connect", "connection": {"name": "x" * 81}},
            {"op": "connect", "connection": {"name": "B", "url": "javascript:alert(1)"}},
            {"op": "connect", "connection": {"name": "B", "url": " JavaScript :x"}},
            {"op": "connect", "connection": {"name": "B", "url": "data:text/html,x"}},
            {"op": "connect", "connection": {"name": "B", "url": "../secret.txt"}},
            {"op": "connect", "connection": {"name": "B", "url": "C:\\secret.txt"}},
            {"op": "connect", "connection": {"name": "B", "url": "a\nb"}},
            {"op": "connect", "connection": {"id": "gone", "name": "B"}},
            {"op": "disconnect", "id": "gone"},
            {"op": "sync", "id": "gone"},
            {"op": "sync", "id": "a", "artifacts": -1},
            {"op": "sync", "id": "a", "artifacts": "12"},
            {"op": "sync", "id": "a", "artifacts": True},
            {"op": "sync", "id": "a", "at": "yesterday"},
            {"op": "describe", "summary": "x" * 401},
            {"op": "describe", "image": "../logo.png"},
            {"op": "describe", "image": "https://example.com/logo.png"},
            {"op": "describe", "image": "model.sysml"},
            {"op": "describe", "image": "drawing.svg"},
            {"op": "erase"},
            "connect",
        ]
        for op in refused:
            with self.assertRaises(overview_mod.OverviewError, msg=repr(op)):
                overview_mod.apply(data, op)
        for url in ["", "https://a360.co/x", "vscode://file/c:/model",
                    "fusion360://open?id=1", "docs/board.pdf"]:
            self.assertIsNone(overview_mod.link_problem(url), url)

    def test_a_hand_edited_file_is_read_tolerantly(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(overview_mod.load(folder), overview_mod.empty())
            (folder / "overview.json").write_text("{not json", encoding="utf-8")
            self.assertEqual(overview_mod.load(folder), overview_mod.empty())
            (folder / "overview.json").write_text(json.dumps({
                "image": "../outside.png",
                "summary": "  A   pump. ",
                "connections": [
                    {"id": "ok", "name": "Board", "url": "javascript:alert(1)",
                     "via": "MCP", "lastSync": "2026-12-01T10:00:00Z",
                     "artifacts": 3},
                    {"id": "ok", "name": "Twin"},          # the id is taken
                    {"id": "Bad Id", "name": "Nope"},
                    {"id": "noname"},
                    {"id": "typed", "name": "Typed", "via": "MCP",
                     "artifacts": 5},                      # no time: no report
                    "junk",
                ],
            }), encoding="utf-8")
            data = overview_mod.load(folder)
        self.assertEqual(data["image"], "")
        self.assertEqual(data["summary"], "A pump.")
        self.assertEqual([c["id"] for c in data["connections"]], ["ok", "typed"])
        self.assertEqual(data["connections"][0]["url"], "")
        self.assertEqual(data["connections"][0]["artifacts"], 3)
        self.assertNotIn("via", data["connections"][1])

    def test_api_round_trip(self):
        with ServerFixture() as srv:
            first = json.loads(srv.get("/api/overview"))
            self.assertEqual(first["connections"], [])
            self.assertEqual(first["status"]["satisfied"], {"total": 1, "done": 1})
            self.assertEqual(first["status"]["verified"], {"total": 1, "done": 0})
            self.assertEqual(first["files"]["count"], 1)
            self.assertRegex(first["files"]["lastChanged"],
                             r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            # the folder is given so the page can offer it to VS Code
            self.assertEqual(first["folder"], str(srv.folder.resolve()))
            self.assertFalse((srv.folder / "overview.json").exists())

            added = json.loads(srv.post("/api/overview", {
                "op": "connect",
                "connection": {"name": "Pump housing", "tool": "Fusion 360",
                               "discipline": "Mechanical",
                               "url": "https://a360.co/abc"}}))
            self.assertTrue(added["ok"])
            self.assertEqual(added["connections"][0]["id"], "pump-housing")
            self.assertFalse(added["connections"][0]["behind"])

            # a connector reports; a report older than the model text is behind
            old = json.loads(srv.post("/api/overview", {
                "op": "sync", "id": "pump-housing", "via": "MCP",
                "artifacts": 12, "at": "2001-01-01T00:00:00Z"}))
            self.assertTrue(old["connections"][0]["behind"])
            fresh = json.loads(srv.post("/api/overview", {
                "op": "sync", "id": "pump-housing", "via": "MCP",
                "artifacts": 14}))
            card = fresh["connections"][0]
            self.assertFalse(card["behind"])
            self.assertEqual((card["via"], card["artifacts"]), ("MCP", 14))

            json.loads(srv.post("/api/overview", {
                "op": "describe", "summary": "A pump that doses insulin."}))
            saved = json.loads(
                (srv.folder / "overview.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["version"], 1)
            self.assertEqual(saved["summary"], "A pump that doses insulin.")
            self.assertEqual(saved["connections"][0]["artifacts"], 14)
            # the worked-out parts are not stored
            for key in ("status", "files", "folder", "ok"):
                self.assertNotIn(key, saved)
            self.assertNotIn("behind", saved["connections"][0])

            again = json.loads(srv.get("/api/overview"))
            self.assertEqual(again["summary"], "A pump that doses insulin.")
            self.assertEqual(again["connections"][0]["name"], "Pump housing")

    def test_api_refuses_a_bad_operation_and_writes_nothing(self):
        with ServerFixture() as srv:
            for body in ({"op": "connect",
                          "connection": {"name": "X", "url": "javascript:alert(1)"}},
                         {"op": "sync", "id": "nobody"},
                         {"op": "nonsense"},
                         ["connect"]):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    srv.post("/api/overview", body)
                self.assertEqual(caught.exception.code, 400)
                caught.exception.close()
            self.assertFalse((srv.folder / "overview.json").exists())

    def test_picture_is_served_only_from_the_project_folder(self):
        png = bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000d49444154789c6360000002000001e221bc33000000"
            "0049454e44ae426082")
        with ServerFixture() as srv:
            with self.assertRaises(urllib.error.HTTPError) as none:
                srv.get_raw("/api/overview/image")
            self.assertEqual(none.exception.code, 404)
            none.exception.close()
            (srv.folder / "product.png").write_bytes(png)
            json.loads(srv.post("/api/overview",
                                {"op": "describe", "image": "product.png"}))
            status, headers, body = srv.get_raw("/api/overview/image")
            self.assertEqual(status, 200)
            self.assertEqual(headers["Content-Type"], "image/png")
            self.assertEqual(body, png)
            # a path written into the file by hand does not leave the folder
            (srv.folder / "overview.json").write_text(
                json.dumps({"image": "../product.png"}), encoding="utf-8")
            with self.assertRaises(urllib.error.HTTPError) as outside:
                srv.get_raw("/api/overview/image")
            self.assertEqual(outside.exception.code, 404)
            outside.exception.close()

    PNG = bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d49444154789c6360000002000001e221bc33000000"
        "0049454e44ae426082")

    def test_dropped_picture_is_kept_in_the_project(self):
        """Spec 0051: a picture dropped on the page is written under
        pictures/, named in overview.json, and served."""
        png = self.PNG
        with ServerFixture() as srv:
            sent = base64.b64encode(png).decode("ascii")
            answer = json.loads(srv.post("/api/overview", {
                "op": "picture", "name": "My Pump (v2).PNG", "data": sent}))
            self.assertTrue(answer["ok"])
            self.assertEqual(answer["image"], "pictures/My-Pump-v2.png")
            self.assertEqual(
                (srv.folder / "pictures" / "My-Pump-v2.png").read_bytes(), png)
            status, headers, body = srv.get_raw("/api/overview/image")
            self.assertEqual((status, headers["Content-Type"], body),
                             (200, "image/png", png))
            # the same picture again is not copied a second time
            again = json.loads(srv.post("/api/overview", {
                "op": "picture", "name": "My Pump (v2).PNG", "data": sent}))
            self.assertEqual(again["image"], "pictures/My-Pump-v2.png")
            self.assertEqual(len(list((srv.folder / "pictures").iterdir())), 1)
            # bytes that are not a picture are refused, whatever the name says
            for bad in ({"op": "picture", "name": "x.png",
                         "data": base64.b64encode(b"<svg onload=x>").decode()},
                        {"op": "picture", "name": "x.png", "data": "not base64!"},
                        {"op": "picture", "name": "x.png", "data": ""}):
                with self.assertRaises(urllib.error.HTTPError) as refused:
                    srv.post("/api/overview", bad)
                self.assertEqual(refused.exception.code, 400)
                refused.exception.close()
            self.assertEqual(len(list((srv.folder / "pictures").iterdir())), 1)
            self.assertEqual(
                overview_mod.load(srv.folder)["image"], "pictures/My-Pump-v2.png")

    def test_save_picture_names_and_limits(self):
        gif = b"GIF89a" + b"\x00" * 20
        webp = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 8
        jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 20
        with tempfile.TemporaryDirectory() as tmp:
            save = overview_mod.save_picture
            self.assertEqual(save(tmp, "logo.png", gif), "pictures/logo.gif")
            # a different picture under a name that is taken gets a number
            self.assertEqual(save(tmp, "logo.gif", gif + b"\x01"),
                             "pictures/logo-2.gif")
            self.assertEqual(save(tmp, "../../evil.webp", webp), "pictures/evil.webp")
            self.assertEqual(save(tmp, "", jpeg), "pictures/picture.jpg")
            with self.assertRaises(overview_mod.OverviewError):
                save(tmp, "big.png",
                     self.PNG + b"\x00" * overview_mod.PICTURE_MAX)

    def test_payload_leaves_the_folder_out_when_it_is_not_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = overview_mod.payload(Path(tmp), self.MODEL, [])
        self.assertNotIn("folder", data)
        self.assertEqual(data["files"], {"count": 0, "lastChanged": None})


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class OverviewPageTests(unittest.TestCase):
    """Spec 0048, the page: a project opens on its overview, and the
    cards say only what a connector reported."""

    @classmethod
    def setUpClass(cls):
        cls.srv = ServerFixture()
        cls.PURE_JS = viewer_js("const OVERVIEW_REFUSED_SCHEMES",
                                "// The Overview page itself.")

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()

    def setUp(self):
        (self.srv.folder / "overview.json").unlink(missing_ok=True)
        self.srv.layout_path.unlink(missing_ok=True)

    def body_classes(self, dom):
        m = re.search(r'<body(?: class="([^"]*)")?', dom)
        assert m, "body tag not found"
        return (m.group(1) or "").split()

    def test_project_opens_on_the_overview(self):
        dom = dump_dom(self.srv.url)
        self.assertIn("overview-open", self.body_classes(dom))
        self.assertRegex(dom, r'<div id="overview" aria-label="Project overview">')
        self.assertRegex(
            dom, r'<button[^>]*id="overviewBtn"[^>]*aria-pressed="true"')
        # the views are in the panel on the left (spec 0050); no view is
        # open here, and the one that was open last keeps a quiet mark
        panel = dom.split('<nav id="nav"')[1].split("</nav>")[0]
        self.assertRegex(panel, r'<button type="button" data-view="default" '
                                r'class="last">'
                                r'<span class="ov-name">Default</span>'
                                r'<span class="ov-kind">Diagram</span>')
        self.assertNotIn("aria-current", panel)
        page = dom.split('id="overview"')[1].split('<div id="legend"')[0]
        self.assertNotIn("data-view=", page)
        self.assertIn('id="ovOpenBtn">Open Default<', page)
        # the status, counted from the model: Fast is satisfied by Motor
        self.assertRegex(page, r'data-tile="satisfied"[^>]*>'
                               r'<span class="ov-label">Requirements satisfied</span>'
                               r'<span class="ov-num">1</span>'
                               r'<span class="ov-of">of 1</span>')
        self.assertRegex(page, r'data-tile="verified"[^>]*>.*?'
                               r'<span class="ov-num">0</span>'
                               r'<span class="ov-of">of 1</span>')
        self.assertIn("1 of 1 requirement has no verification", page)
        # the card the explorer works out itself: the same files, in VS Code
        self.assertIn("<h3>Model text</h3>", page)
        self.assertIn('<span class="ov-sync ok">Same files</span>', page)
        self.assertRegex(page, r'<a class="ov-act" href="vscode://file/[^"]+">'
                               r'Open in VS Code</a>')
        self.assertIn("+ Add connected model", page)
        self.assertIn("No description yet.", page)

    def test_a_view_link_skips_the_overview(self):
        dom = dump_dom(self.srv.url + "/?view=default")
        self.assertNotIn("overview-open", self.body_classes(dom))
        self.assertRegex(dom, r'<div id="overview" hidden=""')
        self.assertRegex(
            dom, r'<button[^>]*id="overviewBtn"[^>]*aria-pressed="false"')
        panel = dom.split('<nav id="nav"')[1].split("</nav>")[0]
        self.assertRegex(panel, r'<button type="button" data-view="default" '
                                r'class="current" aria-current="page">')

    def test_cards_show_what_was_reported(self):
        (self.srv.folder / "overview.json").write_text(json.dumps({
            "version": 1,
            "summary": "A robot that is fast.",
            "connections": [
                {"id": "housing", "name": "Housing", "tool": "Fusion 360",
                 "discipline": "Mechanical", "url": "https://a360.co/abc",
                 "via": "MCP", "lastSync": "2099-01-01T00:00:00Z",
                 "artifacts": 12},
                {"id": "firmware", "name": "Firmware", "tool": "GitHub",
                 "url": "docs/readme.md",
                 "via": "MCP", "lastSync": "2001-01-01T00:00:00Z",
                 "artifacts": 1},
                {"id": "board", "name": "Board <b>", "tool": "KiCad",
                 "url": "javascript:alert(1)"},
            ],
        }), encoding="utf-8")
        dom = dump_dom(self.srv.url)
        page = dom.split('id="overview"')[1].split('<div id="legend"')[0]
        self.assertIn("A robot that is fast.", page)

        def card(cid):
            return page.split('data-connection="%s"' % cid)[1].split(
                'data-connection="')[0].split('id="ovAddConnBtn"')[0]

        housing = card("housing")
        self.assertIn('<span class="ov-tool">Fusion 360 · Mechanical</span>', housing)
        self.assertIn('<span class="ov-sync ok">Connected via MCP</span>', housing)
        self.assertIn("12 artifacts exchanged", housing)
        self.assertIn('href="https://a360.co/abc" target="_blank" '
                      'rel="noopener noreferrer">Open in Fusion 360</a>', housing)
        # reported before the model text last changed: behind, and listed
        firmware = card("firmware")
        self.assertIn('<span class="ov-sync warn">'
                      'Model changed since the last synchronization</span>', firmware)
        self.assertIn("1 artifact exchanged", firmware)
        self.assertIn('href="/api/doc?path=docs%2Freadme.md"', firmware)
        self.assertIn("Firmware: the model changed since the last synchronization",
                      page.split('id="ovAttentionList"')[1])
        # no report, no state; a refused link is not a link; a name is text
        board = card("board")
        self.assertIn('<span class="ov-sync none">Not synchronized yet</span>', board)
        self.assertNotIn("<a ", board)
        self.assertIn("<h3>Board &lt;b&gt;</h3>", board)
        self.assertNotIn("javascript:", page)

    def test_a_picture_can_be_dropped_on_the_product_card(self):
        """Specs 0051 and 0056: an empty picture place shows a "+" that
        opens the picture popup, there are no picture buttons, and the page
        checks the file before it sends it."""
        dom = dump_dom(self.srv.url)
        page = dom.split('id="overview"')[1].split('<div id="legend"')[0]
        self.assertRegex(page, r'<div id="ovPicture" class="ov-pickable ov-empty"'
                               r'[^>]*title="Add a picture"[^>]*>\+</div>')
        self.assertNotIn("ovPictureBtn", page)
        self.assertNotIn("Remove picture", page)
        self.assertNotIn("ov-drop-hint", page)
        js = viewer_js("const OVERVIEW_PICTURE_TYPES", "(function setupPictureDrop")
        got = run_js(js, """[
            droppedPictureProblem({ name: "a.png", type: "image/png", size: 10 }),
            droppedPictureProblem({ name: "a.JPG", type: "", size: 10 }),
            droppedPictureProblem({ name: "a.svg", type: "image/svg+xml", size: 10 }),
            droppedPictureProblem({ name: "a.pdf", type: "application/pdf", size: 10 }),
            droppedPictureProblem({ name: "a.png", type: "image/png",
                                    size: 6 * 1024 * 1024 }),
            droppedPictureProblem(undefined),
        ]""")
        self.assertEqual(got, [
            None, None,
            "The picture must be a PNG, JPEG, GIF or WebP file.",
            "The picture must be a PNG, JPEG, GIF or WebP file.",
            "The picture is larger than 5 MB.",
            "Drop a picture file.",
        ])

    def test_links_that_may_be_opened(self):
        got = run_js(self.PURE_JS, """[
            "https://a360.co/x", "vscode://file/c:/m", "fusion360://open?id=1",
            "docs/board.pdf", "", "  ",
            "javascript:alert(1)", " JavaScript :alert(1)", "java\\tscript:x",
            "data:text/html,x", "vbscript:x", "blob:x", "about:blank",
            "../secret", "/etc/passwd", "C:\\\\secret.txt", null,
        ].map(overviewHref)""")
        self.assertEqual(got, [
            "https://a360.co/x", "vscode://file/c:/m", "fusion360://open?id=1",
            "/api/doc?path=docs%2Fboard.pdf", "", "",
            "", "", "", "", "", "", "", "", "", "", "",
        ])

    def test_sync_state_and_times(self):
        got = run_js(self.PURE_JS, """(() => {
            const now = Date.parse("2026-12-08T12:00:00Z");
            const at = mins => new Date(now - mins * 60000).toISOString();
            return {
                ago: [0, 5, 59, 60, 150, 60 * 24, 60 * 24 * 3, 60 * 24 * 40]
                    .map(m => agoText(at(m), now)),
                bad: agoText("not a time", now),
                none: syncState({ name: "A" }, now),
                ok: syncState({ name: "A", via: "MCP", artifacts: 1,
                                lastSync: at(120) }, now),
                bare: syncState({ name: "A", via: "", lastSync: at(120) }, now),
                behind: syncState({ name: "A", via: "MCP", artifacts: 12,
                                    lastSync: at(60 * 24 * 2), behind: true }, now),
                cards: overviewCards({ folder: "C:\\\\work\\\\my pump",
                    files: { count: 3, lastChanged: at(5) },
                    connections: [{ id: "x", name: "X" }] }, now),
                hosted: overviewCards({ connections: [{ id: "x", name: "X" }] }, now),
            };
        })()""")
        self.assertEqual(got["ago"], [
            "just now", "5 min ago", "59 min ago", "1 hour ago", "3 hours ago",
            "1 day ago", "3 days ago", "on 2026-10-29"])
        self.assertEqual(got["bad"], "")
        self.assertEqual(got["none"], {"tone": "none",
                                       "label": "Not synchronized yet", "detail": ""})
        self.assertEqual(got["ok"], {
            "tone": "ok", "label": "Connected via MCP",
            "detail": "last synchronized 2 hours ago · 1 artifact exchanged"})
        self.assertEqual(got["bare"]["label"], "Connected")
        self.assertEqual(got["behind"]["tone"], "warn")
        self.assertEqual(got["behind"]["detail"],
                         "Connected via MCP · last synchronized 2 days ago"
                         " · 12 artifacts exchanged")
        first, second = got["cards"]
        self.assertTrue(first["builtin"])
        self.assertEqual(first["url"], "vscode://file/C:/work/my%20pump")
        self.assertEqual(first["detail"], "3 model files · last changed 5 min ago")
        self.assertEqual(second["id"], "x")
        # hosted: no folder, so no card of the explorer's own
        self.assertEqual([c["id"] for c in got["hosted"]], ["x"])

    def test_tiles_and_what_needs_attention(self):
        got = run_js(self.PURE_JS, """(() => {
            const status = { stakeholders: { total: 4, done: 4 },
                             needs: { total: 5, done: 4 },
                             satisfied: { total: 6, done: 0 },
                             verified: { total: 0, done: 0 } };
            const warnings = ["w1", "w2", "w3", "w4", "w5", "w6", "w7", "w8"];
            return {
                tiles: overviewTiles(status).map(t => [t.id, t.done, t.total, t.tone,
                                                       Math.round(t.share * 100)]),
                empty: overviewTiles(undefined).map(t => t.tone),
                items: overviewAttention({ status, connections: [
                    { name: "Housing", behind: true,
                      lastSync: "2026-12-08T10:00:00Z" },
                    { name: "Board" }] }, warnings,
                    Date.parse("2026-12-08T12:00:00Z")).map(i => i.text),
                clean: overviewAttention({ status: {
                    needs: { total: 2, done: 2 } }, connections: [] }, []),
                initials: ["Survey Drone", "example", "insulin-pump", "", "x"]
                    .map(projectInitials),
                kinds: ["activity", "traceability", "bdd", undefined].map(viewKindLabel),
            };
        })()""")
        self.assertEqual(got["tiles"], [
            ["stakeholders", 4, 4, "done", 100], ["needs", 4, 5, "open", 80],
            ["satisfied", 0, 6, "open", 0], ["verified", 0, 0, "none", 0]])
        self.assertEqual(got["empty"], ["none"] * 4)
        self.assertEqual(got["items"], [
            "Housing: the model changed since the last synchronization (2 hours ago)",
            "1 of 5 needs has no requirement derived from them",
            "6 of 6 requirements are not satisfied by an element",
            "w1", "w2", "w3", "w4", "w5", "w6",
            "and 2 more model warnings"])
        self.assertEqual(got["clean"], [])
        self.assertEqual(got["initials"], ["SD", "EX", "IP", "?", "X"])
        self.assertEqual(got["kinds"],
                         ["Activity", "Traceability", "Diagram", "Diagram"])

    def test_button_opens_and_closes_the_page_and_the_address_follows(self):
        setup = "\n".join([
            "document.body.innerHTML += '<div id=\"overview\" hidden></div>"
            "<button id=\"overviewBtn\" aria-pressed=\"false\"></button>';",
            "let overviewOpen = false, currentProjectId = 'p1', activeViewId = 'v1';",
            "let calls = [], seen = [];",
            "function fillViewSel() { calls.push('fill'); }",
            "function closeMenus() { calls.push('menus'); }",
            "function renderOverview() { calls.push('render'); }",
            "function loadOverview() { calls.push('load'); }",
            "history.pushState = (a, b, url) => seen.push('push ' + url.split('?')[1]);",
            "history.replaceState = (a, b, url) => seen.push('replace ' + url.split('?')[1]);",
            viewer_js("function deepLinkPath(", "function showLinkNotice("),
            viewer_js("function setOverviewOpen(on, opts)",
                      "async function loadOverview()"),
            "const box = document.getElementById('overview');",
            "const btn = document.getElementById('overviewBtn');",
            "function snap() {",
            "  return { open: overviewOpen, hidden: box.hidden,",
            "           body: document.body.classList.contains('overview-open'),",
            "           pressed: btn.getAttribute('aria-pressed'),",
            "           calls: calls.splice(0), seen: seen.splice(0) };",
            "}",
            "const out = [];",
            "setOverviewOpen(true, { push: true }); out.push(snap());",
            "setOverviewOpen(false, { push: true }); out.push(snap());",
            "setOverviewOpen(true, { keepUrl: true }); out.push(snap());",
        ])
        opened, closed, quiet = run_js(setup, "out")
        self.assertEqual((opened["open"], opened["hidden"], opened["body"],
                          opened["pressed"]), (True, False, True, "true"))
        self.assertEqual(opened["calls"], ["fill", "menus", "render", "load"])
        # the overview is the address without a view
        self.assertEqual(opened["seen"], ["push project=p1"])
        self.assertEqual((closed["open"], closed["hidden"], closed["body"],
                          closed["pressed"]), (False, True, False, "false"))
        self.assertEqual(closed["calls"], ["fill"])
        self.assertEqual(closed["seen"], ["push project=p1&view=v1"])
        self.assertEqual(quiet["seen"], [])

    def test_page_hides_the_canvas_controls_and_keeps_the_keys_quiet(self):
        page = self.srv.get("/")
        for sel in ["#legend", "#zoombar", "#activityBar", "#contextBar",
                    "#stakeholderBar", "#quickAdd", "#tree", "#sheet"]:
            self.assertIn("body.overview-open " + sel, page)
        self.assertIn("if (!model || !activeView || overviewOpen) return;", page)
        # choosing a view anywhere leaves the overview
        switch = viewer_js("async function switchToView(",
                           'document.getElementById("copyLinkBtn")')
        self.assertIn("if (overviewOpen) setOverviewOpen(false, { keepUrl: true });",
                      switch)


class OverviewProgressTests(unittest.TestCase):
    """Spec 0049, server side: the log of a connected model's reports,
    what changed since a baseline, method progress, and the report."""

    MODEL = OverviewDataTests.MODEL

    def changed_model(self):
        model = json.loads(json.dumps(self.MODEL))
        model["nodes"] = [n for n in model["nodes"] if n["id"] != "P::Reqs::Mass"]
        model["nodes"].append({"id": "P::Pump", "name": "Pump", "kind": "part def"})
        model["nodes"].append({"id": "P::Fan::blade", "name": "blade", "kind": "part",
                               "usageOwner": "P::Fan"})
        for node in model["nodes"]:
            if node["id"] == "P::Nurse":
                node["doc"] = "Works the night shift."
        # a new link marks the element it leaves as changed
        model["edges"].append(
            {"kind": "satisfy", "from": "P::Fan", "to": "P::Needs::Light"})
        return model

    def test_sync_reports_are_kept_as_a_log_newest_first(self):
        data = overview_mod.apply(
            overview_mod.empty(), {"op": "connect", "connection": {"name": "Housing"}})
        for at, message, count in (
                ("2026-12-02T10:00:00Z", "Pulled interface dimensions", 12),
                ("2026-11-25T14:00:00Z", "Exported the envelope", 9),
                ("2026-12-05T08:00:00Z", "  Linked   test cases ", 14)):
            data = overview_mod.apply(data, {
                "op": "sync", "id": "housing", "via": "MCP",
                "artifacts": count, "message": message, "at": at})
        card = data["connections"][0]
        log = card["history"]
        self.assertEqual([e["message"] for e in log], [
            "Linked test cases", "Pulled interface dimensions",
            "Exported the envelope"])
        self.assertEqual([e["at"][:10] for e in log],
                         ["2026-12-05", "2026-12-02", "2026-11-25"])
        for entry in log:
            self.assertRegex(entry["id"], r"^[0-9a-f]{7}$")
        self.assertEqual(len({e["id"] for e in log}), 3)
        # the card says what its newest report said
        self.assertEqual((card["lastSync"], card["via"], card["artifacts"]),
                         ("2026-12-05T08:00:00Z", "MCP", 14))
        # an older report joins the log and leaves the card's state alone
        data = overview_mod.apply(data, {
            "op": "sync", "id": "housing", "via": "file exchange",
            "at": "2026-11-01T00:00:00Z"})
        card = data["connections"][0]
        self.assertEqual(card["lastSync"], "2026-12-05T08:00:00Z")
        self.assertEqual(card["history"][-1]["via"], "file exchange")
        self.assertNotIn("artifacts", card["history"][-1])
        # the same report twice is one entry
        again = overview_mod.apply(data, {
            "op": "sync", "id": "housing", "via": "file exchange",
            "at": "2026-11-01T00:00:00Z"})
        self.assertEqual(len(again["connections"][0]["history"]), 4)
        with self.assertRaises(overview_mod.OverviewError):
            overview_mod.apply(data, {"op": "sync", "id": "housing", "message": 5})
        # a person's edit keeps the log
        edited = overview_mod.apply(data, {
            "op": "connect", "connection": {"id": "housing", "name": "Case"}})
        self.assertEqual(len(edited["connections"][0]["history"]), 4)

    def test_log_is_capped_and_an_old_file_reads_as_one_report(self):
        data = overview_mod.apply(
            overview_mod.empty(), {"op": "connect", "connection": {"name": "Board"}})
        for day in range(overview_mod.HISTORY_MAX + 5):
            data = overview_mod.apply(data, {
                "op": "sync", "id": "board", "artifacts": day,
                "at": "2026-01-01T00:%02d:00Z" % day})
        log = data["connections"][0]["history"]
        self.assertEqual(len(log), overview_mod.HISTORY_MAX)
        self.assertEqual(log[0]["artifacts"], overview_mod.HISTORY_MAX + 4)
        self.assertEqual(log[-1]["artifacts"], 5)
        # written before the log was kept: the reported fields are one entry
        old = overview_mod.clean({"connections": [
            {"id": "cad", "name": "CAD", "via": "MCP",
             "lastSync": "2026-12-01T10:00:00Z", "artifacts": 3}]})
        card = old["connections"][0]
        self.assertEqual(len(card["history"]), 1)
        self.assertEqual((card["history"][0]["via"], card["history"][0]["artifacts"],
                          card["history"][0]["message"]), ("MCP", 3, ""))
        # an entry that cannot be read is dropped, the rest stay
        mixed = overview_mod.clean({"connections": [
            {"id": "cad", "name": "CAD", "history": [
                {"at": "not a time"}, "junk",
                {"at": "2026-12-01T10:00:00Z", "via": "MCP", "message": "ok"}]}]})
        self.assertEqual([e["message"] for e in mixed["connections"][0]["history"]],
                         ["ok"])

    def test_snapshot_diff_names_what_was_added_changed_and_removed(self):
        before = overview_mod.snapshot(self.MODEL)
        self.assertEqual(before["P::Fan"][:2], ["Fan", "part def"])
        self.assertRegex(before["P::Fan"][2], r"^[0-9a-f]{10}$")
        self.assertEqual(overview_mod.diff(before, overview_mod.snapshot(self.MODEL)),
                         {"added": [], "removed": [], "changed": []})
        after = overview_mod.snapshot(self.changed_model())
        self.assertNotIn("P::Fan::blade", after)     # a usage is not an element
        result = overview_mod.diff(before, after)
        self.assertEqual(result["added"],
                         [{"id": "P::Pump", "name": "Pump", "kind": "part def",
                           "context": ""}])
        self.assertEqual(result["removed"],
                         [{"id": "P::Reqs::Mass", "name": "Mass", "kind": "requirement",
                           "context": ""}])
        self.assertEqual([r["name"] for r in result["changed"]], ["Fan", "Nurse"])
        # anything that is not a snapshot compares as empty
        self.assertEqual(overview_mod.diff(None, {"a": ["A", "part def"]}),
                         {"added": [], "removed": [], "changed": []})
        self.assertEqual(overview_mod.snapshot(None), {})

    def test_changes_are_told_in_context(self):
        """Spec 0070: each row says where the element sits, or what links
        a changed element gained and lost."""
        before = overview_mod.snapshot(self.MODEL)
        self.assertEqual(before["P::Needs::Quiet"][3], ["need of Nurse"])
        self.assertEqual(before["P::Reqs::Noise"][3], ["derived from Quiet"])
        self.assertEqual(before["P::Fan"][3], ["satisfies Noise"])
        model = json.loads(json.dumps(self.MODEL))
        model["nodes"] += [
            {"id": "P::Motor", "name": "Motor", "kind": "part def"},
            {"id": "P::Needs::Calm", "name": "Calm", "kind": "requirement"},
            {"id": "P::Fan::motor", "name": "motor", "kind": "part",
             "usageOwner": "P::Fan"}]
        model["edges"] = [e for e in model["edges"] if e["kind"] != "satisfy"] + [
            {"kind": "composition", "from": "P::Fan", "to": "P::Motor",
             "label": "motor", "usageId": "P::Fan::motor"},
            {"kind": "composition", "from": "P::Fan", "to": "P::Fan::motor",
             "label": ""},
            {"kind": "stakeholder", "from": "P::Needs::Calm", "to": "P::Owner"}]
        for node in model["nodes"]:
            if node["id"] == "P::NoiseTest":
                node["doc"] = "Measured at one metre."
        result = overview_mod.diff(before, overview_mod.snapshot(model))
        self.assertEqual({r["name"]: r["context"] for r in result["added"]},
                         {"Motor": "part of Fan", "Calm": "need of Owner"})
        self.assertEqual({r["name"]: r["context"] for r in result["changed"]}, {
            "Fan": "now has part motor, no longer satisfies Noise",
            "NoiseTest": ""})
        # the text itself is the detail; "details edited" is only the
        # fallback when the snapshot has no fields (spec 0099)
        noise = next(r for r in result["changed"] if r["name"] == "NoiseTest")
        self.assertEqual(noise["detail"],
                         ['text: "" → "Measured at one metre."'])
        # many links moved: two, then a count
        self.assertEqual(overview_mod.change_context(
            ["a", "b"], ["c", "d", "e"]),
            "now c, now d, 3 more link changes")
        # a baseline written before spec 0070 has no facts: the row shows
        # where the element sits now
        old = {k: v[:3] for k, v in before.items()}
        result = overview_mod.diff(old, overview_mod.snapshot(model))
        self.assertEqual({r["name"]: r["context"] for r in result["changed"]},
                         {"Fan": "has part motor", "NoiseTest": "verifies Noise"})
        self.assertEqual({r["name"]: r["context"] for r in result["added"]},
                         {"Motor": "part of Fan", "Calm": "need of Owner"})

    def _requirement(self, name, short, doc, attrs=None):
        node = {
            "id": "SystemRequirements::" + name,
            "name": name,
            "kind": "requirement",
            "shortName": short,
            "doc": doc,
            "attributes": ["%s = \"%s\"" % (key, value)
                           for key, value in (attrs or {}).items()],
        }
        return {"nodes": [node], "edges": []}

    def test_a_renamed_requirement_is_one_change_with_field_detail(self):
        # Spec 0099: REQ-1 stays, so a rename plus a dropped test method
        # is one changed row, not one added and one removed.
        before = overview_mod.snapshot(self._requirement(
            "MotorCutOffAt25KmH", "REQ-1",
            "The motor shall cut off at 25 km/h.",
            {"verificationMethod": "test", "successCriterion": "EN 15194"}))
        after_model = self._requirement(
            "MotorCutOffAt45KmH", "REQ-1",
            "The motor shall cut off at 45 km/h.",
            {})
        after = overview_mod.snapshot(after_model)
        self.assertIn("REQ-1", before)
        self.assertNotIn("SystemRequirements::MotorCutOffAt25KmH", before)
        result = overview_mod.diff(before, after)
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])
        self.assertEqual(len(result["changed"]), 1)
        row = result["changed"][0]
        self.assertEqual(row["id"], "REQ-1")
        self.assertEqual(row["name"], "MotorCutOffAt45KmH")
        self.assertEqual(row["detail"], [
            "renamed MotorCutOffAt25KmH → MotorCutOffAt45KmH",
            'text: "The motor shall cut off at 25 km/h." → '
            '"The motor shall cut off at 45 km/h."',
            "verification method removed (test)",
            "success criterion removed (EN 15194)",
        ])
        # an element with no short id is still matched by its qualified name
        plain = {"nodes": [{"id": "P::Fan", "name": "Fan", "kind": "part def"}],
                 "edges": []}
        renamed = {"nodes": [{"id": "P::Blower", "name": "Blower", "kind": "part def"}],
                   "edges": []}
        fallen = overview_mod.diff(overview_mod.snapshot(plain),
                                   overview_mod.snapshot(renamed))
        self.assertEqual([r["name"] for r in fallen["added"]], ["Blower"])
        self.assertEqual([r["name"] for r in fallen["removed"]], ["Fan"])
        from system_explorer import report_pptx
        slide = report_pptx._changes_slide({
            "changes": result,
            "since": {"name": "Review", "at": "2026-12-01T00:00:00Z"},
        })
        deck = slide.xml()
        self.assertIn("renamed MotorCutOffAt25KmH", deck)
        self.assertIn("verification method removed (test)", deck)

    def test_an_old_baseline_still_loads_and_lines_up(self):
        # A snapshot from before spec 0099 is keyed by qualified name and
        # has no fields. An unchanged element is not added and removed.
        # A text edit with no stored fields falls back to "details edited".
        current = self._requirement(
            "MotorCutOffAt25KmH", "REQ-1",
            "The motor shall cut off at 25 km/h.",
            {"verificationMethod": "test"})
        fresh = overview_mod.snapshot(current)
        legacy = {}
        for entry in fresh.values():
            legacy[entry[4]["qualified"]] = entry[:4]
        self.assertEqual(
            overview_mod.diff(legacy, fresh),
            {"added": [], "removed": [], "changed": []})
        edited = overview_mod.snapshot(self._requirement(
            "MotorCutOffAt25KmH", "REQ-1",
            "The motor shall cut off at 45 km/h.",
            {"verificationMethod": "test"}))
        result = overview_mod.diff(legacy, edited)
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["changed"][0]["context"], "details edited")
        self.assertNotIn("detail", result["changed"][0])
        # three items, from before the facts were stored, still compare
        older = {key: value[:3] for key, value in legacy.items()}
        result = overview_mod.diff(older, fresh)
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["changed"], [])
        # a real replacement, with a new short id, stays add and remove
        replaced = overview_mod.snapshot(self._requirement(
            "MotorCutOffAt45KmH", "REQ-2",
            "The motor shall cut off at 45 km/h."))
        result = overview_mod.diff(fresh, replaced)
        self.assertEqual([r["id"] for r in result["added"]], ["REQ-2"])
        self.assertEqual([r["id"] for r in result["removed"]], ["REQ-1"])

    def test_baseline_keeps_the_state_and_changes_are_told_against_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(overview_mod.list_baselines(folder), [])
            self.assertIsNone(overview_mod.changes_since(folder, self.MODEL))
            first, path = overview_mod.create_baseline(
                folder, "  Design   review 1 ", self.MODEL, now="2026-11-20T09:00:00Z")
            self.assertEqual(first["id"], "20261120-090000-design-review-1")
            self.assertEqual(path, folder / "baselines" / (first["id"] + ".json"))
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((saved["name"], saved["at"]),
                             ("Design review 1", "2026-11-20T09:00:00Z"))
            self.assertEqual(saved["status"]["satisfied"], {"total": 2, "done": 1})
            second, _ = overview_mod.create_baseline(
                folder, "Sprint 4", self.changed_model(), now="2026-12-04T09:00:00Z")
            # junk beside them is not a baseline
            (folder / "baselines" / "notes.json").write_text("{}", encoding="utf-8")
            (folder / "baselines" / "20260101-000000-bad.json").write_text(
                "{broken", encoding="utf-8")
            self.assertEqual([b["name"] for b in overview_mod.list_baselines(folder)],
                             ["Sprint 4", "Design review 1"])

            # the newest baseline unless one is named
            latest = overview_mod.changes_since(folder, self.changed_model())
            self.assertEqual(latest["since"]["id"], second["id"])
            self.assertEqual((latest["added"], latest["removed"], latest["changed"]),
                             ([], [], []))
            older = overview_mod.changes_since(
                folder, self.changed_model(), first["id"])
            self.assertEqual(older["since"], {
                "id": first["id"], "name": "Design review 1",
                "at": "2026-11-20T09:00:00Z"})
            self.assertEqual([r["name"] for r in older["added"]], ["Pump"])
            self.assertEqual([r["name"] for r in older["removed"]], ["Mass"])
            self.assertEqual(older["status"]["satisfied"], {"total": 2, "done": 1})
            # an id that is not a baseline falls back to the newest
            self.assertEqual(overview_mod.changes_since(
                folder, self.MODEL, "../../layout")["since"]["id"], second["id"])
            self.assertIsNone(overview_mod.load_baseline(folder, "../../layout"))

            for name in ("", "   ", None, "x" * 81):
                with self.assertRaises(overview_mod.OverviewError, msg=repr(name)):
                    overview_mod.create_baseline(folder, name, self.MODEL)
            with self.assertRaises(overview_mod.OverviewError):
                overview_mod.create_baseline(
                    folder, "Sprint 4", self.MODEL, now="2026-12-04T09:00:00Z")

    def test_method_progress_reads_the_activity_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            fresh = overview_mod.method_progress(folder)
            self.assertEqual(len(fresh), len(_ACTIVITIES))
            # the optional benchmark is last and never next (spec 0059)
            self.assertEqual([r["status"] for r in fresh],
                             ["next"] + ["later"] * (len(_ACTIVITIES) - 2) + ["optional"])
            self.assertEqual([r["optional"] for r in fresh],
                             [False] * (len(_ACTIVITIES) - 1) + [True])
            self.assertEqual(fresh[0]["name"], _ACTIVITIES[0].name)
            self.assertEqual(fresh[0]["view"], _ACTIVITIES[0].view_id)
            first, second, third = _ACTIVITIES[0], _ACTIVITIES[1], _ACTIVITIES[2]
            _describe(folder)  # Describe the project is read from the model
            for activity, text in (
                    (second, "activity: %s\nstatus: open\nexit:\n"
                             "  - id: a\n    met: true\n    text: One.\n"
                             "  - id: b\n    met: false\n    text: Two.\n" % second.id),):
                path = folder / activity.state_file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            rows = overview_mod.method_progress(folder)
            self.assertEqual([r["status"] for r in rows[:4]],
                             ["done", "open", "later", "later"])
            self.assertEqual(rows[0]["rules"], {"total": 1, "met": 1})
            self.assertEqual(rows[0]["id"], first.id)
            self.assertEqual(rows[1]["rules"], {"total": 2, "met": 1})
            self.assertEqual(rows[2]["id"], third.id)

    def test_attention_is_told_in_words(self):
        data = {"connections": [{"name": "Housing", "behind": True},
                                {"name": "Board", "behind": False}],
                "status": {"stakeholders": {"total": 4, "done": 4},
                           "needs": {"total": 5, "done": 4},
                           "satisfied": {"total": 6, "done": 0},
                           "verified": {"total": 1, "done": 0}}}
        self.assertEqual(overview_mod.attention(data, ["line 3: odd"]), [
            "Housing: the model changed since the last synchronization",
            "1 of 5 needs has no requirement derived from them",
            "6 of 6 requirements are not satisfied by an element",
            "1 of 1 requirement has no verification",
            "line 3: odd"])
        self.assertEqual(overview_mod.attention({}, None), [])

    def deck_text(self, data):
        """Every part of the .pptx parsed as XML; the text of each slide."""
        import xml.etree.ElementTree as ET
        import zipfile
        slides = {}
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            for name in names:
                root = ET.fromstring(z.read(name))      # raises if not well formed
                if name.startswith("ppt/slides/slide"):
                    slides[name] = " | ".join(
                        t.text or "" for t in root.iter(
                            "{http://schemas.openxmlformats.org/drawingml/2006/main}t"))
        for part in ("[Content_Types].xml", "_rels/.rels", "ppt/presentation.xml",
                     "ppt/_rels/presentation.xml.rels", "ppt/theme/theme1.xml",
                     "ppt/slideMasters/slideMaster1.xml",
                     "ppt/slideLayouts/slideLayout1.xml", "docProps/core.xml"):
            self.assertIn(part, names)
        return [slides[k] for k in sorted(slides)]

    def test_progress_report_is_a_deck_of_six_slides(self):
        from system_explorer import report_pptx
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            overview_mod.create_baseline(
                folder, "Review <1> & more", self.MODEL, now="2026-11-20T09:00:00Z")
            data = overview_mod.apply(overview_mod.empty(), {
                "op": "connect", "connection": {"name": "Housing", "tool": "Fusion 360",
                                                "discipline": "Mechanical"}})
            data = overview_mod.apply(data, {"op": "describe", "summary": "A fan."})
            for at, message in (("2026-11-10T00:00:00Z", "Before the review"),
                                ("2026-12-01T00:00:00Z", "Pulled <dims> & mass")):
                data = overview_mod.apply(data, {
                    "op": "sync", "id": "housing", "via": "MCP", "artifacts": 1,
                    "message": message, "at": at})
            overview_mod.save(folder, data)
            report = overview_mod.report_data(
                folder, self.changed_model(), [], "Quiet\x07 Fan",
                now="2026-12-09T10:00:00Z")
        self.assertEqual(report["since"]["name"], "Review <1> & more")
        self.assertEqual(report["statusThen"]["satisfied"], {"total": 2, "done": 1})
        self.assertEqual([r["name"] for r in report["changes"]["added"]], ["Pump"])
        # only the reports after the baseline count as this period's
        self.assertEqual([e["message"] for e in report["connections"][0]["reports"]],
                         ["Pulled <dims> & mass"])
        deck = report_pptx.build(report)
        self.assertEqual(deck[:2], b"PK")
        title, trace, changes, method, models, attention = self.deck_text(deck)
        self.assertIn("Quiet Fan", title)
        self.assertIn("Progress since Review <1> & more (2026-11-20)", title)
        self.assertIn("A fan.", title)
        self.assertIn("Where the trace stands", trace)
        self.assertIn("Requirements satisfied", trace)
        self.assertIn("was 1 of 2", trace)
        self.assertIn("What changed in the model", changes)
        self.assertIn("Pump (part def)", changes)
        self.assertIn("Mass (requirement)", changes)
        self.assertIn("Method progress", method)
        self.assertIn(_ACTIVITIES[0].name, method)
        self.assertIn("Housing", models)
        self.assertIn("Pulled <dims> & mass", models)
        self.assertNotIn("Before the review", models)
        self.assertIn("Needs attention", attention)
        try:
            from pptx import Presentation
        except ImportError:
            return
        # python-pptx is not a dependency; where it is installed it must
        # read the deck too
        self.assertEqual(len(Presentation(io.BytesIO(deck)).slides), 6)

    def test_report_without_a_baseline_is_a_status_report(self):
        from system_explorer import report_pptx
        with tempfile.TemporaryDirectory() as tmp:
            report = overview_mod.report_data(Path(tmp), self.MODEL, [], "Fan")
        self.assertIsNone(report["since"])
        self.assertIsNone(report["changes"])
        title, trace, changes, _method, models, _attention = self.deck_text(
            report_pptx.build(report))
        self.assertIn("Project status", title)
        self.assertNotIn("was ", trace)
        self.assertIn("No baseline has been set", changes)
        self.assertIn("No connected model is listed", models)

    def test_api_baseline_changes_and_report(self):
        with ServerFixture() as srv:
            first = json.loads(srv.get("/api/overview"))
            self.assertEqual(first["baselines"], [])
            self.assertIsNone(first["changes"])
            self.assertIn("TestPkg::Motor", first["snapshot"])
            self.assertEqual(len(first["method"]), len(_ACTIVITIES))

            made = json.loads(srv.post("/api/overview",
                                       {"op": "baseline", "name": "Kickoff"}))
            self.assertTrue(made["ok"])
            self.assertEqual(made["changes"]["since"]["name"], "Kickoff")
            self.assertEqual(made["changes"]["added"], [])
            baseline_id = made["baselines"][0]["id"]
            self.assertTrue(
                (srv.folder / "baselines" / (baseline_id + ".json")).is_file())

            srv.model_path.write_text(
                SAMPLE.rstrip()[:-1] + "    part def Gripper;\n}\n", encoding="utf-8")
            now = json.loads(srv.get("/api/overview?since=" + baseline_id))
            self.assertEqual([r["name"] for r in now["changes"]["added"]], ["Gripper"])
            self.assertEqual(now["changes"]["since"]["id"], baseline_id)

            status, headers, body = srv.get_raw(
                "/api/overview/report.pptx?since=" + baseline_id)
            self.assertEqual(status, 200)
            self.assertEqual(
                headers["Content-Type"],
                "application/vnd.openxmlformats-officedocument."
                "presentationml.presentation")
            self.assertRegex(headers["Content-Disposition"],
                             r'^attachment; filename="[A-Za-z0-9\-]+-progress-'
                             r'\d{4}-\d\d-\d\d\.pptx"$')
            slides = self.deck_text(body)
            self.assertEqual(len(slides), 6)
            self.assertIn("Progress since Kickoff", slides[0])
            self.assertIn("Gripper (part def)", slides[2])

            with self.assertRaises(urllib.error.HTTPError) as caught:
                srv.post("/api/overview", {"op": "baseline", "name": "  "})
            self.assertEqual(caught.exception.code, 400)
            caught.exception.close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class OverviewProgressPageTests(unittest.TestCase):
    """Spec 0049, the page: method progress, what changed since the last
    visit or a baseline, a connected model's history, and the report."""

    @classmethod
    def setUpClass(cls):
        cls.PURE_JS = viewer_js("const OVERVIEW_REFUSED_SCHEMES",
                                "// The Overview page itself.")

    def test_snapshots_visits_and_the_rows_of_the_change_list(self):
        got = run_js(self.PURE_JS, """(() => {
            const old = { a: ["Alpha", "part def", "1"], b: ["Beta", "requirement", "1"],
                          c: ["Gone", "part def", "1"] };
            const cur = { a: ["Alpha", "part def", "2"], b: ["Beta", "requirement", "1"],
                          d: ["delta", "part def", "1"], e: ["Echo", "actor def", "1"] };
            const diff = diffSnapshots(old, cur);
            const many = { added: [], changed: [], removed: [] };
            for (let i = 0; i < 20; i++)
                many.added.push({ id: "n" + i, name: "N" + i, kind: "part def" });
            const t0 = 1000000000000, min = 60000;
            const first = rollVisit(null, old, { s: 1 }, t0);
            const reload = rollVisit(first, cur, { s: 2 }, t0 + 5 * min);
            const later = rollVisit(reload, cur, { s: 3 }, t0 + 5 * min + 31 * min);
            const again = rollVisit(later, old, { s: 4 }, t0 + 40 * min);
            return {
                diff, same: diffSnapshots(cur, cur), none: diffSnapshots(null, null),
                rows: changeRows(diff).map(r => r.sign + " " + r.name),
                capped: changeRows(many).map(r => r.name),
                toggles: [changeRows(many).pop().toggle,
                          changeRows(many, true).pop().toggle],
                all: changeRows(many, true).map(r => r.name),
                context: diffSnapshots(
                    { f: ["Fan", "part def", "1", ["satisfies Noise"]],
                      t: ["Test", "verification def", "1", []],
                      g: ["Gone", "requirement", "1", ["need of Nurse"]] },
                    { f: ["Fan", "part def", "2", ["has part motor"]],
                      t: ["Test", "verification def", "2", []],
                      m: ["Motor", "part def", "1", ["part of Fan", "b", "c"]] }),
                oldBaseline: diffSnapshots(
                    { f: ["Fan", "part def", "1"] },
                    { f: ["Fan", "part def", "2", ["has part motor"]] }).changed,
                summary: [changeSummary(diff), changeSummary(diffSnapshots(cur, cur))],
                visits: [first.prev, reload.prev, later.prev.status, again.prev.status,
                         again.cur.status, again.active - t0],
                deltas: statusDeltas(
                    { needs: { total: 5, done: 0 }, satisfied: { total: 6, done: 0 },
                      warnings: 2 },
                    { needs: { total: 5, done: 4 }, satisfied: { total: 6, done: 0 },
                      warnings: 0 }),
                noDeltas: statusDeltas(null, { needs: { total: 1, done: 1 } }),
            };
        })()""")
        self.assertEqual([r["name"] for r in got["diff"]["added"]], ["Echo", "delta"])
        self.assertEqual([r["name"] for r in got["diff"]["changed"]], ["Alpha"])
        self.assertEqual(got["diff"]["removed"],
                         [{"id": "c", "name": "Gone", "kind": "part def",
                           "context": ""}])
        self.assertEqual(got["same"], {"added": [], "removed": [], "changed": []})
        self.assertEqual(got["none"], {"added": [], "removed": [], "changed": []})
        self.assertEqual(got["rows"],
                         ["+ Echo", "+ delta", "~ Alpha", "− Gone"])
        self.assertEqual(len(got["capped"]), 12)
        self.assertEqual(got["capped"][-1], "and 9 more")
        # spec 0070: "and N more" opens every row; then "Show fewer"
        self.assertEqual(got["toggles"], ["more", "less"])
        self.assertEqual(got["all"], ["N%d" % i for i in range(20)] + ["Show fewer"])
        ctx = got["context"]
        self.assertEqual([(r["name"], r["context"]) for r in ctx["added"]],
                         [("Motor", "part of Fan, b")])
        self.assertEqual([(r["name"], r["context"]) for r in ctx["removed"]],
                         [("Gone", "need of Nurse")])
        self.assertEqual([(r["name"], r["context"]) for r in ctx["changed"]],
                         [("Fan", "now has part motor, no longer satisfies Noise"),
                          ("Test", "details edited")])
        self.assertEqual(got["oldBaseline"][0]["context"], "has part motor")
        self.assertEqual(got["summary"], ["2 added · 1 changed · 1 removed", ""])
        # the first visit has nothing before it; a reload stays in the visit;
        # the first open after a break compares with the visit before
        self.assertEqual(got["visits"],
                         [None, None, {"s": 2}, {"s": 2}, {"s": 4}, 40 * 60000])
        self.assertEqual(got["deltas"], [
            "Needs with a requirement: 4 of 5 (was 0 of 5)",
            "Model warnings: 0 (was 2)"])
        self.assertEqual(got["noDeltas"], [])

    def test_the_javascript_diff_matches_the_python_diff(self):
        """Spec 0099: the page's diffSnapshots and overview.diff agree."""
        def requirement(name, short, doc, attrs=None):
            return {"nodes": [{
                "id": "SystemRequirements::" + name,
                "name": name,
                "kind": "requirement",
                "shortName": short,
                "doc": doc,
                "attributes": ['%s = "%s"' % (key, value)
                               for key, value in (attrs or {}).items()],
            }], "edges": []}

        before = overview_mod.snapshot(requirement(
            "MotorCutOffAt25KmH", "REQ-1",
            "The motor shall cut off at 25 km/h.",
            {"verificationMethod": "test", "successCriterion": "EN 15194"}))
        after = overview_mod.snapshot(requirement(
            "MotorCutOffAt45KmH", "REQ-1",
            "The motor shall cut off at 45 km/h."))
        py = overview_mod.diff(before, after)
        got = run_js(
            self.PURE_JS,
            "diffSnapshots(%s, %s)" % (json.dumps(before), json.dumps(after)),
        )
        self.assertEqual(got, py)
        # an older baseline, keyed by the qualified name and without fields
        legacy = {entry[4]["qualified"]: entry[:4] for entry in before.values()}
        same = overview_mod.diff(legacy, before)
        got = run_js(
            self.PURE_JS,
            "diffSnapshots(%s, %s)" % (json.dumps(legacy), json.dumps(before)),
        )
        self.assertEqual(same, {"added": [], "removed": [], "changed": []})
        self.assertEqual(got, same)

    def test_a_change_shows_its_detail_lines(self):
        """Spec 0099: the What changed list prints the field lines."""
        code = viewer_js("function snapshotFacts(entry)", "function setBaseline")
        before = {
            "REQ-1": ["MotorCutOffAt25KmH", "requirement", "aaa", [], {
                "doc": "The motor shall cut off at 25 km/h.",
                "attrs": {"verificationMethod": "test"},
                "qualified": "SystemRequirements::MotorCutOffAt25KmH",
            }],
        }
        after = {
            "REQ-1": ["MotorCutOffAt45KmH", "requirement", "bbb", [], {
                "doc": "The motor shall cut off at 45 km/h.",
                "attrs": {},
                "qualified": "SystemRequirements::MotorCutOffAt45KmH",
            }],
        }
        setup = "\n".join([
            "let overviewSince = 'visit';",
            "let overviewChangesAll = false;",
            "let overviewVisit = { prev: { at: Date.parse('2026-12-01T00:00:00Z'),"
            " snapshot: %s, status: {} } };" % json.dumps(before),
            "function agoText() { return '2 days ago'; }",
            "function overviewTiles() { return []; }",
            code,
            "document.body.insertAdjacentHTML('beforeend',"
            " '<div id=\"ovChangeBar\"></div><div id=\"ovChangeList\"></div>');",
            "renderChanges({ snapshot: %s, baselines: [], status: {} }, false,"
            " Date.parse('2026-12-12T12:00:00Z'));" % json.dumps(after),
        ])
        text = run_js(setup, "document.getElementById('ovChangeList').textContent")
        self.assertIn("MotorCutOffAt45KmH", text)
        self.assertIn("renamed MotorCutOffAt25KmH → MotorCutOffAt45KmH", text)
        self.assertIn("25 km/h", text)
        self.assertIn("45 km/h", text)
        self.assertIn("verification method removed (test)", text)
        self.assertNotIn("1 added", text)

    def test_history_rows_and_method_rows(self):
        got = run_js(self.PURE_JS, """(() => {
            const now = Date.parse("2026-12-08T12:00:00Z");
            return {
                log: historyRows({ history: [
                    { id: "3895ae4", at: "2026-12-08T10:00:00Z", via: "MCP",
                      artifacts: 12, message: "Pulled interface dimensions" },
                    { id: "79d8ae4", at: "2026-12-05T12:00:00Z", via: "",
                      message: "" }] }, now),
                none: historyRows({ name: "x" }, now),
                steps: methodRows([
                    { id: "a", name: "A", status: "done", rules: { total: 1, met: 1 },
                      view: "stakeholders" },
                    { id: "b", name: "B", status: "open", rules: { total: 4, met: 1 } },
                    { id: "c", name: "C", status: "later", rules: { total: 0, met: 0 } },
                ]).map(r => [r.id, r.word, r.current, r.view]),
                fresh: methodRows([{ id: "a", name: "A", status: "next" },
                                   { id: "b", name: "B", status: "later" }])
                    .map(r => [r.word, r.current]),
                // spec 0059: every row goes to the chat; an optional one is
                // never current, even when it comes before the open one
                chat: methodRows([
                    { id: "a", name: "A", status: "done" },
                    { id: "x", name: "X", status: "optional", optional: true },
                    { id: "b", name: "B", status: "open" },
                    { id: "c", name: "C", status: "later" },
                ]).map(r => [r.id, r.label, r.say, r.current, r.optional, r.word]),
                empty: methodRows(null),
            };
        })()""")
        self.assertEqual(got["log"], [
            {"id": "3895ae4", "message": "Pulled interface dimensions",
             "meta": "MCP · 12 artifacts · 2 hours ago"},
            {"id": "79d8ae4", "message": "Synchronized", "meta": "3 days ago"}])
        self.assertEqual(got["none"], [])
        self.assertEqual(got["steps"], [
            ["a", "Done", False, "stakeholders"],
            ["b", "In progress · 1 of 4 exit rules met", True, ""],
            ["c", "Not started", False, ""]])
        self.assertEqual(got["fresh"], [["Next", True], ["Not started", False]])
        self.assertEqual(got["chat"], [
            ["a", "Review in Chat", "Let's review A.", False, False, "Done"],
            ["x", "Start in Chat", "Let's start X.", False, True, "Optional"],
            ["b", "Continue in Chat", "Let's continue B.", True, False, "In progress"],
            ["c", "Start in Chat", "Let's start C.", False, False, "Not started"]])
        self.assertEqual(got["empty"], [])

    def test_sections_render_for_a_new_project(self):
        with ServerFixture() as srv:
            dom = dump_dom(srv.url)
        page = dom.split('id="overview"')[1].split('<div id="legend"')[0]
        # the method: nothing started, so the first activity is next
        self.assertRegex(page, r'<section id="ovMethod">')
        # every activity, then the free chat (spec 0059)
        self.assertEqual(page.count('class="ov-step '), len(_ACTIVITIES) + 1)
        self.assertRegex(page, r'<div class="ov-step next" data-activity="%s">'
                         % _ACTIVITIES[0].id)
        core = [a for a in _ACTIVITIES if not a.optional]
        self.assertIn("0 of %d activities done." % len(core), page)
        self.assertEqual(page.count('id="ovContinueBtn"'), 1)
        self.assertRegex(page, r'id="ovContinueBtn"[^>]*>Start in Chat<')
        self.assertEqual(page.count(">Start in Chat</button>"), len(_ACTIVITIES))
        self.assertIn('<div class="ov-step-group">Optional additions</div>', page)
        self.assertRegex(page, r'<div class="ov-step optional" data-activity='
                               r'"benchmark-competitive-products">')
        self.assertLess(page.index("Optional additions"), page.index('id="ovFreeChat"'))
        self.assertIn(">Just chat</span>", page)
        self.assertIn('id="ovFreeChatBtn"', page)
        # what changed: this browser has not been here before
        self.assertIn("This is the first visit from this browser.", page)
        self.assertRegex(page, r'<select class="ov-select" id="ovSince"[^>]*>'
                               r'<option value="visit">Since my last visit</option>'
                               r'</select>')
        self.assertIn('id="ovBaselineBtn"', page)
        # with no baseline the deck is a status report
        self.assertRegex(page, r'<a class="ov-act" id="ovReportBtn" '
                               r'href="/api/overview/report.pptx" download=""[^>]*>'
                               r'Status report \(PowerPoint\)</a>')

    def test_baseline_and_history_show_on_the_page(self):
        with ServerFixture() as srv:
            made = json.loads(srv.post("/api/overview",
                                       {"op": "baseline", "name": "Kickoff"}))
            baseline_id = made["baselines"][0]["id"]
            srv.post("/api/overview",
                     {"op": "connect", "connection": {"name": "Housing"}})
            for at, message in (("2026-11-25T14:00:00Z", "Exported the envelope"),
                                ("2026-12-02T10:00:00Z", "Pulled <dims>")):
                srv.post("/api/overview", {
                    "op": "sync", "id": "housing", "via": "MCP", "artifacts": 2,
                    "message": message, "at": at})
            dom = dump_dom(srv.url)
        page = dom.split('id="overview"')[1].split('<div id="legend"')[0]
        self.assertRegex(page, r'<option value="%s">Since Kickoff \(\d{4}-\d\d-\d\d\)'
                               r'</option>' % baseline_id)
        self.assertRegex(page, r'href="/api/overview/report\.pptx\?since=%s" '
                               r'download=""[^>]*>Progress report \(PowerPoint\)</a>'
                         % baseline_id)
        card = page.split('data-connection="housing"')[1].split('id="ovAddConnBtn"')[0]
        self.assertIn('<details class="ov-log"><summary>History · 2 reports</summary>',
                      card)
        log = re.findall(r'<li><code>([0-9a-f]{7})</code>'
                         r'<span class="ov-msg">(.*?)</span>', card)
        self.assertEqual([m for _id, m in log],
                         ["Pulled &lt;dims&gt;", "Exported the envelope"])


# ----------------------------------------------------------------------
# Hosted (cloud) mode
# ----------------------------------------------------------------------

TRACE_SAMPLE = """
package Stakeholders {
    abstract part def Stakeholder;
    part def Surgeon :> Stakeholder;
    part def Nurse :> Stakeholder;
    part def Pump;
}
package StakeholderNeeds {
    private import Stakeholders::*;
    requirement def StakeholderNeed;
    requirement <'NEED-2'> QuickStop : StakeholderNeed {
        stakeholder nurse : Nurse;
    }
    requirement <'NEED-1'> SetTemperature : StakeholderNeed {
        stakeholder surgeon : Surgeon;
    }
}
package SystemRequirements {
    private import StakeholderNeeds::*;
    requirement def SystemRequirement;
    requirement <'REQ-1'> StoreTemperature : SystemRequirement;
    requirement <'REQ-2'> StopOnCommand : SystemRequirement;
    #derivation connection {
        end #original ::> SetTemperature;
        end #derive ::> StoreTemperature;
    }
    #derivation connection {
        end #original ::> QuickStop;
        end #derive ::> StopOnCommand;
    }
}
package Architecture {
    private import SystemRequirements::*;
    part def Controller {
        satisfy StoreTemperature;
    }
    part def Housing;
}
package Verification {
    private import SystemRequirements::*;
    verification def StopTest {
        objective {
            verify requirement StopOnCommand;
        }
    }
}
"""


class TraceabilityTests(unittest.TestCase):
    """The Traceability view (spec 0040): the explorer works out its
    members from the model, in five columns, each time it is read."""

    def model(self, text=TRACE_SAMPLE):
        return parse_models([text])

    def test_members_fall_in_five_columns(self):
        from system_explorer import traceability
        cols = traceability.columns(self.model())
        self.assertEqual(cols["stakeholders"],
                         ["Stakeholders::Surgeon", "Stakeholders::Nurse"])
        # needs follow the stakeholder they name, not the file order
        self.assertEqual(cols["needs"], ["StakeholderNeeds::SetTemperature",
                                         "StakeholderNeeds::QuickStop"])
        self.assertEqual(cols["requirements"],
                         ["SystemRequirements::StoreTemperature",
                          "SystemRequirements::StopOnCommand"])
        # only what satisfies a requirement (spec 0062)
        self.assertEqual(cols["elements"], ["Architecture::Controller"])
        self.assertEqual(cols["verification"], ["Verification::StopTest"])
        everything = [i for c in cols.values() for i in c]
        # categories, the system, the requirement types, and a logical
        # component that satisfies nothing are left out
        for left_out in ("Stakeholders::Stakeholder", "Stakeholders::Pump",
                         "StakeholderNeeds::StakeholderNeed",
                         "SystemRequirements::SystemRequirement",
                         "Architecture::Housing"):
            self.assertNotIn(left_out, everything)

    def test_logical_components_are_left_out(self):
        """Spec 0062: a chunk of the Architecture package is not traced,
        even when a saved view still lists it, unless it satisfies a
        requirement."""
        from system_explorer import traceability
        text = TRACE_SAMPLE.replace(
            "    part def Housing;\n",
            "    part def Housing;\n"
            "    part def PumpArchitecture {\n"
            "        part controller : Controller;\n"
            "        part housing : Housing;\n"
            "    }\n",
        )
        model = self.model(text)
        ids = {n["id"] for n in model["nodes"]}
        self.assertIn("Architecture::Housing", ids)
        self.assertIn("Architecture::PumpArchitecture", ids)
        self.assertEqual(traceability.columns(model)["elements"],
                         ["Architecture::Controller"])
        saved = traceability.new_view()
        saved["elements"] = ["Architecture::Controller", "Architecture::Housing",
                             "Architecture::PumpArchitecture",
                             "Stakeholders::Pump"]
        saved["nodes"] = {"Architecture::Housing": {"x": 1300, "y": 190},
                          "Architecture::Controller": {"x": 1300, "y": 40}}
        view = traceability.compute(model, saved)
        for chunk in ("Architecture::Housing", "Architecture::PumpArchitecture"):
            self.assertNotIn(chunk, view["elements"])
            self.assertNotIn(chunk, view["nodes"])
        # the chunk that satisfies a requirement keeps its place
        self.assertEqual(view["nodes"]["Architecture::Controller"],
                         {"x": 1300, "y": 40})
        # other extras added with Show related stay
        self.assertIn("Stakeholders::Pump", view["elements"])
        # without the satisfy relation no chunk is left on the trace
        bare = self.model(text.replace("        satisfy StoreTemperature;\n", ""))
        self.assertEqual(traceability.columns(bare)["elements"], [])
        self.assertNotIn("Architecture::Controller",
                         traceability.compute(bare, saved)["elements"])

    def test_internal_stakeholders_are_left_out(self):
        """Spec 0058: a team role and a need only it states are not traced,
        even when a saved view still lists them."""
        from system_explorer import traceability
        text = TRACE_SAMPLE.replace(
            "    part def Pump;\n",
            "    part def Pump;\n"
            "    abstract part def InternalStakeholder :> Stakeholder;\n"
            "    part def ProductManager :> InternalStakeholder;\n",
        ).replace(
            "package SystemRequirements {",
            "package TeamNeeds {\n"
            "    private import Stakeholders::*;\n"
            "    private import StakeholderNeeds::*;\n"
            "    requirement <'NEED-3'> EasyRoadmap : StakeholderNeed {\n"
            "        stakeholder pm : ProductManager;\n"
            "    }\n"
            "}\n"
            "package SystemRequirements {",
        )
        model = self.model(text)
        ids = {n["id"] for n in model["nodes"]}
        self.assertIn("Stakeholders::ProductManager", ids)
        self.assertIn("TeamNeeds::EasyRoadmap", ids)
        cols = traceability.columns(model)
        everything = [i for c in cols.values() for i in c]
        self.assertNotIn("Stakeholders::ProductManager", everything)
        self.assertNotIn("TeamNeeds::EasyRoadmap", everything)
        self.assertEqual(cols["stakeholders"],
                         ["Stakeholders::Surgeon", "Stakeholders::Nurse"])
        saved = traceability.new_view()
        saved["elements"] = ["Stakeholders::ProductManager",
                             "TeamNeeds::EasyRoadmap", "Stakeholders::Pump"]
        view = traceability.compute(model, saved)
        self.assertNotIn("Stakeholders::ProductManager", view["elements"])
        self.assertNotIn("TeamNeeds::EasyRoadmap", view["elements"])
        # other extras added with Show related stay
        self.assertIn("Stakeholders::Pump", view["elements"])

    def test_saved_positions_are_kept_and_new_members_appended(self):
        from system_explorer import traceability
        saved = traceability.new_view()
        saved["nodes"] = {"Stakeholders::Surgeon": {"x": 7, "y": 500}}
        view = traceability.compute(self.model(), saved)
        nodes = view["nodes"]
        self.assertEqual(nodes["Stakeholders::Surgeon"], {"x": 7, "y": 500})
        # the new stakeholder goes below the saved one, in the first column
        self.assertEqual(nodes["Stakeholders::Nurse"],
                         {"x": traceability.LEFT, "y": 500 + traceability.ROW})
        xs = [nodes[i]["x"] for i in ("StakeholderNeeds::SetTemperature",
                                      "SystemRequirements::StopOnCommand",
                                      "Architecture::Controller",
                                      "Verification::StopTest")]
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len(set(xs)), 4)

    def test_vanished_members_leave_and_show_related_extras_stay(self):
        from system_explorer import traceability
        saved = traceability.new_view()
        saved["elements"] = ["Stakeholders::Pump", "Gone::Thing"]
        saved["nodes"] = {"Stakeholders::Pump": {"x": 1, "y": 2},
                          "Gone::Thing": {"x": 3, "y": 4}}
        view = traceability.compute(self.model(), saved)
        self.assertIn("Stakeholders::Pump", view["elements"])
        self.assertEqual(view["nodes"]["Stakeholders::Pump"], {"x": 1, "y": 2})
        self.assertNotIn("Gone::Thing", view["elements"])
        self.assertNotIn("Gone::Thing", view["nodes"])

    def test_get_view_computes_members_from_the_model(self):
        with ServerFixture(text=TRACE_SAMPLE, views={}) as srv:
            created = json.loads(srv.post(
                "/api/views", {"name": "Traceability", "kind": "traceability"}))
            self.assertEqual(created["id"], "traceability")
            self.assertEqual(created["kind"], "traceability")
            stored = json.loads((srv.views_dir / "traceability.json")
                                .read_text(encoding="utf-8"))
            self.assertEqual(stored["elements"], [])
            view = json.loads(srv.get("/api/views/traceability"))
            self.assertEqual(len(view["elements"]), 8)
            self.assertIn("Verification::StopTest", view["elements"])
            self.assertNotIn("Architecture::Housing", view["elements"])
            listed = json.loads(srv.get("/api/views"))
            self.assertEqual(listed[0]["elementCount"], 8)
            # a new element in the model joins on the next read
            srv.model_path.write_text(TRACE_SAMPLE.replace(
                "part def Housing;",
                "part def Housing;\n"
                "    part def Heater {\n        satisfy StopOnCommand;\n    }"),
                encoding="utf-8")
            view = json.loads(srv.get("/api/views/traceability"))
            self.assertIn("Architecture::Heater", view["elements"])
            self.assertNotIn("Architecture::Housing", view["elements"])

    def test_publish_writes_the_computed_members(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "model"
            (folder / "views").mkdir(parents=True)
            (folder / "model.sysml").write_text(TRACE_SAMPLE, encoding="utf-8")
            from system_explorer import traceability
            (folder / "views" / "traceability.json").write_text(
                json.dumps(traceability.new_view()), encoding="utf-8")
            out = Path(d) / "site"
            publish_site(folder, out)
            views = json.loads((out / "views.json").read_text(encoding="utf-8"))
        trace = [v for v in views["views"] if v["id"] == "traceability"][0]
        self.assertEqual(len(trace["elements"]), 8)
        self.assertNotIn("Architecture::Housing", trace["elements"])
        self.assertEqual(set(trace["nodes"]), set(trace["elements"]))

    def test_example_has_traceability_not_default(self):
        example = Path(__file__).resolve().parents[1] / "methodology" / "example"
        self.assertFalse((example / "views" / "default.json").exists())
        data = json.loads((example / "views" / "traceability.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(data["kind"], "traceability")
        from system_explorer import traceability
        model, _paths = app_mod.load_folder(example)
        cols = traceability.columns(model)
        for name in ("stakeholders", "needs", "requirements"):
            self.assertTrue(cols[name], name)
        # a chunk is traced when it satisfies a requirement (spec 0088);
        # one that covers none stays off (spec 0062)
        self.assertEqual(cols["elements"], [
            "Architecture::OperatorPanel", "Architecture::Controller",
            "Architecture::ThermalUnit", "Architecture::FluidPath"])
        self.assertIn("Architecture::PowerUnit",
                      {n["id"] for n in model["nodes"]})


from system_explorer import cloud as cloud_mod  # noqa: E402


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Seed", "-c", "user.email=seed@example.com",
         "-c", "commit.gpgsign=false", "-c", "core.fsmonitor=false",
         *args],
        cwd=cwd, capture_output=True, text=True, check=True,
    ).stdout


class StubAuth(cloud_mod.GitHubAuth):
    """GitHubAuth with the three GitHub calls stubbed: the OAuth code *is*
    the login, and only "mallory" isn't a collaborator."""

    def exchange_code(self, code):
        return "token-for-" + code

    def fetch_user(self, access_token):
        login = access_token[len("token-for-"):]
        return {"login": login, "name": login.title(), "id": 42}

    def is_allowed(self, login):
        return login != "mallory"


def _stub_auth():
    return StubAuth("cid", "csecret", "session-secret",
                    "https://explorer.example.com", "team/model")


class CloudSessionTests(unittest.TestCase):
    def setUp(self):
        self.auth = _stub_auth()

    def test_session_round_trip(self):
        cookie = self.auth.make_session({"login": "alice", "name": "Alice",
                                         "id": 7})
        user = self.auth.session_user(f"{cloud_mod.SESSION_COOKIE}={cookie}")
        self.assertEqual(user["login"], "alice")
        self.assertEqual(user["id"], 7)

    def test_tampered_session_is_rejected(self):
        cookie = self.auth.make_session({"login": "alice"})
        body, mac = cookie.rsplit(".", 1)
        forged = self.auth.sign({"login": "mallory", "exp": 2**40})
        self.assertIsNone(self.auth.verify(forged.split(".")[0] + "." + mac))
        self.assertIsNone(self.auth.verify(body + "." + "0" * len(mac)))

    def test_session_signed_with_another_secret_is_rejected(self):
        other = cloud_mod.GitHubAuth("c", "s", "other-secret",
                                     "https://x", "team/model")
        cookie = other.make_session({"login": "alice"})
        self.assertIsNone(self.auth.verify(cookie))

    def test_expired_session_is_rejected(self):
        cookie = self.auth.sign({"login": "alice", "exp": 1})
        self.assertIsNone(self.auth.verify(cookie))

    def test_no_or_garbage_cookie_means_signed_out(self):
        self.assertIsNone(self.auth.session_user(None))
        self.assertIsNone(self.auth.session_user("other=1"))
        self.assertIsNone(self.auth.session_user(
            f"{cloud_mod.SESSION_COOKIE}=not-a-session"))

    def test_https_public_url_makes_cookies_secure(self):
        self.assertIn("Secure", self.auth._cookie("a", "b", 1))
        local = cloud_mod.GitHubAuth("c", "s", "k", "http://localhost:8080",
                                     "team/model")
        self.assertNotIn("Secure", local._cookie("a", "b", 1))

    def test_unlock_is_part_of_the_signed_session(self):
        user = {"login": "alice", "name": "Alice", "id": 7,
                "exp": int(time.time()) + 3600}
        cookie = self.auth.session_with_unlock(user, "ward")
        got = self.auth.verify(cookie)
        self.assertEqual(got["login"], "alice")
        self.assertIs(got["unlocked"]["ward"], True)
        self.assertNotIn("pump", got["unlocked"])
        self.assertNotIn("password", json.dumps(got))
        self.assertNotIn("dummy", json.dumps(got))
        again = self.auth.session_with_unlock(got, "pump")
        both = self.auth.verify(again)
        self.assertIs(both["unlocked"]["ward"], True)
        self.assertIs(both["unlocked"]["pump"], True)
        body, mac = cookie.rsplit(".", 1)
        import base64
        payload = json.loads(base64.urlsafe_b64decode(body.encode()))
        payload["login"] = "mallory"
        forged = base64.urlsafe_b64encode(
            json.dumps(payload, separators=(",", ":")).encode()
        ).decode().rstrip("=")
        # The signer does not strip padding; either form must fail the MAC.
        self.assertIsNone(self.auth.verify(forged + "." + mac))
        self.assertIsNone(self.auth.verify(body + "." + "ab" * 32))

    def test_guest_name_is_cleaned(self):
        clean = cloud_mod.clean_guest_name
        self.assertEqual(clean("  Anna\n <x>  Kowalska\t"), "Anna x Kowalska")
        self.assertEqual(clean('Bo "B" <bo@x>'), "Bo B bo@x")
        self.assertEqual(clean(" \r\n<> "), "")
        self.assertEqual(clean(None), "")
        self.assertEqual(len(clean("a" * 200)), cloud_mod.GUEST_NAME_MAX)
        self.assertEqual(cloud_mod.guest_login("Anna  Kowalska"),
                         "guest:anna-kowalska")

    def test_unlock_keeps_a_guest_session_a_guest(self):
        user = self.auth.verify(self.auth.make_guest_session("Anna"))
        self.assertEqual((user["login"], user["name"], user["guest"]),
                         ("guest:anna", "Anna", True))
        unlocked = self.auth.verify(
            self.auth.session_with_unlock(user, "pump"))
        self.assertIs(unlocked["guest"], True)
        self.assertIs(unlocked["unlocked"]["pump"], True)
        github = self.auth.verify(self.auth.session_with_unlock(
            {"login": "alice", "exp": int(time.time()) + 60}, "pump"))
        self.assertNotIn("guest", github)

    def test_allowed_users_list_overrides_collaborator_check(self):
        auth = cloud_mod.GitHubAuth("c", "s", "k", "https://x", "team/model",
                                    allowed_users=["Alice", " bob ", ""])
        self.assertTrue(auth.is_allowed("alice"))
        self.assertTrue(auth.is_allowed("BOB"))
        self.assertFalse(auth.is_allowed("carol"))


class CloudFixture:
    """A bare git repo standing in for GitHub, with a model folder pushed
    to it, and the hosted server serving a fresh clone of it."""

    def __init__(self, auth="stub"):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        self.bare = root / "remote.git"
        _git(root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        self.seed = root / "seed"
        _git(root, "clone", "-q", str(self.bare), str(self.seed))
        model_dir = self.seed / "model"
        (model_dir / "views").mkdir(parents=True)
        (model_dir / "model.sysml").write_text(SAMPLE, encoding="utf-8")
        (model_dir / "views" / "default.json").write_text(json.dumps(
            {"name": "Default", "elements": [], "nodes": {},
             "hiddenEdges": [], "view": None, "options": {}}), encoding="utf-8")
        (model_dir / "spec.txt").write_text("spec", encoding="utf-8")
        (root / "secret.txt").write_text("outside the repo", encoding="utf-8")
        _git(self.seed, "add", "-A")
        _git(self.seed, "commit", "-q", "-m", "seed")
        _git(self.seed, "push", "-q", "origin", "HEAD:main")

        self.work = root / "work"
        self.sync = cloud_mod.GitSync(str(self.bare), self.work, "main",
                                      pull_interval=0, async_push=False)
        self.sync.clone_or_update()
        self.folder = self.work / "model"
        self.auth = _stub_auth() if auth == "stub" else auth
        ctx = cloud_mod.CloudContext(self.sync, self.auth, self.work)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.folder, self.folder / "layout.json", ctx))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def session(self, login="alice"):
        cookie = self.auth.make_session({"login": login, "name": "Alice",
                                         "id": 42})
        return f"{cloud_mod.SESSION_COOKIE}={cookie}"

    def request(self, method, path, body=None, cookie=None, form=None,
                headers=None):
        """No redirect following, so 302s can be asserted. `form` posts
        url-encoded fields instead of a JSON body."""
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = dict(headers or {})
        if cookie:
            headers["Cookie"] = cookie
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, path, body=data, headers=headers)
        r = conn.getresponse()
        result = (r.status, r.headers, r.read().decode("utf-8", "replace"))
        conn.close()
        return result

    def remote_log(self):
        return _git(self.bare, "log", "--format=%an <%ae>|%s", "main")

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        try:
            self.dir.cleanup()
        except OSError:
            pass  # Windows: git may still hold a handle for a moment


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class CloudServerTests(unittest.TestCase):
    def setUp(self):
        self.fx = CloudFixture()
        self.alice = self.fx.session("alice")

    def tearDown(self):
        self.fx.close()

    def test_healthz_needs_no_sign_in(self):
        status, _, body = self.fx.request("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"ok": True})

    def test_page_redirects_to_sign_in(self):
        status, headers, _ = self.fx.request("GET", "/")
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/auth/login")

    def test_api_without_session_is_401(self):
        for method, path in [("GET", "/api/model"), ("GET", "/api/views"),
                             ("PUT", "/api/views/default"),
                             ("DELETE", "/api/views/default"),
                             ("POST", "/api/layout")]:
            status, _, _ = self.fx.request(
                method, path, body={} if method in ("PUT", "POST") else None)
            self.assertEqual(status, 401, (method, path))
        # and nothing was written or committed
        self.assertTrue((self.fx.folder / "views" / "default.json").exists())
        self.assertEqual(self.fx.remote_log().count("\n"), 1)

    def test_signed_in_user_gets_viewer_and_model(self):
        status, _, page = self.fx.request("GET", "/", cookie=self.alice)
        self.assertEqual(status, 200)
        self.assertIn("<svg", page)
        status, _, body = self.fx.request("GET", "/api/model", cookie=self.alice)
        self.assertEqual(status, 200)
        self.assertIn("Motor", [n["name"] for n in json.loads(body)["nodes"]])

    def test_saving_a_view_commits_and_pushes_as_the_user(self):
        view = {"name": "Default", "elements": ["TestPkg::Motor"], "nodes": {},
                "hiddenEdges": [], "view": None, "options": {}}
        status, _, _ = self.fx.request("PUT", "/api/views/default", view,
                                       cookie=self.alice)
        self.assertEqual(status, 200)
        log = self.fx.remote_log().splitlines()
        self.assertEqual(
            log[0], "Alice <42+alice@users.noreply.github.com>|"
                    "Update view 'Default'")
        pushed = _git(self.fx.bare, "show", "main:model/views/default.json")
        self.assertEqual(json.loads(pushed)["elements"], ["TestPkg::Motor"])

    def test_create_delete_and_layout_are_commits_too(self):
        _, _, body = self.fx.request("POST", "/api/views", {"name": "Power"},
                                     cookie=self.alice)
        self.assertEqual(json.loads(body)["id"], "power")
        self.fx.request("POST", "/api/layout", {"docs": {}}, cookie=self.alice)
        self.fx.request("DELETE", "/api/views/power", cookie=self.alice)
        subjects = [line.split("|", 1)[1]
                    for line in self.fx.remote_log().splitlines()]
        self.assertEqual(subjects[:3], ["Delete view 'power'",
                                        "Update explorer layout",
                                        "Create view 'Power'"])

    def test_saving_unchanged_content_makes_no_commit(self):
        _, _, body = self.fx.request("GET", "/api/views/default",
                                     cookie=self.alice)
        before = self.fx.remote_log()
        # same content, same formatting the server writes
        self.fx.request("PUT", "/api/views/default", json.loads(body),
                        cookie=self.alice)
        self.fx.request("PUT", "/api/views/default", json.loads(body),
                        cookie=self.alice)
        self.assertLessEqual(self.fx.remote_log().count("\n"),
                             before.count("\n") + 1)

    def test_reads_pick_up_teammates_pushes(self):
        (self.fx.seed / "model" / "views" / "theirs.json").write_text(
            json.dumps({"name": "Theirs", "elements": []}), encoding="utf-8")
        _git(self.fx.seed, "add", "-A")
        _git(self.fx.seed, "commit", "-q", "-m", "teammate view")
        _git(self.fx.seed, "push", "-q", "origin", "HEAD:main")
        _, _, body = self.fx.request("GET", "/api/views", cookie=self.alice)
        self.assertIn("theirs", [v["id"] for v in json.loads(body)])

    def test_push_after_teammate_push_rebases(self):
        (self.fx.seed / "model" / "other.txt").write_text("x", encoding="utf-8")
        _git(self.fx.seed, "add", "-A")
        _git(self.fx.seed, "commit", "-q", "-m", "teammate change")
        _git(self.fx.seed, "push", "-q", "origin", "HEAD:main")
        self.fx.sync.pull_interval = 3600  # the save must not pull first
        self.fx.sync._last_pull = __import__("time").monotonic()
        status, _, _ = self.fx.request(
            "POST", "/api/views", {"name": "Mine"}, cookie=self.alice)
        self.assertEqual(status, 200)
        subjects = [line.split("|", 1)[1]
                    for line in self.fx.remote_log().splitlines()]
        self.assertEqual(subjects[:2], ["Create view 'Mine'", "teammate change"])

    def test_doc_links_cannot_leave_the_checkout(self):
        status, _, body = self.fx.request("GET", "/api/doc?path=spec.txt",
                                          cookie=self.alice)
        self.assertEqual((status, body), (200, "spec"))
        outside = Path(self.fx.dir.name) / "secret.txt"
        for target in ["../../secret.txt", str(outside)]:
            status, _, _ = self.fx.request(
                "GET", "/api/doc?path=" + urllib.parse.quote(target),
                cookie=self.alice)
            self.assertEqual(status, 404, target)

    def test_login_redirects_to_github_with_state_cookie(self):
        status, headers, _ = self.fx.request("GET", "/auth/github")
        self.assertEqual(status, 302)
        self.assertTrue(headers["Location"].startswith(
            "https://github.com/login/oauth/authorize?"))
        self.assertIn("redirect_uri=https%3A%2F%2Fexplorer.example.com"
                      "%2Fauth%2Fcallback", headers["Location"])
        self.assertIn(cloud_mod.STATE_COOKIE + "=", headers["Set-Cookie"])

    def test_callback_signs_in_a_collaborator(self):
        cookie = f"{cloud_mod.STATE_COOKIE}=abc"
        status, headers, _ = self.fx.request(
            "GET", "/auth/callback?code=bob&state=abc", cookie=cookie)
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/")
        session = [c for c in headers.get_all("Set-Cookie")
                   if c.startswith(cloud_mod.SESSION_COOKIE + "=")][0]
        value = session.split(";")[0]
        _, _, me = self.fx.request("GET", "/auth/me", cookie=value)
        self.assertEqual(json.loads(me)["login"], "bob")

    def test_callback_rejects_state_mismatch(self):
        status, _, _ = self.fx.request(
            "GET", "/auth/callback?code=bob&state=abc",
            cookie=f"{cloud_mod.STATE_COOKIE}=xyz")
        self.assertEqual(status, 400)

    def test_callback_rejects_non_collaborator(self):
        status, headers, body = self.fx.request(
            "GET", "/auth/callback?code=mallory&state=abc",
            cookie=f"{cloud_mod.STATE_COOKIE}=abc")
        self.assertEqual(status, 403)
        self.assertIn("mallory", body)
        self.assertIsNone(headers["Set-Cookie"])

    def test_logout_clears_the_session(self):
        status, headers, _ = self.fx.request("GET", "/auth/logout",
                                             cookie=self.alice)
        self.assertEqual(status, 302)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])

    def test_sign_in_returns_to_the_deep_link(self):
        status, headers, _ = self.fx.request(
            "GET", "/?view=default&project=model&next=https://evil.example")
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/auth/login")
        nxt = [c for c in headers.get_all("Set-Cookie")
               if c.startswith(cloud_mod.NEXT_COOKIE + "=")]
        self.assertEqual(len(nxt), 1)
        raw = urllib.parse.unquote(_cookie_pair(nxt[0]).split("=", 1)[1])
        self.assertEqual(raw, "/?project=model&view=default")
        self.assertNotIn("evil", raw)
        status, headers, _ = self.fx.request(
            "GET", "/auth/callback?code=bob&state=abc",
            cookie="%s=abc; %s" % (cloud_mod.STATE_COOKIE, _cookie_pair(nxt[0])))
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/?project=model&view=default")
        cleared = [c for c in headers.get_all("Set-Cookie")
                   if c.startswith(cloud_mod.NEXT_COOKIE + "=")]
        self.assertTrue(any("Max-Age=0" in c for c in cleared))

    def test_sign_in_drops_an_off_site_return(self):
        status, headers, _ = self.fx.request(
            "GET", "/?project=https://evil.example/phish")
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/auth/login")
        cookies = headers.get_all("Set-Cookie") or []
        self.assertFalse(any(
            c.startswith(cloud_mod.NEXT_COOKIE + "=") for c in cookies))
        status, headers, _ = self.fx.request(
            "GET", "/auth/callback?code=bob&state=abc",
            cookie="%s=abc; %s=https%%3A%%2F%%2Fevil.example%%2Fphish" % (
                cloud_mod.STATE_COOKIE, cloud_mod.NEXT_COOKIE))
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/")


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class CloudGuestTests(unittest.TestCase):
    """Spec 0054: sign in as a guest with a name; commits carry it."""

    def setUp(self):
        self.fx = CloudFixture()

    def tearDown(self):
        self.fx.close()

    def _cookie(self, headers, name):
        found = [c for c in headers.get_all("Set-Cookie") or []
                 if c.startswith(name + "=")]
        return _cookie_pair(found[0]) if found else None

    def test_login_page_offers_guest_and_github(self):
        status, _, page = self.fx.request("GET", "/auth/login")
        self.assertEqual(status, 200)
        self.assertIn('action="/auth/guest"', page)
        self.assertIn("Continue as guest", page)
        self.assertIn('href="/auth/github"', page)
        # signed out, the explorer still sends people to this page
        _, headers, _ = self.fx.request("GET", "/")
        self.assertEqual(headers["Location"], "/auth/login")

    def test_guest_signs_in_and_commits_under_the_name(self):
        status, headers, _ = self.fx.request(
            "POST", "/auth/guest", form={"name": "  Anna <x> Kowalska "},
            headers={"Origin": "https://explorer.example.com"})
        self.assertEqual(status, 302)
        self.assertEqual(headers["Location"], "/")
        session = self._cookie(headers, cloud_mod.SESSION_COOKIE)
        remembered = self._cookie(headers, cloud_mod.GUEST_NAME_COOKIE)
        self.assertIsNotNone(session)
        _, _, me = self.fx.request("GET", "/auth/me", cookie=session)
        self.assertEqual(json.loads(me), {"login": "guest:anna-x-kowalska",
                                          "name": "Anna x Kowalska",
                                          "guest": True})
        status, _, _ = self.fx.request("POST", "/api/views",
                                       {"name": "Guest view"}, cookie=session)
        self.assertEqual(status, 200)
        self.assertEqual(
            self.fx.remote_log().splitlines()[0],
            f"Anna x Kowalska (guest) <{cloud_mod.GUEST_EMAIL}>|"
            "Create view 'Guest view'")
        # next time the form is filled in with that name
        _, _, page = self.fx.request("GET", "/auth/login", cookie=remembered)
        self.assertIn('value="Anna x Kowalska"', page)

    def test_guest_without_a_name_is_refused(self):
        for form in ({"name": " \n<> "}, {}):
            status, headers, page = self.fx.request("POST", "/auth/guest",
                                                    form=form)
            self.assertEqual(status, 400, form)
            self.assertIn("Enter your name", page)
            self.assertIsNone(self._cookie(headers, cloud_mod.SESSION_COOKIE))
        status, _, _ = self.fx.request("GET", "/auth/guest")
        self.assertEqual(status, 405)

    def test_guest_form_from_another_site_is_refused(self):
        status, headers, _ = self.fx.request(
            "POST", "/auth/guest", form={"name": "Mallory"},
            headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        self.assertIsNone(self._cookie(headers, cloud_mod.SESSION_COOKIE))

    def test_guest_sign_in_can_be_turned_off(self):
        self.fx.auth.guests = False
        status, headers, _ = self.fx.request("GET", "/auth/login")
        self.assertEqual(status, 302)
        self.assertTrue(headers["Location"].startswith(
            "https://github.com/login/oauth/authorize?"))
        status, headers, _ = self.fx.request("POST", "/auth/guest",
                                             form={"name": "Anna"})
        self.assertEqual(status, 404)
        self.assertIsNone(self._cookie(headers, cloud_mod.SESSION_COOKIE))


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class CloudAnonymousTests(unittest.TestCase):
    def test_anonymous_mode_serves_without_sign_in_and_commits_as_bot(self):
        fx = CloudFixture(auth=None)
        try:
            status, _, _ = fx.request("GET", "/api/model")
            self.assertEqual(status, 200)
            fx.request("POST", "/api/views", {"name": "Anon"})
            self.assertTrue(fx.remote_log().startswith(
                f"{cloud_mod.BOT_NAME} <{cloud_mod.BOT_EMAIL}>|Create view"))
        finally:
            fx.close()


class PublishTests(unittest.TestCase):
    """--publish writes a static view-only site from prepared Views."""

    def write_model(self, folder):
        (folder / "model.sysml").write_text(SAMPLE, encoding="utf-8")
        notes = folder / "notes"
        notes.mkdir()
        (notes / "fast.txt").write_text("requirement note\n", encoding="utf-8")
        outside = folder.parent / "outside.txt"
        outside.write_text("nope\n", encoding="utf-8")
        (folder / "layout.json").write_text(json.dumps({
            "docs": {
                "TestPkg::Motor": "https://example.com/motor",
                "TestPkg::Reqs::Fast": "notes/fast.txt",
                "TestPkg::Wheel": "../outside.txt",
                "TestPkg::Chassis": "notes/missing.txt",
            },
        }), encoding="utf-8")
        views = folder / "views"
        views.mkdir()
        (views / "context.json").write_text(json.dumps({
            "name": "Context",
            "description": "The system and its requirement.",
            "elements": ["TestPkg::Motor", "TestPkg::Reqs::Fast"],
            "nodes": {
                "TestPkg::Motor": {"x": 40, "y": 80},
                "TestPkg::Reqs::Fast": {"x": 280, "y": 80},
            },
            "hiddenEdges": [],
        }), encoding="utf-8")
        (views / "flow.json").write_text(json.dumps({
            "name": "Flow", "kind": "activity", "elements": [], "nodes": {},
        }), encoding="utf-8")
        (views / "arch.json").write_text(json.dumps({
            "name": "Architecture",
            "elements": ["TestPkg::Robot", "TestPkg::robot1"],
            "nodes": {
                "TestPkg::Robot": {"x": -30, "y": -10},
                "TestPkg::robot1": {"x": 300, "y": 10},
            },
        }), encoding="utf-8")
        return outside

    def test_publish_writes_views_docs_and_skips_activity(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "model"
            folder.mkdir()
            self.write_model(folder)
            out = Path(d) / "site"
            info = publish_site(folder, out)
            self.assertEqual(info["views"], 2)
            self.assertEqual(info["skippedActivity"], 1)
            self.assertEqual(info["links"]["TestPkg::Motor"],
                             "https://example.com/motor")
            self.assertEqual(info["links"]["TestPkg::Reqs::Fast"],
                             "files/notes/fast.txt")
            self.assertIn("../outside.txt", info["omitted"])
            self.assertIn("notes/missing.txt", info["omitted"])
            page = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("__VIEWER_DATA__", page)
            self.assertIn("https://example.com/motor", page)
            self.assertNotIn("mousemove", page)
            views = json.loads((out / "views.json").read_text(encoding="utf-8"))
            # the activities' order, not the alphabet: the context view
            # is made by an activity, arch is the team's own
            self.assertEqual([v["id"] for v in views["views"]],
                             ["context", "arch"])
            self.assertEqual(
                (out / "files" / "notes" / "fast.txt").read_text(encoding="utf-8"),
                "requirement note\n")
            model = json.loads((out / "model.json").read_text(encoding="utf-8"))
            self.assertEqual(model["explorerVersion"], __version__)

    def test_cli_publish_and_check_gate(self):
        env = dict(os.environ, PYTHONPATH=str(SRC))
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "model"
            folder.mkdir()
            (folder / "m.sysml").write_text(SAMPLE, encoding="utf-8")
            out = Path(d) / "site"
            proc = subprocess.run(
                [sys.executable, "-m", "system_explorer", str(folder),
                 "--publish", str(out)],
                capture_output=True, text=True, timeout=30, env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Published 0 view(s)", proc.stdout)
            self.assertTrue((out / "index.html").is_file())

            bad = Path(d) / "bad"
            bad.mkdir()
            (bad / "m.sysml").write_text(
                "package P { part def A { satisfy NOPE; } }", encoding="utf-8")
            blocked = Path(d) / "blocked"
            proc = subprocess.run(
                [sys.executable, "-m", "system_explorer", str(bad),
                 "--check", "--publish", str(blocked)],
                capture_output=True, text=True, timeout=30, env=env,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertFalse(blocked.exists())


def dump_published(url):
    out = subprocess.run(
        [EDGE, "--headless", "--disable-gpu", "--virtual-time-budget=3000",
         "--dump-dom", url],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    return out.stdout


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class PublishedViewerTests(unittest.TestCase):
    """The generated page draws a prepared View and lists satisfy links."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.folder = root / "model"
        cls.folder.mkdir()
        PublishTests().write_model(cls.folder)
        cls.out = root / "site"
        publish_site(cls.folder, cls.out)

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(cls.out), **kwargs)

            def log_message(self, fmt, *args):
                pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_home_lists_prepared_views(self):
        dom = dump_published(self.url + "/index.html")
        self.assertIn("Context", dom)
        self.assertIn("Architecture", dom)
        self.assertNotIn("Flow", dom)

    def test_sheet_covers_at_most_half_the_screen(self):
        dom = dump_published(
            self.url + "/index.html?v=context&e=TestPkg::Motor")
        self.assertIn("max-height: 50%", dom)
        self.assertIn("max-height: 50dvh", dom)
        self.assertNotIn("72vh", dom)
        self.assertIn("function touchDistance(", dom)
        self.assertIn("gesturePinch", dom)

    def test_view_opens_fitted_with_zoom_controls(self):
        dom = dump_published(self.url + "/index.html?v=context")
        self.assertIn('id="zoomIn"', dom)
        self.assertIn('id="zoomOut"', dom)
        self.assertIn('id="zoomFit"', dom)
        self.assertIn('id="diagram"', dom)
        self.assertIn('preserveAspectRatio="xMidYMid meet"', dom)
        self.assertRegex(dom, r'id="diagram"[^>]*viewBox="0 0 [\d.]+ [\d.]+"')

    def test_view_renders_saved_positions(self):
        dom = dump_published(self.url + "/index.html?v=context")
        # saved (40, 80) and (280, 80) are shifted so the top-left node
        # sits at the page margin; the 240px gap is unchanged
        self.assertIn('transform="translate(24 24)"', dom)
        self.assertIn('transform="translate(264 24)"', dom)
        self.assertIn("Motor", dom)
        self.assertIn("Fast", dom)
        self.assertIn('class="edge satisfy"', dom)

    def test_tap_lists_connected_requirements_and_doc_link(self):
        dom = dump_published(
            self.url + "/index.html?v=context&e=TestPkg::Motor")
        self.assertIn("Robot shall be fast.", dom)
        self.assertIn("https://example.com/motor", dom)
        self.assertIn(">Fast<", dom)

    def test_singleton_usage_stays_off_the_diagram(self):
        dom = dump_published(self.url + "/index.html?v=arch")
        self.assertIn('data-id="TestPkg::Robot"', dom)
        self.assertNotIn('data-id="TestPkg::robot1"', dom)
        # a position above/left of the origin is shifted onto the page
        self.assertIn('transform="translate(24 24)"', dom)
        diagram = dom.split('id="diagram"')[1].split("</svg>")[0]
        self.assertIn("drive : BigMotor", diagram)
        self.assertIn("length = 55.0", diagram)
        self.assertNotIn("«part def»", diagram)

    def test_context_view_matches_explorer_notation(self):
        dom = dump_published(self.url + "/index.html?v=context")
        diagram = dom.split('id="diagram"')[1].split("</svg>")[0]
        self.assertIn(">Motor</text>", diagram)
        self.assertIn("torque : Real", diagram)
        self.assertIn("R-1 Fast", diagram)
        self.assertNotIn("«part def»", diagram)
        self.assertNotIn("«satisfy»", diagram)
        self.assertNotIn("«requirement", diagram)
        legend = dom.split('id="legend"')[1].split('id="canvas"')[0]
        self.assertIn("satisfies requirement", legend)
        self.assertIn('class="docicon"', diagram)


class NotationProfileTests(unittest.TestCase):
    """The values NOTATION.md names, so the profile cannot drift from the pages."""

    @classmethod
    def setUpClass(cls):
        cls.explorer = VIEWER_HTML.read_text(encoding="utf-8")
        cls.published = (
            SRC / "system_explorer" / "publish_viewer.html"
        ).read_text(encoding="utf-8")

    def test_display_defaults_match_the_profile(self):
        # N1, N5, N7, N9 (spec 0033): attributes, edge labels and docs on;
        # parts, keywords and package paths off.
        block = re.search(
            r"const DISPLAY_DEFAULTS = \{([^}]+)\}", self.explorer).group(1)
        defaults = dict(re.findall(r"(\w+):\s*(true|false)", block))
        self.assertEqual(defaults, {
            "attrs": "true",
            "parts": "false",
            "keywords": "false",
            "edgeLabels": "true",
            "packages": "false",
            "docsOnNode": "true",
        })
        # The Display menu's initial check marks agree with the defaults.
        for cb, key in [("attrsCb", "attrs"), ("partsCb", "parts"),
                        ("keywordsCb", "keywords"),
                        ("edgeLabelsCb", "edgeLabels"),
                        ("packagesCb", "packages"),
                        ("docsOnNodeCb", "docsOnNode")]:
            tag = re.search(r'<input type="checkbox" id="%s"[^>]*>' % cb,
                            self.explorer).group(0)
            self.assertEqual(" checked" in tag, defaults[key] == "true", cb)

    def test_methodology_views_follow_display_defaults(self):
        # Spec 0033: the generators leave a new View's options empty so it
        # follows DISPLAY_DEFAULTS, and the example Views carry them.
        root = Path(__file__).resolve().parent.parent / "methodology"
        for name in ["context_diagram.py", "stakeholder_analysis.py",
                     "system_architecture.py", "system_requirements.py"]:
            text = (root / name).read_text(encoding="utf-8")
            self.assertIn("options = {}", text, name)
        expected = {"attrs": True, "parts": False, "keywords": False,
                    "edgeLabels": True, "packages": False,
                    "docsOnNode": True}
        for view in sorted((root / "example" / "views").glob("*.json")):
            options = json.loads(view.read_text(encoding="utf-8"))["options"]
            self.assertEqual(options, expected, view.name)

    def test_legend_wording_matches_the_profile(self):
        # N6: specialization is "kind of", typing is "is a".
        block = re.search(
            r"const LEGEND_LABELS = \{([^}]+)\}", self.explorer).group(1)
        labels = dict(re.findall(r'(\w+):\s*"([^"]*)"', block))
        self.assertEqual(labels["specialization"], "kind of")
        self.assertEqual(labels["typing"], "is a")

    def test_stakeholder_edge_is_an_undirected_keyword_line(self):
        # N13: a stakeholder parameter is not a dependency. The line is
        # solid with no arrowhead, labeled «stakeholder».
        self.assertNotIn("mOpenStake", self.explorer)
        css = re.search(r"\.edge\.stakeholder line\.wire \{([^}]*)\}",
                        self.explorer).group(1)
        self.assertNotIn("dasharray", css)
        block = re.search(
            r"const LEGEND_LABELS = \{([^}]+)\}", self.explorer).group(1)
        labels = dict(re.findall(r'(\w+):\s*"([^"]*)"', block))
        self.assertEqual(labels["stakeholder"], "«stakeholder» of requirement")
        dashed = viewer_js("function legendRow(kind)", "const color")
        self.assertNotIn("stakeholder", dashed)

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_stakeholder_edge_label_names_the_role_only_when_it_differs(self):
        fn = viewer_js("function stakeholderEdgeLabel", "function updateAllEdges")
        nodes = json.dumps([{"id": "P::Surgeon", "name": "Surgeon"}])
        got = run_js(fn, "[" + ", ".join([
            f'stakeholderEdgeLabel({{to: "P::Surgeon", label: "surgeon"}}, {nodes})',
            f'stakeholderEdgeLabel({{to: "P::Surgeon", label: "backup"}}, {nodes})',
            'stakeholderEdgeLabel({to: "P::Gone", label: ""}, null)',
        ]) + "]")
        self.assertEqual(got, ["«stakeholder»", "«stakeholder» backup", "«stakeholder»"])

    def test_usage_header_omits_type(self):
        # N3: the name line is the role name. `usageType` stays on the
        # model; it is not appended to the header.
        body = viewer_js("function buildNodeContent(d)", "function fontFor")
        start = body.index('cls: "name"')
        name_line = body[body.rindex("header.push({ text:", 0, start):start]
        self.assertIn("d.name", name_line)
        self.assertNotIn("usageType", name_line)

    def test_singleton_collapse_is_applied(self):
        # N4: the tree drops singleton part usages; the canvas drops one
        # only when its part def is also a member (suppressedSingletonUsages).
        tree = viewer_js("function filterTreeNodes", "function renderTreeElem")
        self.assertIn("singletonPartUsageIds()", tree)
        canvas = viewer_js("function buildBddNodesEdges()", "function packageTree")
        self.assertIn("suppressedSingletonUsages(vis)", canvas)

    def test_published_viewer_uses_explorer_defaults(self):
        # N1, N3, N4, N5, N6, N9 on the published page: no «kind» header,
        # role name only, singleton collapse, connector/flow labels only,
        # the same legend words, attribute and parts compartments.
        self.assertIn("function suppressedSingletonUsages(vis)", self.published)
        self.assertNotIn('"«" + n.data.kind + "»"', self.published)
        self.assertNotIn("usageType", self.published)
        self.assertIn('d.kind === "connector" || d.kind === "flow"', self.published)
        self.assertIn("d.attributes", self.published)
        self.assertIn("d.parts", self.published)
        block = re.search(
            r"const LEGEND_LABELS = \{([^}]+)\}", self.published).group(1)
        labels = dict(re.findall(r'(\w+):\s*"([^"]*)"', block))
        self.assertEqual(labels["specialization"], "kind of")
        self.assertEqual(labels["typing"], "is a")


def _load_stakeholder_tool():
    path = Path(__file__).resolve().parents[1] / "methodology" / "stakeholder_analysis.py"
    spec = importlib.util.spec_from_file_location("stakeholder_analysis", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report_section(report, heading):
    lines = report.splitlines()
    start = lines.index(heading)
    picked = [lines[start]]
    for line in lines[start + 1:]:
        if not line.startswith("  "):
            break
        picked.append(line)
    return "\n".join(picked)


class StakeholderAnalysisTests(unittest.TestCase):
    """Identify stakeholders and Define stakeholder needs: one register, two activities."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_stakeholder_tool()
        cls.root = Path(__file__).resolve().parents[1]
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"
        cls.NEEDS = cls.tool.NEEDS_ACTIVITY_ID

    def test_methodology_file_declares_steps_and_exit_rules(self):
        methodology_id, activity = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(activity["id"], "identify-stakeholders")
        self.assertEqual(activity["order"], 2)
        self.assertEqual(activity["reference"]["activity"], "CA03")
        methods = activity["methods"]
        self.assertEqual(
            [method["id"] for method in methods],
            ["guiding-questions", "classify-and-rank"],
        )
        for method in methods:
            self.assertIn("INCOSE", method["source"])
            self.assertIn("Ulrich and Eppinger", method["source"])
        # Spec 0027: the second method extends the first; it is a choice.
        self.assertEqual(methods[1]["extends"], "guiding-questions")
        self.assertNotIn("optional", methods[1])
        for method in methods:
            self.assertTrue(method["choose"])
        self.assertEqual(
            [step["id"] for step in methods[0]["steps"]],
            ["list", "who-is-missing"],
        )
        self.assertEqual(
            [question["id"] for question in methods[0]["questions"]],
            list(self.tool.QUESTION_IDS),
        )
        self.assertEqual(len(methods[0]["questions"]), 13)
        self.assertEqual(
            [item["id"] for item in activity["method"]["relations"]],
            ["affected", "influences", "supports"],
        )
        self.assertEqual(
            [item["id"] for item in activity["method"]["categories"]],
            ["customer", "internal", "regulatory"],
        )
        self.assertEqual(
            [rule["id"] for rule in activity["method"]["exit"]],
            ["has-stakeholder"],
        )
        _, needs = self.tool.load_methodology(self.methodology, self.NEEDS)
        self.assertEqual(needs["id"], "define-stakeholder-needs")
        self.assertEqual(needs["reference"]["activity"], "CA05")
        self.assertGreater(needs["order"], activity["order"])
        self.assertEqual(needs["register"], activity["register"])
        self.assertEqual(
            [rule["id"] for rule in needs["method"]["exit"]],
            ["each-has-need"],
        )
        text = self.methodology.read_text(encoding="utf-8").lower()
        self.assertNotIn("user need", text)

    def test_yaml_keeps_quoted_colons_and_drops_comments(self):
        loaded = self.tool.load_yaml(
            '# heading\n'
            'system: InfusionPump  # the device\n'
            'note: "The surgeon needs: a clear field."\n'
        )
        self.assertEqual(loaded["system"], "InfusionPump")
        self.assertEqual(loaded["note"], "The surgeon needs: a clear field.")

    def test_example_parses_without_warnings(self):
        folder = self.example
        texts = [
            (folder / name).read_text(encoding="utf-8")
            for name in ("stakeholders.sysml", "stakeholder_needs.sysml")
        ]
        model = parse_models(texts, ["stakeholders.sysml", "stakeholder_needs.sysml"])
        self.assertEqual(model["warnings"], [])
        self.assertEqual(node(model, "Surgeon")["kind"], "part def")
        self.assertTrue(node(model, "Customer")["abstract"])
        specs = {
            (e["from"].split("::")[-1], e["to"].split("::")[-1])
            for e in edges_of(model, "specialization")
        }
        self.assertIn(("Surgeon", "Customer"), specs)
        self.assertIn(("Patient", "Customer"), specs)
        self.assertIn(("SystemsEngineer", "InternalStakeholder"), specs)
        self.assertIn(("NotifiedBody", "RegulatoryStakeholder"), specs)
        self.assertIn(("Customer", "Stakeholder"), specs)
        self.assertEqual(
            node(model, "Surgeon")["attributes"],
            ["interacts : Boolean = true"],
        )
        self.assertEqual(
            node(model, "Patient")["attributes"],
            ["interacts : Boolean = true"],
        )
        self.assertEqual(
            node(model, "NotifiedBody")["attributes"],
            ["interacts : Boolean = false"],
        )
        need = node(model, "SetTargetTemperature")
        self.assertEqual(need["kind"], "requirement")
        self.assertEqual(need["shortName"], "NEED-1")
        self.assertNotIn("Stakeholder:", need["doc"])
        self.assertEqual(need["id"], "StakeholderNeeds::SetTargetTemperature")
        self.assertIn("Relation: Affected by the system.", node(model, "Surgeon")["doc"])
        patient_need = node(model, "SafeTissueTemperature")
        self.assertEqual(patient_need["shortName"], "NEED-5")
        self.assertNotIn("Stakeholder:", patient_need["doc"])
        comps = [
            (e["from"].split("::")[-1], e["to"].split("::")[-1], e["label"])
            for e in edges_of(model, "composition")
            if e["label"]
        ]
        self.assertIn(("OperationalContext", "Surgeon", "surgeon"), comps)
        self.assertIn(("OperationalContext", "Patient", "patient"), comps)
        self.assertIn(("OperationalContext", "InfusionPump", "infusionPump"), comps)

    def test_check_example_is_done_and_does_not_write(self):
        before = {
            name: (self.example / name).read_bytes()
            for name in (
                "stakeholders.sysml",
                "stakeholder_needs.sysml",
                "process/stakeholders_state.yaml",
                "process/needs_state.yaml",
                "process/stakeholders.yaml",
            )
        }
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.tool.main(["check", str(self.example)])
        report = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Identify stakeholders is done.", report)
        self.assertIn("Status: done", report)
        self.assertIn("apply would write", report)
        self.assertNotIn("Wrote ", report)
        self.assertIn("Patient — customer — affected — interacts — 1 need", report)
        self.assertIn(
            "Method in use: Stakeholder list from guiding questions (guiding-questions):",
            report)
        self.assertIn("  - classify-and-rank: Classify and rank the stakeholders. "
                      "Extends the method in use", report)
        missing = _report_section(report, "Who might be missing (does not block done):")
        self.assertIn("  - Who buys the product, or decides to buy it?", missing)
        self.assertIn("  - Who produces the product?", missing)
        self.assertNotIn("Who uses or operates the product?", missing)
        self.assertNotIn("Who else is affected by the product?", missing)
        self.assertNotIn("Who approves or regulates the product?", missing)
        self.assertNotIn("Who develops the product?", missing)
        self.assertNotIn("Who maintains or supports the product?", missing)
        self.assertNotIn("Need wording", report)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.tool.main(["check", str(self.example), "--activity", "needs"])
        needs_report = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Define stakeholder needs is done.", needs_report)
        self.assertIn("Need wording (does not block done):\n  - none\n", needs_report)
        self.assertNotIn("Who might be missing", needs_report)
        state = (self.example / "process" / "stakeholders_state.yaml").read_text(encoding="utf-8")
        self.assertNotIn("does not block done", state)
        self.assertIn("activity: identify-stakeholders", state)
        self.assertIn("interacts: true", state)
        self.assertIn("relation: affected", state)
        needs_state = (self.example / "process" / "needs_state.yaml").read_text(encoding="utf-8")
        self.assertIn("activity: define-stakeholder-needs", needs_state)
        after = {
            name: (self.example / name).read_bytes()
            for name in before
        }
        self.assertEqual(after, before)
        self.assertFalse((self.example / "user_needs.sysml").exists())
        self.assertFalse((self.example / "process" / "state.yaml").exists())

    def test_apply_reproduces_the_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            shutil.copy(
                self.example / "process" / "stakeholders.yaml",
                folder / "process" / "stakeholders.yaml",
            )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn(
                "Wrote stakeholders.sysml, stakeholder_needs.sysml, "
                "views/stakeholders.json, process/stakeholders_state.yaml.",
                result.report,
            )
            result = self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 0)
            self.assertIn(
                "Wrote stakeholders.sysml, stakeholder_needs.sysml, "
                "views/stakeholders.json, process/needs_state.yaml.",
                result.report,
            )
            for name in (
                "stakeholders.sysml",
                "stakeholder_needs.sysml",
                "process/stakeholders_state.yaml",
                "process/needs_state.yaml",
                "views/stakeholders.json",
            ):
                got = (folder / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                expected = (self.example / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(
                    _without_options(name, got), _without_options(name, expected), name)

    def test_the_list_is_done_before_any_need_is_written(self):
        register = """
system: GreenhouseBox
stakeholders:
  - name: Gardener
    description: Sets the temperature.
  - name: Supplier
    relation: supports
    description: Delivers the heating mat.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Identify stakeholders is done.", result.report)
            self.assertIn("Supplier — unset — supports — 0 needs", result.report)
            self.assertTrue((folder / "stakeholders.sysml").is_file())
            self.assertFalse((folder / "stakeholder_needs.sysml").exists())
            self.assertFalse((folder / "process" / "needs_state.yaml").exists())
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("Relation: Supports a life cycle stage.", text)
            state = self.tool.load_yaml_file(folder / "process" / "stakeholders_state.yaml")
            self.assertEqual(state["status"], "done")
            self.assertEqual(state["stakeholders"][1]["relation"], "supports")
            needs = self.tool.execute("check", folder, self.methodology, self.NEEDS)
            self.assertEqual(needs.code, 2)
            self.assertIn("Gardener has no stakeholder need.", needs.report)
            self.assertIn("Supplier has no stakeholder need.", needs.report)

    def test_bad_relation_does_not_change_the_model(self):
        register = """
system: GreenhouseBox
stakeholders:
  - name: Gardener
    relation: fond
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("Gardener.relation 'fond' is not one of affected, influences, supports", result.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())

    def test_names_from_before_the_rename_are_replaced_on_apply(self):
        register = """
system: GreenhouseBox
stakeholders:
  - name: Gardener
    category: customer
    needs:
      - id: NEED-1
        name: WarmSeedlings
        text: The gardener needs the seedlings to stay warm.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            (folder / "user_needs.sysml").write_text(
                "package UserNeeds {\n    requirement <'NEED-1'> WarmSeedlings;\n}\n",
                encoding="utf-8",
            )
            (folder / "process" / "state.yaml").write_text(
                "activity: stakeholder-analysis\nstatus: done\n", encoding="utf-8"
            )
            (folder / "views").mkdir()
            (folder / "views" / "stakeholders.json").write_text(json.dumps({
                "version": 1,
                "name": "Stakeholders",
                "elements": [],
                "nodes": {"UserNeeds::WarmSeedlings": {"x": 7, "y": 11}},
            }), encoding="utf-8")
            checked = self.tool.execute("check", folder, self.methodology)
            self.assertIn("apply would remove user_needs.sysml, process/state.yaml", checked.report)
            self.assertTrue((folder / "user_needs.sysml").is_file())
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Removed user_needs.sysml, process/state.yaml", result.report)
            self.assertFalse((folder / "user_needs.sysml").exists())
            self.assertFalse((folder / "process" / "state.yaml").exists())
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("package StakeholderNeeds {", needs)
            self.assertIn("requirement def StakeholderNeed {", needs)
            self.assertNotIn("UserNeed", needs)
            for name in ("stakeholders_state.yaml", "needs_state.yaml"):
                state = self.tool.load_yaml_file(folder / "process" / name)
                self.assertEqual(state["status"], "done", name)
            view = json.loads((folder / "views" / "stakeholders.json").read_text(encoding="utf-8"))
            self.assertEqual(
                view["nodes"]["StakeholderNeeds::WarmSeedlings"], {"x": 7, "y": 11}
            )
            self.assertEqual(self._parsed(folder)["warnings"], [])

    def test_stakeholder_view_keeps_positions_and_other_views(self):
        register = """
system: GreenhouseBox
stakeholders:
  - name: Gardener
    category: customer
    description: Sets the temperature.
    needs:
      - id: NEED-1
        name: WarmSeedlings
        text: The gardener needs the seedlings to stay warm.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            (folder / "views").mkdir()
            other = folder / "views" / "context.json"
            other.write_text('{"version": 1, "name": "Context"}\n', encoding="utf-8")
            kept = folder / "views" / "stakeholders.json"
            kept.write_text(json.dumps({
                "version": 1,
                "name": "Old name",
                "description": "Old description",
                "elements": [],
                "nodes": {"Stakeholders::Gardener": {"x": 5, "y": 9}},
                "hiddenEdges": [],
                "view": {"x": 1, "y": 2},
                "options": {"edgeLabels": False},
            }), encoding="utf-8")
            before = other.read_bytes()
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertEqual(other.read_bytes(), before)
            view = json.loads(kept.read_text(encoding="utf-8"))
            self.assertEqual(view["name"], "Old name")
            self.assertEqual(view["description"], "Old description")
            self.assertEqual(view["nodes"]["Stakeholders::Gardener"], {"x": 5, "y": 9})
            self.assertEqual(view["nodes"]["StakeholderNeeds::WarmSeedlings"], {"x": 480, "y": 40})
            self.assertEqual(view["view"], {"x": 1, "y": 2})
            self.assertEqual(view["options"], {"edgeLabels": False})

    def test_stakeholder_view_shows_the_classification_left_to_right(self):
        """Spec 0039: Stakeholder, categories, stakeholders, needs, in columns."""
        register = """
system: GreenhouseBox
stakeholders:
  - name: Gardener
    category: customer
    description: Sets the temperature.
    needs:
      - id: NEED-1
        name: WarmSeedlings
        text: The gardener needs the seedlings to stay warm.
  - name: Inspector
    description: Checks the box once a year.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            path = folder / "views" / "stakeholders.json"
            view = json.loads(path.read_text(encoding="utf-8"))
            classification = [
                "Stakeholders::Stakeholder",
                "Stakeholders::Customer",
                "Stakeholders::RegulatoryStakeholder",
            ]
            self.assertEqual(view["elements"][:3], classification)
            # Spec 0058: the internal category is not drawn.
            self.assertNotIn("Stakeholders::InternalStakeholder", view["elements"])
            nodes = view["nodes"]
            base = nodes["Stakeholders::Stakeholder"]["x"]
            category = nodes["Stakeholders::Customer"]["x"]
            person = nodes["Stakeholders::Gardener"]["x"]
            need = nodes["StakeholderNeeds::WarmSeedlings"]["x"]
            self.assertLess(base, category)
            self.assertLess(category, person)
            self.assertLess(person, need)
            for name in classification[2:]:
                self.assertEqual(nodes[name]["x"], category)
            # A category sits beside its first stakeholder; unused ones
            # go under the stakeholders, one row each.
            self.assertEqual(nodes["Stakeholders::Customer"]["y"],
                             nodes["Stakeholders::Gardener"]["y"])
            ys = [nodes[name]["y"] for name in classification[1:]]
            self.assertEqual(len(set(ys)), 2)
            # Every edge between them is in the parsed model.
            specs = {
                (e["from"].split("::")[-1], e["to"].split("::")[-1])
                for e in self._parsed(folder)["edges"] if e["kind"] == "specialization"
            }
            self.assertIn(("Customer", "Stakeholder"), specs)
            self.assertIn(("Gardener", "Customer"), specs)
            self.assertIn(("Inspector", "Stakeholder"), specs)
            # A saved position wins over the column on the next apply.
            view["nodes"]["Stakeholders::Customer"] = {"x": 3, "y": 4}
            path.write_text(json.dumps(view), encoding="utf-8")
            self.assertEqual(self.tool.execute("apply", folder, self.methodology).code, 0)
            again = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(again["nodes"]["Stakeholders::Customer"], {"x": 3, "y": 4})

    def test_missing_need_stays_open_and_still_writes_the_model(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    description: Uses the device on a patient.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set a temperature.
  - name: Nurse
    category: customer
    description: Prepares the device.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            listed = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(listed.code, 0)
            result = self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 2)
            self.assertIn("Nurse has no stakeholder need.", result.report)
            self.assertIn("Status: open", result.report)
            model = self._parsed(folder)
            self.assertEqual(model["warnings"], [])
            self.assertIn("Nurse", [n["name"] for n in model["nodes"]])
            self.assertNotIn("TraceableNeeds", [n["name"] for n in model["nodes"]])
            state = self.tool.load_yaml_file(folder / "process" / "needs_state.yaml")
            self.assertEqual(state["status"], "open")
            unmet = [rule["id"] for rule in state["exit"] if not rule["met"]]
            self.assertEqual(unmet, ["each-has-need"])

    def test_internal_stakeholders_need_no_need(self):
        """Spec 0058: the team's own roles are not asked for needs."""
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    description: Uses the device on a patient.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set a temperature.
  - name: SystemsEngineer
    category: internal
    description: Develops the product.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            self.assertEqual(self.tool.execute("apply", folder, self.methodology).code, 0)
            result = self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertNotIn("SystemsEngineer has no stakeholder need.", result.report)
            self.assertIn("SystemsEngineer — internal — internal, no needs asked",
                          result.report)
            # The register and the model keep the internal stakeholder.
            model = self._parsed(folder)
            self.assertIn("SystemsEngineer", [n["name"] for n in model["nodes"]])
        only_internal = """
system: InfusionPump
stakeholders:
  - name: SystemsEngineer
    category: internal
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, only_internal)
            result = self.tool.execute("check", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 2)
            self.assertIn("Every stakeholder is internal", result.report)

    def test_stakeholder_view_leaves_out_internal_stakeholders(self):
        """Spec 0058: no team role, no need of theirs, no internal category."""
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set a temperature.
  - name: ProductManager
    category: internal
    needs:
      - id: NEED-2
        name: ClearRoadmap
        text: The product manager needs a clear roadmap for the device.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            views = folder / "views"
            views.mkdir()
            # A view saved before keeps its other positions.
            (views / "stakeholders.json").write_text(json.dumps({
                "version": 1, "name": "Stakeholders", "elements": [],
                "nodes": {
                    "Stakeholders::Surgeon": {"x": 11, "y": 22},
                    "Stakeholders::ProductManager": {"x": 33, "y": 44},
                },
            }), encoding="utf-8")
            self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            view = json.loads((views / "stakeholders.json").read_text(encoding="utf-8"))
            for left_out in ("Stakeholders::ProductManager",
                             "StakeholderNeeds::ClearRoadmap",
                             "Stakeholders::InternalStakeholder"):
                self.assertNotIn(left_out, view["elements"])
                self.assertNotIn(left_out, view["nodes"])
            self.assertIn("StakeholderNeeds::SetTargetTemperature", view["elements"])
            self.assertEqual(view["nodes"]["Stakeholders::Surgeon"], {"x": 11, "y": 22})
            # The model still defines them.
            names = [n["name"] for n in self._parsed(folder)["nodes"]]
            self.assertIn("ProductManager", names)
            self.assertIn("InternalStakeholder", names)

    def test_a_description_without_a_full_stop_ends_before_the_relation(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    description: Uses the device on a patient
    relation: affected
  - name: Nurse
    description: Prepares the device
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            self.tool.execute("apply", folder, self.methodology)
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
        self.assertIn(
            "doc /* Uses the device on a patient. Relation: Affected by the system. */",
            text,
        )
        # Nothing follows, so the description is written as given.
        self.assertIn("doc /* Prepares the device */", text)
        self.assertNotIn("Category:", text)

    def test_doc_text_leaves_out_what_the_relationships_say(self):
        # Spec 0071: the doc holds only what no relationship holds.
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    description: Uses the device on a patient.
    category: customer
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon can set the target tissue temperature.
        also_stated_by:
          - Nurse
  - name: Nurse
    category: internal
  - name: Sponsor
    category: other
    needs:
      - id: NEED-2
        name: LowUnitCost
        text: The sponsor can sell the device at a low unit cost.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 0, result.report)
            model = self._parsed(folder)
            self.assertEqual(model["warnings"], [])
            # The category is the specialization, not a sentence.
            self.assertEqual(
                node(model, "Surgeon")["doc"], "Uses the device on a patient."
            )
            specs = {
                (e["from"].split("::")[-1], e["to"].split("::")[-1])
                for e in edges_of(model, "specialization")
            }
            self.assertIn(("Surgeon", "Customer"), specs)
            self.assertIn(("Nurse", "InternalStakeholder"), specs)
            # Nothing left to say: no doc at all.
            self.assertFalse(node(model, "Nurse").get("doc"))
            # Other is in no relationship, so the doc keeps it.
            self.assertEqual(node(model, "Sponsor")["doc"], "Category: Other.")
            # Who stated the need is the stakeholder usages, not the doc.
            self.assertEqual(
                node(model, "SetTargetTemperature")["doc"],
                "The surgeon can set the target tissue temperature.",
            )
            text = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("stakeholder surgeon : Surgeon;", text)
            self.assertIn("stakeholder nurse : Nurse;", text)

    def test_missing_category_specializes_the_base_stakeholder(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    description: Uses the device on a patient.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set a temperature.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertNotIn("has no category", result.report)
            self.assertNotIn("Status: open", result.report)
            model = self._parsed(folder)
            specs = {
                (e["from"].split("::")[-1], e["to"].split("::")[-1])
                for e in edges_of(model, "specialization")
            }
            self.assertIn(("Surgeon", "Stakeholder"), specs)
            self.assertNotIn("Category:", node(model, "Surgeon").get("doc") or "")
            state = self.tool.load_yaml_file(folder / "process" / "stakeholders_state.yaml")
            self.assertEqual(state["status"], "done")
            self.assertEqual(state["stakeholders"][0]["category"], "unset")
            unmet = [rule["id"] for rule in state["exit"] if not rule["met"]]
            self.assertEqual(unmet, [])

    def test_bad_category_does_not_change_the_model(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: client
    description: Uses the device.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set a temperature.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("client", result.report)
            self.assertIn("Model files were not changed.", result.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())
            self.assertFalse((folder / "process" / "stakeholders_state.yaml").exists())

    def test_duplicate_need_id_is_an_error(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: One need.
  - name: NotifiedBody
    category: regulatory
    needs:
      - id: NEED-1
        name: ShownConformity
        text: Another need.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("duplicate need id 'NEED-1'", result.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())

    def test_missing_register_check_writes_nothing_and_apply_creates_a_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            checked = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(checked.code, 2)
            self.assertIn("The register file is missing.", checked.report)
            self.assertIn("apply would write", checked.report)
            self.assertFalse((folder / "process" / "stakeholders.yaml").exists())
            applied = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(applied.code, 2)
            self.assertIn(
                "Wrote process/stakeholders.yaml, process/stakeholders_state.yaml.",
                applied.report,
            )
            self.assertNotIn("Who might be missing", checked.report)
            self.assertNotIn("Need wording", checked.report)
            self.assertNotIn("Who might be missing", applied.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())
            template = self.tool.load_yaml_file(folder / "process" / "stakeholders.yaml")
            self.assertEqual(template["system"], "SystemOfInterest")
            self.assertEqual(template["stakeholders"], [])
            state = self.tool.load_yaml_file(folder / "process" / "stakeholders_state.yaml")
            self.assertEqual(state["status"], "open")

    def test_uncovered_roles_do_not_change_the_exit(self):
        # "on a patient" does not cover the affected role. The surgeon's
        # own "Uses" does cover who uses the product.
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    description: Uses the device on a patient during the procedure.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set the target temperature during the procedure.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())
            for question in (
                "Who else is affected by the product?",
                "Who buys the product, or decides to buy it?",
                "Who approves or regulates the product?",
                "Who maintains or supports the product?",
                "Who develops the product?",
                "Who produces the product?",
                "Who opposes the product?",
            ):
                self.assertIn(f"  - {question}", result.report)
            self.assertNotIn("  - Who uses or operates the product?", result.report)

    def test_covered_roles_print_none(self):
        need = (
            "The person needs the procedure to finish without injury "
            "to the person treated."
        )
        register = f"""
system: InfusionPump
stakeholders:
  - name: Operator
    category: customer
    description: Stands at the device during the procedure.
    needs:
      - id: NEED-1
        name: ClearField
        text: {need}
  - name: Patient
    category: other
    description: The person treated during the procedure.
    needs:
      - id: NEED-2
        name: SafeTissueTemperature
        text: {need}
  - name: Buyer
    category: other
    description: Pays for the product before the hospital receives it.
    needs:
      - id: NEED-3
        name: FinishedDevice
        text: {need}
  - name: Reviewer
    category: regulatory
    description: Reads the technical file.
    needs:
      - id: NEED-4
        name: ShownConformity
        text: {need}
  - name: Maintainer
    category: other
    description: Maintains the product every year.
    needs:
      - id: NEED-5
        name: KeptAvailable
        text: {need}
  - name: Engineer
    category: internal
    description: Keeps the model consistent with later work.
    needs:
      - id: NEED-6
        name: TraceableNeeds
        text: {need}
  - name: Manufacturer
    category: other
    description: Builds the series.
    needs:
      - id: NEED-7
        name: BuildableDevice
        text: {need}
  - name: SalesTeam
    category: internal
    description: Offers the device to hospitals.
    needs:
      - id: NEED-8
        name: ClearOffer
        text: {need}
  - name: Tester
    category: internal
    description: Runs the checks before release.
    needs:
      - id: NEED-9
        name: CheckableDevice
        text: {need}
  - name: ProductManager
    category: internal
    description: Sets the scope of the product.
    needs:
      - id: NEED-10
        name: AgreedScope
        text: {need}
  - name: NetworkProvider
    category: other
    description: Runs the hospital network the device reports to.
    needs:
      - id: NEED-11
        name: KnownTraffic
        text: {need}
  - name: Competitor
    category: other
    description: Offers another device to the same hospitals.
    needs:
      - id: NEED-12
        name: NoneStated
        text: {need}
  - name: PatientAssociation
    category: other
    description: Speaks for the people treated.
    needs:
      - id: NEED-13
        name: HeardConcerns
        text: {need}
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn(
                "Who might be missing (does not block done):\n  - none\n",
                result.report,
            )
            needs = self.tool.execute("check", folder, self.methodology, self.NEEDS)
            self.assertEqual(needs.code, 0)
            self.assertIn(
                "Need wording (does not block done):\n  - none\n",
                needs.report,
            )

    def test_interacts_is_a_boolean_attribute(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    interacts: true
    description: Uses the device during the procedure.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set the target temperature during the procedure.
  - name: NotifiedBody
    category: regulatory
    interacts: false
    description: Reviews the technical file before sale.
    needs:
      - id: NEED-2
        name: ShownConformity
        text: The notified body needs evidence that each requirement was checked.
  - name: Sponsor
    category: other
    description: Pays for the work.
    needs:
      - id: NEED-3
        name: FinishedDevice
        text: The sponsor needs the device to be ready before the hospital buys it.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("attribute interacts : Boolean = true;", text)
            self.assertIn("attribute interacts : Boolean = false;", text)
            self.assertIn("part def Sponsor :> Stakeholder {", text)
            self.assertIn("part def Surgeon :> Customer {", text)
            self.assertIn("Category: Other.", text)
            model = self._parsed(folder)
            self.assertEqual(model["warnings"], [])
            self.assertEqual(
                node(model, "Surgeon")["attributes"],
                ["interacts : Boolean = true"],
            )
            self.assertEqual(
                node(model, "NotifiedBody")["attributes"],
                ["interacts : Boolean = false"],
            )
            self.assertEqual(node(model, "Sponsor")["attributes"], [])
            specs = {
                (e["from"].split("::")[-1], e["to"].split("::")[-1])
                for e in edges_of(model, "specialization")
            }
            self.assertIn(("Sponsor", "Stakeholder"), specs)
            self.assertIn(("NotifiedBody", "RegulatoryStakeholder"), specs)

    def test_bad_interacts_does_not_change_the_model(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    interacts: yes
    description: Uses the device.
    needs:
      - id: NEED-1
        name: SetTargetTemperature
        text: The surgeon needs to set the target temperature during the procedure.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("true or false", result.report)
            self.assertIn("Model files were not changed.", result.report)
            self.assertFalse((folder / "stakeholders.sysml").exists())
            self.assertFalse((folder / "process" / "stakeholders_state.yaml").exists())

    def test_other_and_unset_are_done(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Sponsor
    category: other
    description: Pays for the work.
    needs:
      - id: NEED-1
        name: FinishedDevice
        text: The sponsor needs the device to be ready before the hospital buys it.
  - name: Surgeon
    description: Uses the device during the procedure.
    needs:
      - id: NEED-2
        name: SetTargetTemperature
        text: The surgeon needs to set the target temperature during the procedure.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertNotIn("each-categorized", result.report)
            model = self._parsed(folder)
            specs = {
                (e["from"].split("::")[-1], e["to"].split("::")[-1])
                for e in edges_of(model, "specialization")
            }
            self.assertIn(("Sponsor", "Stakeholder"), specs)
            self.assertIn(("Surgeon", "Stakeholder"), specs)
            self.assertIn("Category: Other.", node(model, "Sponsor")["doc"])
            self.assertNotIn("Category:", node(model, "Surgeon").get("doc") or "")
            state = self.tool.load_yaml_file(folder / "process" / "stakeholders_state.yaml")
            categories = {
                item["name"]: item["category"] for item in state["stakeholders"]
            }
            self.assertEqual(categories, {"Sponsor": "other", "Surgeon": "unset"})
            self.assertEqual(state["status"], "done")

    def test_wording_hints_do_not_change_the_exit(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    needs:
      - id: NEED-1
        name: ShortNeed
        text: Faster.
      - id: NEED-2
        name: VagueNeed
        text: The surgeon needs a user-friendly and flexible pump.
      - id: NEED-3
        name: DesignNeed
        text: The surgeon needs a bluetooth sensor to read the temperature.
      - id: NEED-4
        name: EmptyNeed
        text: ""
      - id: NEED-5
        name: PlainNeed
        text: The surgeon needs a standard view of the surgical field.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            checked = self.tool.execute("check", folder, self.methodology, self.NEEDS)
            self.assertEqual(checked.code, 0)
            self.assertFalse((folder / "stakeholders.sysml").exists())
            section = _report_section(
                checked.report, "Need wording (does not block done):"
            )
            self.assertIn("NEED-1 (ShortNeed): text is very short (fewer than 4 words).", section)
            self.assertIn(
                "NEED-2 (VagueNeed): vague wording ('user-friendly', 'flexible').",
                section,
            )
            self.assertIn(
                "NEED-2 (VagueNeed): 'and' may hide two needs. Consider splitting it.",
                section,
            )
            self.assertIn(
                "NEED-3 (DesignNeed): mentions a component or technology "
                "('sensor', 'bluetooth').",
                section,
            )
            self.assertIn("NEED-4 (EmptyNeed): text is empty.", section)
            self.assertNotIn("NEED-5", section)
            self.assertNotIn("shall", section.lower())
            self.assertNotIn("ears", section.lower())
            self.assertNotIn("unit", section.lower())
            applied = self.tool.execute("apply", folder, self.methodology, self.NEEDS)
            self.assertEqual(applied.code, 0)
            model = self._parsed(folder)
            self.assertEqual(model["warnings"], [])
            self.assertFalse(node(model, "EmptyNeed").get("doc"))

    def test_notes_stay_when_the_activity_is_open(self):
        register = """
system: InfusionPump
stakeholders:
  - name: Surgeon
    category: customer
    description: Uses the device during the procedure.
    needs:
      - id: NEED-1
        name: VagueNeed
        text: The surgeon needs a fast and easy control during the procedure.
  - name: Nurse
    category: customer
    description: Prepares the device.
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._write_register(folder, register)
            result = self.tool.execute("check", folder, self.methodology, self.NEEDS)
            self.assertEqual(result.code, 2)
            self.assertIn("Status: open", result.report)
            self.assertIn("Nurse has no stakeholder need.", result.report)
            self.assertIn("vague wording ('fast', 'easy')", result.report)
            self.assertIn("'and' may hide two needs", result.report)
            self.assertIn("does not block done", result.report)

    def _write_register(self, folder, text):
        path = folder / "process" / "stakeholders.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(text.strip() + "\n", encoding="utf-8")

    def _parsed(self, folder):
        names = ["stakeholders.sysml", "stakeholder_needs.sysml"]
        texts = [(folder / name).read_text(encoding="utf-8") for name in names]
        return parse_models(texts, names)


class SystemRequirementsTests(unittest.TestCase):
    """System requirements: needs in, shall-statements and derive links out."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        path = cls.root / "methodology" / "system_requirements.py"
        spec = importlib.util.spec_from_file_location("system_requirements", path)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"

    def test_methodology_declares_the_activity_after_the_needs(self):
        methodology_id, activity = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(activity["id"], "define-system-requirements")
        self.assertEqual(activity["order"], 6)
        self.assertEqual(activity["reference"]["activity"], "CA06")
        self.assertEqual(activity["inputs"]["needs"], "stakeholder_needs.sysml")
        self.assertIn("neither the handbook nor Ulrich and Eppinger", activity["methods"][0]["source"])
        self.assertEqual(
            [step["id"] for step in activity["method"]["steps"]],
            ["pick", "write", "trace"],
        )
        self.assertEqual(
            [rule["id"] for rule in activity["method"]["exit"]],
            ["needs-present", "each-need-addressed"],
        )
        self.assertEqual(
            [pattern["id"] for pattern in activity["method"]["patterns"]],
            ["ubiquitous", "event", "state", "unwanted", "optional"],
        )
        stakeholder = _load_stakeholder_tool()
        _, earlier = stakeholder.load_methodology(
            self.methodology, stakeholder.NEEDS_ACTIVITY_ID
        )
        self.assertEqual(earlier["id"], "define-stakeholder-needs")
        self.assertLess(earlier["order"], activity["order"])

    def test_check_example_is_done_and_does_not_write(self):
        before = {
            path: path.read_bytes()
            for path in (
                self.example / "process" / "system_requirements.yaml",
                self.example / "process" / "system_requirements_state.yaml",
                self.example / "process" / "stakeholders.yaml",
                self.example / "process" / "needs_state.yaml",
                self.example / "system_requirements.sysml",
                self.example / "stakeholders.sysml",
                self.example / "stakeholder_needs.sysml",
                self.example / "views" / "system-requirements.json",
            )
        }
        result = self.tool.execute("check", self.example, self.methodology)
        self.assertEqual(result.code, 0)
        self.assertIn("Status: done", result.report)
        self.assertIn("Hints:\n  none", result.report)
        self.assertIn("apply would write", result.report)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_apply_reproduces_the_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            for name in ("stakeholder_needs.sysml",):
                shutil.copy(self.example / name, folder / name)
            shutil.copy(
                self.example / "process" / "system_requirements.yaml",
                folder / "process" / "system_requirements.yaml",
            )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertIn("Hints:\n  none", result.report)
            self.assertIn(
                "Wrote system_requirements.sysml, views/system-requirements.json, "
                "process/system_requirements_state.yaml.",
                result.report,
            )
            for name in (
                "system_requirements.sysml",
                "views/system-requirements.json",
                "process/system_requirements_state.yaml",
            ):
                got = (folder / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                expected = (self.example / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(
                    _without_options(name, got), _without_options(name, expected), name)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertIn("requirement def SystemRequirement", text)
            self.assertIn("subject system : InfusionPump;", text)
            self.assertIn("#derivation connection", text)
            self.assertNotIn("#derivation dependency", text)
            self.assertIn("private import StakeholderNeeds::*;", text)
            state = (folder / "process" / "system_requirements_state.yaml").read_text(encoding="utf-8")
            self.assertIn("activity: define-system-requirements", state)
            self.assertIn("deferred: Access for maintenance is settled with the mechanical design.", state)

    def test_example_parses_and_derives(self):
        names = ["stakeholders.sysml", "stakeholder_needs.sysml", "system_requirements.sysml"]
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names],
            names,
        )
        self.assertEqual(model["warnings"], [])
        by_short = {node["shortName"]: node for node in model["nodes"] if node.get("shortName")}
        self.assertEqual(by_short["REQ-1"]["id"], "SystemRequirements::SetTemperatureInTheField")
        self.assertIn("shall store that temperature", by_short["REQ-1"]["doc"])
        needs = {node["shortName"]: node for node in model["nodes"]
                 if (node.get("shortName") or "").startswith("NEED")}
        self.assertEqual(
            needs["NEED-7"]["deferred"],
            "Access for maintenance is settled with the mechanical design.",
        )
        self.assertNotIn("deferred", needs["NEED-1"])
        self.assertEqual(
            [(edge["from"], edge["to"], edge["label"]) for edge in edges_of(model, "derive")],
            [
                ("SystemRequirements::SetTemperatureInTheField", "StakeholderNeeds::SetTargetTemperature", "«derive»"),
                ("SystemRequirements::HoldSetTemperature", "StakeholderNeeds::StableTemperature", "«derive»"),
                ("SystemRequirements::KeepTissueTemperatureSafe", "StakeholderNeeds::SafeTissueTemperature", "«derive»"),
                ("SystemRequirements::ShowDerivedNeed", "StakeholderNeeds::TraceableNeeds", "«derive»"),
                ("SystemRequirements::KeepConformityEvidence", "StakeholderNeeds::ShownConformity", "«derive»"),
                ("SystemRequirements::StopOnCommand", "StakeholderNeeds::StopWithoutDelay", "«derive»"),
            ],
        )

    def test_hints_do_not_block_a_finished_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            self._register(folder, [{
                "id": "REQ-1",
                "name": "FastAndEasy",
                "need": "NEED-1",
                "text": "The pump is fast and/or easy.",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertIn("does not say 'shall'", result.report)
            self.assertIn("vague word 'fast'", result.report)
            self.assertIn("and/or", result.report)
            self.assertIn("does not match an EARS pattern", result.report)
            self.assertTrue((folder / "system_requirements.sysml").is_file())

    def test_a_term_nobody_defined_is_a_hint(self):
        # Spec 0060: typical, normal, and usual stand for something the
        # requirement does not say.
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            self._register(folder, [{
                "id": "REQ-1",
                "name": "CleanInTime",
                "need": "NEED-1",
                "text": (
                    "The pump shall clean a typical room in 30 minutes "
                    "under normal load with the usual tools."
                ),
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            for word in ("typical", "normal", "usual"):
                self.assertIn(f"REQ-1: vague word '{word}'.", result.report)
            self.assertNotIn("EARS", result.report.split("Hints:")[1])

    def test_untraced_need_stays_open_and_still_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._two_needs(Path(tmp))
            self._register(folder, [{
                "id": "REQ-1",
                "name": "StayWarm",
                "need": "NEED-1",
                "text": "The InfusionPump shall hold the set temperature.",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("NEED-2", result.report)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertIn("requirement <'REQ-1'> StayWarm", text)
            self.assertNotIn("NEED-2", text)

    def test_deferred_need_is_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._two_needs(Path(tmp))
            self._register(
                folder,
                [{
                    "id": "REQ-1",
                    "name": "StayWarm",
                    "need": "NEED-1",
                    "text": "The InfusionPump shall hold the set temperature.",
                }],
                deferred=[{"need": "NEED-2", "reason": "The team has not agreed a threshold."}],
            )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertNotIn("requirement <'REQ-2'>", text)
            self.assertIn(
                "comment DeferredNeed2 about Steady "
                "/* Deferred: The team has not agreed a threshold. */",
                text,
            )
            state = (folder / "process" / "system_requirements_state.yaml").read_text(encoding="utf-8")
            self.assertIn("The team has not agreed a threshold.", state)
            self.assertIn("status: done", state)
            model = parse_models(
                [(folder / name).read_text(encoding="utf-8")
                 for name in ("stakeholder_needs.sysml", "system_requirements.sysml")],
                ["stakeholder_needs.sysml", "system_requirements.sysml"],
            )
            self.assertEqual(model["warnings"], [])
            need = next(n for n in model["nodes"] if n.get("shortName") == "NEED-2")
            self.assertEqual(need["deferred"], "The team has not agreed a threshold.")

    def test_specification_fields_are_written_into_the_requirement(self):
        # Spec 0098: verification, the success criterion and the rationale
        # are in the SysML, and an older register with only need/text still applies.
        # A requirement still traces to one need.
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            self._register(folder, [{
                "id": "REQ-1",
                "name": "MotorCutOffAt45KmH",
                "need": "NEED-1",
                "text": "When speed exceeds 45 km/h, the bike shall cut motor power.",
                "kind": "performance",
                "verification": "test",
                "criterion": "A bench run crosses 45 km/h.",
                "rationale": 'The EN 15194 test no longer applies; keep the limit.',
                "metric": "Speed",
                "unit": "km/h",
                "marginal": "45",
                "ideal": "45",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertIn('attribute verificationMethod = "test";', text)
            self.assertIn('attribute successCriterion = "A bench run crosses 45 km/h.";', text)
            self.assertIn(
                'attribute rationale = "The EN 15194 test no longer applies; keep the limit.";',
                text,
            )
            self.assertIn('attribute kind = "performance";', text)
            self.assertEqual(text.count("#derivation connection"), 1)
            model = parse_models(
                [(folder / name).read_text(encoding="utf-8")
                 for name in ("stakeholder_needs.sysml", "system_requirements.sysml")],
                ["stakeholder_needs.sysml", "system_requirements.sysml"],
            )
            self.assertEqual(model["warnings"], [])
            req = next(n for n in model["nodes"] if n.get("shortName") == "REQ-1")
            self.assertIn('verificationMethod = "test"', req["attributes"])
            self.assertIn(
                'rationale = "The EN 15194 test no longer applies; keep the limit."',
                req["attributes"],
            )
            # the same folder with the fields omitted writes no attributes
            self._register(folder, [{
                "id": "REQ-1",
                "name": "MotorCutOffAt45KmH",
                "need": "NEED-1",
                "text": "When speed exceeds 45 km/h, the bike shall cut motor power.",
            }])
            again = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(again.code, 0, again.report)
            plain = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertNotIn("attribute ", plain)
            self.assertIn("requirement <'REQ-1'> MotorCutOffAt45KmH", plain)

    def test_prompt_keeps_one_need_and_names_the_model_fields(self):
        text = (self.root / "src" / "assistant" / "activities.py").read_text(encoding="utf-8")
        self.assertIn("A requirement traces to one need.", text)
        self.assertIn("comment about that", text)
        self.assertIn("verification method, success criterion, rationale", text)

    def test_bad_need_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            self._register(folder, [{
                "id": "REQ-1",
                "name": "StayWarm",
                "need": "NEED-9",
                "text": "The InfusionPump shall hold the set temperature.",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("Model files were not changed.", result.report)
            self.assertFalse((folder / "system_requirements.sysml").exists())

    def test_missing_register_check_writes_nothing_and_apply_creates_a_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: InfusionPump\nstakeholders: []\n", encoding="utf-8"
            )
            checked = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(checked.code, 2)
            self.assertIn("apply would write", checked.report)
            self.assertFalse((folder / "process" / "system_requirements.yaml").exists())
            self.assertFalse((folder / "system_requirements.sysml").exists())
            applied = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(applied.code, 2)
            template = (folder / "process" / "system_requirements.yaml").read_text(encoding="utf-8")
            self.assertIn("system: InfusionPump", template)
            self.assertIn("NEED-1", template)
            self.assertIn("requirements: []", template)
            self.assertFalse((folder / "system_requirements.sysml").exists())

    def test_missing_needs_file_stays_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            self._register(folder, [])
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("stakeholder_needs.sysml is missing", result.report)
            self.assertIn("Finish Define stakeholder needs first.", result.report)
            self.assertFalse((folder / "system_requirements.sysml").exists())

    def test_needs_file_from_before_the_rename_is_still_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            (folder / "user_needs.sysml").write_text(
                "package UserNeeds {\n    requirement <'NEED-1'> Warm;\n}\n",
                encoding="utf-8",
            )
            (folder / "views").mkdir()
            (folder / "views" / "system-requirements.json").write_text(json.dumps({
                "version": 1, "name": "System requirements", "elements": [],
                "nodes": {"UserNeeds::Warm": {"x": 3, "y": 8}},
            }), encoding="utf-8")
            self._register(folder, [{
                "id": "REQ-1",
                "name": "StayWarm",
                "need": "NEED-1",
                "text": "The InfusionPump shall hold the set temperature.",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertIn("private import UserNeeds::*;", text)
            self.assertNotIn("StakeholderNeeds", text)
            view = json.loads(
                (folder / "views" / "system-requirements.json").read_text(encoding="utf-8")
            )
            self.assertEqual(view["nodes"]["UserNeeds::Warm"], {"x": 3, "y": 8})

    def test_apply_leaves_other_views_and_keeps_positions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            (folder / "views").mkdir()
            other = folder / "views" / "other.json"
            other.write_text('{"version": 1, "name": "Other", "elements": []}\n', encoding="utf-8")
            default = folder / "views" / "default.json"
            default.write_text('{"version": 1, "name": "Default", "elements": ["keep"]}\n', encoding="utf-8")
            kept = folder / "views" / "system-requirements.json"
            kept.write_text(json.dumps({
                "version": 1,
                "name": "Old name",
                "description": "Old description",
                "elements": [],
                "nodes": {"SystemRequirements::StayWarm": {"x": 5, "y": 9}},
                "hiddenEdges": [["SystemRequirements::StayWarm", "StakeholderNeeds::Warm"]],
                "view": {"x": 3, "y": 4, "scale": 2},
                "options": {"edgeLabels": False},
            }), encoding="utf-8")
            before_other = other.read_bytes()
            before_default = default.read_bytes()
            self._register(folder, [{
                "id": "REQ-1",
                "name": "StayWarm",
                "need": "NEED-1",
                "text": "The InfusionPump shall hold the set temperature.",
            }])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertEqual(other.read_bytes(), before_other)
            self.assertEqual(default.read_bytes(), before_default)
            view = json.loads(kept.read_text(encoding="utf-8"))
            self.assertEqual(view["name"], "Old name")
            self.assertEqual(view["description"], "Old description")
            self.assertEqual(view["nodes"]["SystemRequirements::StayWarm"], {"x": 5, "y": 9})
            self.assertEqual(view["nodes"]["StakeholderNeeds::Warm"], {"x": 40, "y": 40})
            self.assertEqual(view["hiddenEdges"], [["SystemRequirements::StayWarm", "StakeholderNeeds::Warm"]])
            self.assertEqual(view["view"], {"x": 3, "y": 4, "scale": 2})
            self.assertEqual(view["options"], {"edgeLabels": False})
            self.assertEqual(view["elements"], [
                "StakeholderNeeds::Warm", "SystemRequirements::StayWarm",
            ])

    def test_duplicate_requirement_id_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._needs(Path(tmp))
            self._register(folder, [
                {
                    "id": "REQ-1",
                    "name": "StayWarm",
                    "need": "NEED-1",
                    "text": "The InfusionPump shall hold the set temperature.",
                },
                {
                    "id": "REQ-1",
                    "name": "StayCool",
                    "need": "NEED-1",
                    "text": "The InfusionPump shall hold a second value.",
                },
            ])
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertFalse((folder / "system_requirements.sysml").exists())

    # Specs 0077 and 0078: the methods specified and agreed.

    def _specified_folder(self, tmp):
        """The worked example with its scenario, needs and requirements, and
        a life cycle register with one constraint."""
        folder = Path(tmp)
        for name in ("stakeholders.sysml", "context.sysml", "scenarios.sysml",
                     "stakeholder_needs.sysml"):
            shutil.copy(self.example / name, folder / name)
        (folder / "process").mkdir()
        for name in ("stakeholders.yaml", "context.yaml", "system_requirements.yaml"):
            shutil.copy(self.example / "process" / name, folder / "process" / name)
        (folder / "process" / "life_cycle_concepts.yaml").write_text(
            "constraints:\n  - text: Runs on the 230 V hospital supply.\n", encoding="utf-8")
        return folder

    def _attributes(self, folder):
        """Every example requirement with the attributes of the method specified."""
        register = self.tool.load_yaml_file(folder / "process" / "system_requirements.yaml")
        for item in register["requirements"]:
            item.update(kind="function", critical="none", verification="test",
                        criterion="The step happens in a bench test.")
        first = register["requirements"][1]
        first.update(kind="performance", metric="Deviation from the set temperature", unit="K",
                     marginal="1", ideal="0.2", critical="safety",
                     rationale="Tissue is harmed above the set value.",
                     scenario_steps=["DeliverInfusion: Hold Temperature"])
        register["requirements"].append({
            "id": "REQ-7", "name": "UseHospitalSupply", "need": "NEED-2",
            "text": "The InfusionPump shall run on the 230 V hospital supply.",
            "kind": "constraint", "critical": "none", "verification": "inspection",
            "criterion": "The rating plate says 230 V.",
            "rationale": "The hospital has no other supply in the operating room.",
            "constraint": "Runs on the 230 V hospital supply.",
        })
        return register

    def _save(self, folder, register):
        (folder / "process" / "system_requirements.yaml").write_text(
            self.tool.dump_yaml(register), encoding="utf-8")

    def test_three_methods_from_ears_to_agreed(self):
        _id, activity = self.tool.load_methodology(self.methodology)
        methods = activity["methods"]
        self.assertEqual([m["id"] for m in methods], ["ears", "specified", "agreed"])
        self.assertEqual(methods[1]["extends"], "ears")
        self.assertEqual(methods[2]["extends"], "specified")
        self.assertIn("PDD6-M11", methods[1]["source"])
        self.assertIn("pp. 109-110", methods[2]["source"])
        self.assertEqual([k["id"] for k in methods[1]["kinds"]],
                         ["function", "performance", "constraint", "interface"])
        self.assertEqual(len(activity["reference"]["tasks"]), 18)
        self.assertNotIn("INCOSE-038", activity["reference"]["tasks"])

    def test_specified_is_open_until_every_requirement_is_specified(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._specified_folder(tmp)
            result = self.tool.execute("apply", folder, self.methodology, "specified")
            self.assertEqual(result.code, 2)
            self.assertIn("DeliverInfusion: Hold Temperature: no requirement covers it", result.report)
            self.assertIn("'Runs on the 230 V hospital supply.': no requirement carries it", result.report)
            self.assertIn("REQ-1 has no kind.", result.report)
            self.assertIn("REQ-1 has no verification method and no success criterion.", result.report)
            # The SysML is the same as under ears.
            sysml = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertEqual(sysml, (self.example / "system_requirements.sysml")
                             .read_text(encoding="utf-8").replace("\r\n", "\n"))
            register = self._attributes(folder)
            register["requirements"][1].pop("unit")
            self._save(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("REQ-2 is a performance requirement without unit.", result.report)
            register["requirements"][1]["unit"] = "K"
            self._save(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("REQ-2 — performance; Deviation from the set temperature [K] marginal 1, "
                          "ideal 0.2; critical: safety; verified by test", result.report)
            state = self.tool.load_yaml_file(folder / "process" / "system_requirements_state.yaml")
            self.assertEqual(state["method"], "specified")
            self.assertEqual(state["requirements"][1]["critical"], "safety")

    def test_a_register_naming_what_is_not_there_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._specified_folder(tmp)
            register = self._attributes(folder)
            register["requirements"][0]["kind"] = "wish"
            register["requirements"][0]["scenario_steps"] = ["DeliverInfusion: Fly"]
            register["requirements"][6]["constraint"] = "Weighs under 2 kg."
            register["issues"] = [{"text": "Two values.", "requirements": ["REQ-99"]}]
            register["reviews"] = [{"stakeholder": "Visitor", "agreed": True}]
            errors = "\n".join(self.tool.validate_register(register, folder, self.methodology))
            self.assertIn("REQ-1.kind must be one of", errors)
            self.assertIn("'DeliverInfusion: Fly' is not a step of a scenario", errors)
            self.assertIn("'Weighs under 2 kg.' is not a constraint", errors)
            self.assertIn("names REQ-99, which is not a requirement", errors)
            self.assertIn("Visitor has no need in the stakeholder register", errors)

    def test_agreed_needs_the_analysis_the_resolutions_and_every_stakeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._specified_folder(tmp)
            register = self._attributes(folder)
            register["issues"] = [{"text": "REQ-2 and REQ-5 overlap.", "requirements": ["REQ-2", "REQ-5"]}]
            register["reviews"] = [{"stakeholder": "Surgeon", "agreed": True, "date": "2026-12-10"}]
            self._save(folder, register)
            result = self.tool.execute("apply", folder, self.methodology, "agreed")
            self.assertEqual(result.code, 2)
            self.assertIn("The analysis of the needs and the requirements is not written yet.", result.report)
            self.assertIn("Open issue: REQ-2 and REQ-5 overlap.", result.report)
            self.assertIn("Nurse has not reviewed the requirements yet.", result.report)
            self.assertNotIn("Surgeon has not", result.report)
            register["analysis"] = "Both sets are complete; REQ-2 and REQ-5 overlap."
            register["issues"][0]["resolution"] = "REQ-5 stays; it is about the tissue."
            owners = ["Surgeon", "Nurse", "Patient", "SystemsEngineer", "NotifiedBody", "ServiceTechnician"]
            register["reviews"] = [{"stakeholder": who, "agreed": True} for who in owners]
            register["requirements"][3]["text"] = register["requirements"][2]["text"]
            self._save(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("REQ-5 and REQ-3 say the same.", result.report)
            register["requirements"][3]["text"] = (
                "The InfusionPump shall record the stakeholder need each of its requirements comes from.")
            self._save(folder, register)
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("Surgeon: agreed.", result.report)
            state = self.tool.load_yaml_file(folder / "process" / "system_requirements_state.yaml")
            self.assertEqual(state["issues"], {"open": 0, "resolved": 1})
            self.assertEqual(state["agreed_by"], owners)

    def test_viewer_opens_the_system_requirements_view_after_apply(self):
        source = (self.root / "src" / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        start = source.index("async function showActivityView")
        refresh = source.index("async function refreshAfterAssistantEdit", start)
        body = source[start:source.index("\nfunction placeNewNode", refresh)]
        self.assertNotIn("await save()", source[start:refresh])
        self.assertIn("async function refreshAfterAssistantEdit(preferView)", body)
        self.assertIn("showActivityView(preferView)", body)
        panel = (self.root / "src" / "system_explorer" / "assistant_panel.js").read_text(encoding="utf-8")
        self.assertIn("refreshAfterAssistantEdit(focusView)", panel)
        self.assertIn("data.view", panel)
        self.assertIn('.edge.refine', source)
        self.assertIn('.edge.trace', source)

    def _needs(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "process").mkdir(exist_ok=True)
        (folder / "stakeholder_needs.sysml").write_text(
            "package StakeholderNeeds {\n    requirement <'NEED-1'> Warm;\n}\n",
            encoding="utf-8",
        )
        return folder

    def _two_needs(self, folder):
        self._needs(folder)
        (folder / "stakeholder_needs.sysml").write_text(
            "package StakeholderNeeds {\n"
            "    requirement <'NEED-1'> Warm;\n"
            "    requirement <'NEED-2'> Steady;\n"
            "}\n",
            encoding="utf-8",
        )
        return folder

    def _register(self, folder, requirements, deferred=None):
        payload = {
            "system": "InfusionPump",
            "requirements": requirements,
            "deferred": deferred or [],
        }
        text = self.tool.dump_yaml(payload)
        (folder / "process" / "system_requirements.yaml").write_text(text, encoding="utf-8")


class ContextDiagramTests(unittest.TestCase):
    """Context diagram: people, systems, and places around the system of interest."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        path = cls.root / "methodology" / "context_diagram.py"
        spec = importlib.util.spec_from_file_location("context_diagram", path)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"

    def test_methodology_puts_the_context_after_the_stakeholders(self):
        methodology_id, activity = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(activity["id"], "define-system-context")
        self.assertEqual(activity["order"], 3)
        self.assertEqual(activity["reference"]["activity"], "CA28")
        self.assertEqual(
            activity["reference"]["tasks"],
            ["INCOSE-025", "INCOSE-027", "INCOSE-066", "INCOSE-071"],
        )
        self.assertEqual(
            [step["id"] for step in activity["method"]["steps"]],
            ["name-system", "list-outside", "interaction"],
        )
        self.assertIn("stakeholder list", activity["method"]["steps"][1]["text"])
        self.assertEqual(
            [kind["id"] for kind in activity["method"]["kinds"]],
            ["person", "system", "environment"],
        )
        self.assertEqual(
            [prompt["id"] for prompt in activity["method"]["prompts"]],
            ["power-data-material", "place"],
        )
        self.assertEqual(
            [rule["id"] for rule in activity["method"]["exit"]],
            ["has-system", "has-entity", "each-has-kind", "each-has-interaction"],
        )
        stakeholder_tool = _load_stakeholder_tool()
        _, stakeholder = stakeholder_tool.load_methodology(self.methodology)
        self.assertLess(stakeholder["order"], activity["order"])
        _, needs = stakeholder_tool.load_methodology(
            self.methodology, stakeholder_tool.NEEDS_ACTIVITY_ID
        )
        self.assertGreater(needs["order"], activity["order"])

    def test_check_example_is_done_and_does_not_write(self):
        watched = [
            self.example / "process" / "context.yaml",
            self.example / "process" / "context_state.yaml",
            self.example / "process" / "stakeholders.yaml",
            self.example / "process" / "stakeholders_state.yaml",
            self.example / "context.sysml",
            self.example / "stakeholders.sysml",
            self.example / "views" / "context.json",
        ]
        before = {path: path.read_bytes() for path in watched}
        result = self.tool.execute("check", self.example, self.methodology)
        self.assertEqual(result.code, 0)
        self.assertIn("Status: done", result.report)
        self.assertIn("Prompts (not required to finish):", result.report)
        self.assertIn("Who or what supplies power, data, or material?", result.report)
        self.assertIn("reuses Stakeholders", result.report)
        self.assertNotIn("Who maintains or disposes of it?", result.report)
        self.assertIn(
            "People not on the stakeholder list (does not block done):\n  - none\n",
            result.report,
        )
        self.assertEqual({path: path.read_bytes() for path in watched}, before)

    def test_apply_reproduces_the_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            shutil.copy(self.example / "stakeholders.sysml", folder / "stakeholders.sysml")
            for name in ("context.yaml", "stakeholders.yaml"):
                shutil.copy(
                    self.example / "process" / name,
                    folder / "process" / name,
                )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertIn(
                "Wrote context.sysml, views/context.json, process/context_state.yaml.",
                result.report,
            )
            for name in (
                "context.sysml",
                "views/context.json",
                "process/context_state.yaml",
            ):
                got = (folder / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                expected = (self.example / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(
                    _without_options(name, got), _without_options(name, expected), name)

    def test_example_parses_with_labelled_connections(self):
        names = ["stakeholders.sysml", "stakeholder_needs.sysml", "context.sysml"]
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names],
            names,
        )
        self.assertEqual(model["warnings"], [])
        ids = {node["id"] for node in model["nodes"]}
        self.assertIn("Stakeholders::InfusionPump", ids)
        self.assertIn("Context::PowerSupply", ids)
        # Every person on the context is on the stakeholder list, and is
        # defined there once.
        self.assertIn("Stakeholders::Nurse", ids)
        self.assertNotIn("Context::Nurse", ids)
        self.assertNotIn("Context::Surgeon", ids)
        self.assertNotIn("Context::InfusionPump", ids)
        by_name = {item["name"]: item for item in model["connections"]}
        self.assertEqual(by_name["setsTemperature"]["from"], "surgeon")
        self.assertEqual(by_name["setsTemperature"]["to"], "system")
        self.assertEqual(by_name["setsTemperature"]["doc"], "sets temperature (in).")
        self.assertEqual(by_name["receivesTheInfusion"]["from"], "system")
        self.assertEqual(by_name["receivesTheInfusion"]["to"], "patient")
        labels = {edge["label"] for edge in edges_of(model, "connector")}
        self.assertIn("sets temperature (in).", labels)
        self.assertIn("supplies power (in).", labels)
        self.assertIn("ambient heat (in).", labels)

    def test_system_sits_at_the_centroid(self):
        view = json.loads((self.example / "views" / "context.json").read_text(encoding="utf-8"))
        system = view["nodes"]["Stakeholders::InfusionPump"]
        others = [
            point for element_id, point in view["nodes"].items()
            if element_id != "Stakeholders::InfusionPump"
        ]
        self.assertGreaterEqual(len(others), 2)
        mean_x = sum(point["x"] for point in others) / len(others)
        mean_y = sum(point["y"] for point in others) / len(others)
        self.assertAlmostEqual(mean_x, system["x"], delta=1.5)
        self.assertAlmostEqual(mean_y, system["y"], delta=1.5)
        self.assertEqual(view["elements"][0], "Stakeholders::InfusionPump")
        self.assertNotIn("Context::SystemContext", view["elements"])
        self.assertIsNone(view["view"])

    def test_missing_kind_and_interaction_stay_open_and_still_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "InfusionPump",
                "purpose": "Delivers fluid.",
                "entities": [
                    {"name": "Nurse", "interaction": "starts the pump"},
                    {"name": "PowerSupply", "kind": "system"},
                ],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("Nurse has no kind.", result.report)
            self.assertIn("PowerSupply has no interaction line.", result.report)
            self.assertIn("Status: open", result.report)
            text = (folder / "context.sysml").read_text(encoding="utf-8")
            self.assertIn("part def InfusionPump", text)
            self.assertIn("part def Nurse :> ExternalEntity", text)
            self.assertIn("part def PowerSupply :> ExternalSystem", text)
            self.assertIn("connection startsThePump connect nurse to system", text)
            self.assertNotIn("connect powerSupply", text)
            self.assertTrue((folder / "views" / "context.json").is_file())

    def test_bad_kind_and_direction_write_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "InfusionPump",
                "purpose": "Delivers fluid.",
                "entities": [{
                    "name": "Nurse",
                    "kind": "robot",
                    "interaction": "starts the pump",
                    "direction": "sideways",
                }],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("Model files were not changed.", result.report)
            self.assertIn("not one of person, system, environment", result.report)
            self.assertFalse((folder / "context.sysml").exists())
            self.assertFalse((folder / "views" / "context.json").exists())

    def test_prompts_do_not_change_the_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "InfusionPump",
                "purpose": "Delivers fluid.",
                "entities": [{
                    "name": "PowerSupply",
                    "kind": "system",
                    "interaction": "supplies power",
                    "direction": "in",
                }],
            })
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Who or what supplies power, data, or material?", result.report)
            self.assertIn("Where is it used, stored, or transported?", result.report)
            self.assertNotIn("People not on the stakeholder list", result.report)
            self.assertFalse((folder / "context.sysml").exists())

    def test_a_person_who_is_not_a_stakeholder_is_reported_and_does_not_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            payload = {
                "system": "InfusionPump",
                "purpose": "Delivers fluid.",
                "entities": [
                    {"name": "Surgeon", "kind": "person", "interaction": "sets temperature"},
                    {"name": "Nurse", "kind": "person", "interaction": "starts the pump"},
                ],
            }
            self._register(folder, payload)
            first = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(first.code, 0)
            self.assertIn("There is no stakeholder list yet.", first.report)
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: InfusionPump\nstakeholders:\n  - name: Surgeon\n", encoding="utf-8"
            )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertIn("Status: done", result.report)
            self.assertIn(
                "People not on the stakeholder list (does not block done):\n"
                "  - Nurse is on the context and not on the stakeholder list.\n",
                result.report,
            )
            self.assertNotIn("Surgeon is on the context", result.report)
            state = self.tool.load_yaml_file(folder / "process" / "context_state.yaml")
            self.assertEqual(state["status"], "done")
            self.assertEqual(
                state["hints"],
                ["Nurse is on the context and not on the stakeholder list."],
            )

    def test_apply_leaves_other_views_and_keeps_positions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "views").mkdir(parents=True)
            other = folder / "views" / "other.json"
            other.write_text('{"version": 1, "name": "Other", "elements": []}\n', encoding="utf-8")
            default = folder / "views" / "default.json"
            default.write_text('{"version": 1, "name": "Default", "elements": ["keep"]}\n', encoding="utf-8")
            kept = folder / "views" / "context.json"
            kept.write_text(json.dumps({
                "version": 1,
                "name": "Old name",
                "description": "Old description",
                "elements": [],
                "nodes": {"Context::PowerSupply": {"x": 5, "y": 9}},
                "hiddenEdges": [["Context::PowerSupply", "Context::InfusionPump"]],
                "view": {"x": 3, "y": 4, "k": 2},
                "options": {"edgeLabels": False},
            }), encoding="utf-8")
            before_other = other.read_bytes()
            before_default = default.read_bytes()
            self._register(folder, {
                "system": "InfusionPump",
                "purpose": "Delivers fluid.",
                "entities": [{
                    "name": "PowerSupply",
                    "kind": "system",
                    "interaction": "supplies power",
                    "direction": "in",
                }],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertEqual(other.read_bytes(), before_other)
            self.assertEqual(default.read_bytes(), before_default)
            view = json.loads(kept.read_text(encoding="utf-8"))
            self.assertEqual(view["name"], "Old name")
            self.assertEqual(view["description"], "Old description")
            self.assertEqual(view["nodes"]["Context::PowerSupply"], {"x": 5, "y": 9})
            self.assertIn("Context::InfusionPump", view["nodes"])
            self.assertEqual(
                view["hiddenEdges"],
                [["Context::PowerSupply", "Context::InfusionPump"]],
            )
            self.assertEqual(view["view"], {"x": 3, "y": 4, "k": 2})
            self.assertEqual(view["options"], {"edgeLabels": False})

    def test_new_entity_follows_a_moved_system(self):
        # Spec 0041: when the team has moved the system, a new entity goes
        # on the circle around where the system is now.
        register = {
            "system": "InfusionPump",
            "purpose": "Delivers fluid.",
            "entities": [
                {"name": "PowerSupply", "kind": "system", "direction": "in",
                 "interaction": "supplies power"},
                {"name": "Pharmacy", "kind": "system", "direction": "in",
                 "interaction": "sends the orders"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp)
            self._register(fresh, register)
            self.assertEqual(self.tool.execute("apply", fresh, self.methodology).code, 0)
            default = json.loads((fresh / "views" / "context.json").read_text(
                encoding="utf-8"))["nodes"]
        system_id = "Context::InfusionPump"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "views").mkdir(parents=True)
            moved = {"x": default[system_id]["x"] + 300, "y": default[system_id]["y"] - 40}
            (folder / "views" / "context.json").write_text(json.dumps({
                "version": 1, "name": "Context", "elements": [],
                "nodes": {system_id: moved, "Context::PowerSupply": {"x": 5, "y": 9}},
            }), encoding="utf-8")
            self._register(folder, register)
            self.assertEqual(self.tool.execute("apply", folder, self.methodology).code, 0)
            view = json.loads((folder / "views" / "context.json").read_text(encoding="utf-8"))
        self.assertEqual(view["nodes"][system_id], moved)
        self.assertEqual(view["nodes"]["Context::PowerSupply"], {"x": 5, "y": 9})
        self.assertEqual(view["nodes"]["Context::Pharmacy"], {
            "x": default["Context::Pharmacy"]["x"] + 300,
            "y": default["Context::Pharmacy"]["y"] - 40,
        })

    def test_stakeholder_apply_reuses_names_from_the_context_diagram(self):
        stakeholder = _load_stakeholder_tool()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            (folder / "context.sysml").write_text(
                "package Context {\n"
                "    part def InfusionPump {\n"
                "        doc /* Delivers fluid. */\n"
                "    }\n"
                "    part def Surgeon :> Person {\n"
                "        doc /* sets temperature (in). */\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: InfusionPump\n"
                "stakeholders:\n"
                "  - name: Surgeon\n"
                "    category: customer\n"
                "    description: Uses the device during the procedure.\n"
                "    needs:\n"
                "      - id: NEED-1\n"
                "        name: SetTargetTemperature\n"
                "        text: The surgeon needs to set the target temperature.\n"
                "  - name: NotifiedBody\n"
                "    category: regulatory\n"
                "    description: Reviews the technical file.\n"
                "    needs:\n"
                "      - id: NEED-2\n"
                "        name: ShownConformity\n"
                "        text: The notified body needs evidence of conformity.\n",
                encoding="utf-8",
            )
            result = stakeholder.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("private import Context::*;", text)
            self.assertNotIn("part def Surgeon", text)
            self.assertNotIn("part def InfusionPump", text)
            self.assertIn("part def NotifiedBody :> Regulatory", text)
            self.assertIn("part surgeon : Surgeon;", text)
            self.assertIn("part infusionPump : InfusionPump;", text)
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("private import Context::*;", needs)
            view = json.loads((folder / "views" / "stakeholders.json").read_text(encoding="utf-8"))
            self.assertIn("Context::Surgeon", view["elements"])
            self.assertNotIn("Stakeholders::Surgeon", view["elements"])
            self.assertNotIn("Context::InfusionPump", view["elements"])
            self.assertIn("Stakeholders::NotifiedBody", view["elements"])
            self.assertIn("StakeholderNeeds::SetTargetTemperature", view["elements"])

    def test_context_view_renders_the_boundary(self):
        if not EDGE:
            self.skipTest("Microsoft Edge not found; skipping rendering tests")
        stakeholders = (self.example / "stakeholders.sysml").read_text(encoding="utf-8")
        context = (self.example / "context.sysml").read_text(encoding="utf-8")
        view = json.loads((self.example / "views" / "context.json").read_text(encoding="utf-8"))
        srv = ServerFixture(
            text=stakeholders,
            extra=context,
            views={"context": view},
        )
        try:
            dom = dump_dom(srv.url + "/?view=context")
        finally:
            srv.close()
        self.assertIn(">Infusion pump</text>", dom)
        self.assertIn(">Surgeon</text>", dom)
        self.assertIn(">Operating room</text>", dom)
        self.assertIn('class="edge connector"', dom)
        self.assertIn("sets temperature", dom)

    def _register(self, folder, payload):
        path = folder / "process" / "context.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.tool.dump_yaml(payload), encoding="utf-8")


def _load_methodology_tool(file_name):
    path = Path(__file__).resolve().parents[1] / "methodology" / file_name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OperationalScenariosTests(unittest.TestCase):
    """Operational scenarios: the use-case activity diagrams, checked from the model."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.tool = _load_methodology_tool("operational_scenarios.py")
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"

    def test_methodology_places_scenarios_between_context_and_needs(self):
        methodology_id, activity = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(activity["id"], "define-operational-scenarios")
        self.assertEqual(activity["order"], 4)
        self.assertEqual(activity["reference"]["activity"], "CA04")
        self.assertEqual(activity["reference"]["tasks"],
                         ["INCOSE-023", "INCOSE-024", "INCOSE-026", "INCOSE-028"])
        self.assertIn("pp. 361-362", activity["methods"][0]["source"])
        self.assertIn("given there for services", activity["methods"][0]["source"])
        self.assertEqual(
            [rule["id"] for rule in activity["method"]["exit"]],
            ["has-scenario", "each-step-has-performer", "steps-are-ordered"],
        )
        # The register belongs to the second method only (spec 0076).
        self.assertEqual(activity["register"], "process/life_cycle_concepts.yaml")

    # Spec 0076: the second method, Operational and other life cycle concepts.

    LIFE_CYCLE = (
        "stages:\n"
        "  - stage: operation\n"
        "    scenarios:\n"
        "      - DeliverInfusion\n"
        "  - stage: transition\n"
        "    not_relevant: Delivered ready to use.\n"
        "  - stage: maintenance\n"
        "    not_relevant: The service organization of the maker does it.\n"
        "  - stage: disposal\n"
        "    not_relevant: Returned to the maker.\n"
        "usability:\n"
        "  - performer: Surgeon\n"
        "    skills: Knows the target temperature of the procedure.\n"
        "  - performer: Nurse\n"
        "    skills: Knows the infusion protocol.\n"
        "    pitfalls: Stopping late.\n"
        "constraints:\n"
        "  - text: Runs on the 230 V hospital supply.\n"
        "    source: Hospital\n"
        "operational_concept: The surgeon sets the temperature and the nurse runs the infusion.\n"
    )

    def _example_copy(self, tmp):
        folder = Path(tmp)
        for name in ("stakeholders.sysml", "context.sysml", "scenarios.sysml"):
            shutil.copy(self.example / name, folder / name)
        (folder / "process").mkdir()
        for name in ("stakeholders.yaml", "context.yaml"):
            shutil.copy(self.example / "process" / name, folder / "process" / name)
        return folder

    def test_second_method_extends_the_process_flow_with_the_life_cycle(self):
        _id, activity = self.tool.load_methodology(self.methodology)
        methods = activity["methods"]
        self.assertEqual([m["id"] for m in methods], ["process-flow", "life-cycle-concepts"])
        second = methods[1]
        self.assertEqual(second["extends"], "process-flow")
        self.assertIn("p. 108", second["source"])
        self.assertIn("tool's own", second["source"])
        self.assertEqual(
            [stage["id"] for stage in second["stages"]],
            ["transition", "operation", "maintenance", "disposal"])
        self.assertEqual(
            [rule["id"] for rule in second["exit"]],
            ["each-stage-considered", "each-person-has-usability",
             "constraints-listed", "has-operational-concept"])

    def test_second_method_is_open_until_the_register_is_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._example_copy(tmp)
            result = self.tool.execute("check", folder, self.methodology, "life-cycle-concepts")
            self.assertEqual(result.code, 2)
            self.assertIn("process/life_cycle_concepts.yaml does not exist yet.", result.report)
            register = folder / "process" / "life_cycle_concepts.yaml"
            register.write_text(
                "stages:\n  - stage: operation\n    scenarios:\n      - DeliverInfusion\n"
                "usability:\n  - performer: Nurse\n    skills: Knows the protocol.\n",
                encoding="utf-8")
            result = self.tool.execute("apply", folder, self.methodology, "life-cycle-concepts")
            self.assertEqual(result.code, 2)
            self.assertIn("Disposal (taking out of service): no scenario and no reason yet.",
                          result.report)
            # The system of the context does a step and is not a person.
            self.assertIn("Surgeon has no note on what they must know", result.report)
            self.assertNotIn("InfusionPump has no note", result.report)
            self.assertIn("No constraint is listed", result.report)
            self.assertIn("The operational concept is not written yet.", result.report)
            register.write_text(self.LIFE_CYCLE, encoding="utf-8")
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("Operation (use): DeliverInfusion", result.report)
            self.assertIn("Constraint: Runs on the 230 V hospital supply. (from Hospital)",
                          result.report)
            state = self.tool._sa().load_yaml_file(folder / "process" / "scenarios_state.yaml")
            self.assertEqual(state["method"], "life-cycle-concepts")
            self.assertEqual(state["status"], "done")
            self.assertEqual(state["life_cycle"]["stages"]["operation"], ["DeliverInfusion"])
            self.assertTrue(state["life_cycle"]["operational_concept"])
            # Back to the default method: the register is kept, its rules dropped.
            back = self.tool.execute("apply", folder, self.methodology, "process-flow")
            self.assertEqual(back.code, 0)
            self.assertTrue(register.is_file())

    def test_a_register_that_names_what_is_not_in_the_model_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._example_copy(tmp)
            errors = self.tool.validate_register({
                "stages": [
                    {"stage": "production", "scenarios": ["DeliverInfusion"]},
                    {"stage": "operation", "scenarios": ["CleanPump"]},
                    {"stage": "disposal"},
                ],
                "usability": [{"performer": "Visitor", "skills": "x"}],
                "constraints": [{"text": "Costs under 500 euros."}],
                "no_constraints": "None.",
                "risks": [],
            }, folder, self.methodology)
            joined = "\n".join(errors)
            self.assertIn("Unknown entry 'risks'", joined)
            self.assertIn("Unknown stage 'production'", joined)
            self.assertIn("CleanPump (stage operation) is not a use case in the model", joined)
            self.assertIn("The stage disposal needs scenarios, or a reason", joined)
            self.assertIn("Visitor does no step in a scenario", joined)
            self.assertIn("lists constraints and says there are none", joined)
            (folder / "process" / "life_cycle_concepts.yaml").write_text(
                "stages:\n  - stage: production\n    not_relevant: x\n", encoding="utf-8")
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("is not valid", result.report)

    def test_check_example_is_done_and_does_not_write(self):
        watched = [
            self.example / "scenarios.sysml",
            self.example / "process" / "scenarios_state.yaml",
        ]
        before = {path: path.read_bytes() for path in watched}
        result = self.tool.execute("check", self.example, self.methodology)
        self.assertEqual(result.code, 0)
        self.assertIn("Define operational scenarios is done.", result.report)
        self.assertIn("DeliverInfusion — 4 steps — Surgeon, Nurse, InfusionPump", result.report)
        self.assertIn("Performers not on a list (does not block done):\n  - none\n", result.report)
        self.assertIn("apply would write process/scenarios_state.yaml.", result.report)
        self.assertEqual({path: path.read_bytes() for path in watched}, before)

    def test_apply_reproduces_the_example_state_and_leaves_the_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("stakeholders.sysml", "context.sysml", "scenarios.sysml"):
                shutil.copy(self.example / name, folder / name)
            (folder / "process").mkdir()
            for name in ("stakeholders.yaml", "context.yaml"):
                shutil.copy(self.example / "process" / name, folder / "process" / name)
            model_before = (folder / "scenarios.sysml").read_bytes()
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            # The state, and the activity view the explorer draws the use
            # case in (it had none in this folder).
            self.assertIn(
                "Wrote process/scenarios_state.yaml, views/activity-deliverinfusion.json.",
                result.report)
            self.assertEqual((folder / "scenarios.sysml").read_bytes(), model_before)
            view = json.loads((folder / "views" / "activity-deliverinfusion.json")
                              .read_text(encoding="utf-8"))
            self.assertEqual(
                (view["kind"], view["activityOwner"], view["name"]),
                ("activity", "Scenarios::DeliverInfusion", "Activity — DeliverInfusion"))
            again = self.tool.execute("apply", folder, self.methodology)
            self.assertIn("Wrote process/scenarios_state.yaml.", again.report)
            got = (folder / "process" / "scenarios_state.yaml").read_text(encoding="utf-8")
            expected = (self.example / "process" / "scenarios_state.yaml").read_text(encoding="utf-8")
            self.assertEqual(got.replace("\r\n", "\n"), expected.replace("\r\n", "\n"))
            self.assertNotIn("handovers", got)

    def test_empty_folder_is_open_and_check_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("The model has no use case with steps.", result.report)
            self.assertNotIn("Performers not on a list", result.report)
            self.assertEqual(list(folder.iterdir()), [])

    def test_a_step_without_a_performer_or_an_order_keeps_it_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: GreenhouseBox\nstakeholders:\n  - name: Gardener\n",
                encoding="utf-8",
            )
            (folder / "uses.sysml").write_text(
                "package Uses {\n"
                "    part def Gardener;\n"
                "    part def Visitor;\n"
                "    use case def GrowSeedlings {\n"
                "        actor gardener : Gardener {\n"
                "            perform 'Set Temperature';\n"
                "        }\n"
                "        actor visitor : Visitor {\n"
                "            perform 'Look In';\n"
                "        }\n"
                "        action 'Set Temperature';\n"
                "        action 'Look In';\n"
                "        action 'Close Lid';\n"
                "        first start then 'Set Temperature';\n"
                "        first 'Set Temperature' then 'Close Lid';\n"
                "        first 'Close Lid' then done;\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("GrowSeedlings: 'Close Lid' has nobody who does it.", result.report)
            self.assertIn(
                "GrowSeedlings: 'Look In' is not connected to the steps before and after it.",
                result.report,
            )
            self.assertIn(
                "Visitor does a step and is neither on the stakeholder list nor on the context.",
                result.report,
            )
            self.assertNotIn("Gardener does a step", result.report)
            state = self.tool._sa().load_yaml_file(folder / "process" / "scenarios_state.yaml")
            self.assertEqual(state["status"], "open")
            unmet = [rule["id"] for rule in state["exit"] if not rule["met"]]
            self.assertEqual(unmet, ["each-step-has-performer", "steps-are-ordered"])

    def test_a_new_use_case_is_not_written_into_a_generated_file(self):
        from system_explorer.activity_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("stakeholders.sysml", "context.sysml"):
                shutil.copy(self.example / name, folder / name)
            before = {
                name: (folder / name).read_bytes()
                for name in ("stakeholders.sysml", "context.sysml")
            }
            result = apply_edit(folder, {
                "op": "add-activity", "name": "CleanPump", "actors": ["Nurse"],
            })
            self.assertEqual(result["files"], ["scenarios.sysml"])
            for name, data in before.items():
                self.assertEqual((folder / name).read_bytes(), data, name)
            text = (folder / "scenarios.sysml").read_text(encoding="utf-8")
            self.assertIn("package Scenarios {", text)
            self.assertIn("private import Context::*;", text)
            self.assertIn("private import Stakeholders::*;", text)
            self.assertIn("use case def CleanPump {", text)
            # The next use case goes to the same file, which no script generates.
            again = apply_edit(folder, {"op": "add-activity", "name": "StorePump"})
            self.assertEqual(again["files"], ["scenarios.sysml"])
            # A folder with a hand-written file keeps the old behaviour.
            hand = folder / "sub"
            hand.mkdir()
            (hand / "Model.sysml").write_text("package Model {\n}\n", encoding="utf-8")
            kept = apply_edit(hand, {"op": "add-activity", "name": "CleanPump"})
            self.assertEqual(kept["files"], ["Model.sysml"])


class CompetitiveBenchmarkingTests(unittest.TestCase):
    """Benchmark competitive products (specs 0042, 0093): a list of products, no scores."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.tool = _load_methodology_tool("competitive_benchmarking.py")
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"

    def _folder(self, tmp):
        """A model folder with the stakeholders of the worked example, and no needs."""
        folder = Path(tmp)
        (folder / "process").mkdir()
        shutil.copy(self.example / "stakeholders.sysml", folder / "stakeholders.sysml")
        shutil.copy(self.example / "process" / "stakeholders.yaml",
                    folder / "process" / "stakeholders.yaml")
        return folder

    def _register(self, folder, text):
        (folder / "process" / "benchmark.yaml").write_text(text, encoding="utf-8")

    def test_methodology_declares_the_activity_last_and_optional(self):
        methodology_id, activity = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(activity["id"], "benchmark-competitive-products")
        # an optional addition after the core activities (spec 0059)
        self.assertEqual(activity["order"], 9)
        self.assertIs(activity["optional"], True)
        self.assertEqual(activity["reference"]["activity"], "CA02")
        self.assertEqual(activity["reference"]["supporting_steps"], ["PDD6-047"])
        self.assertIn("p. 99", activity["methods"][0]["source"])
        # kept to a minimum: no scores, no needs as an input (spec 0093)
        self.assertEqual(activity["methods"][0]["id"], "competitor-list")
        self.assertNotIn("inputs", activity)
        self.assertEqual(
            [step["id"] for step in activity["method"]["steps"]], ["list", "learn"]
        )
        self.assertEqual(
            [rule["id"] for rule in activity["method"]["exit"]],
            ["has-product", "each-product-described", "each-product-has-lesson"],
        )
        self.assertNotIn("satisfaction", activity["method"])

    def test_check_example_is_done_and_does_not_write(self):
        watched = [
            self.example / "process" / "benchmark.yaml",
            self.example / "process" / "benchmark_state.yaml",
            self.example / "benchmark.sysml",
            self.example / "views" / "benchmark.json",
        ]
        before = {path: path.read_bytes() for path in watched}
        result = self.tool.execute("check", self.example, self.methodology)
        self.assertEqual(result.code, 0, result.report)
        self.assertIn("Status: done", result.report)
        self.assertEqual({path: path.read_bytes() for path in watched}, before)

    def test_apply_reproduces_the_example(self):
        result = self.tool.execute("check", self.example, self.methodology)
        for relative, text in result.files:
            expected = (self.example / relative).read_text(encoding="utf-8")
            self.assertEqual(text, expected, relative.as_posix())

    def test_example_benchmark_parses_without_warnings(self):
        names = ["stakeholders.sysml", "stakeholder_needs.sysml", "benchmark.sysml"]
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names], names
        )
        self.assertEqual(model["warnings"], [])
        nodes = {node["id"]: node for node in model["nodes"]}
        pump = nodes["CompetitiveBenchmarking::StandardInfusionPump"]
        self.assertIn("What we take from it:", pump["doc"])
        self.assertFalse(pump.get("attributes"))
        self.assertIn(
            ("CompetitiveBenchmarking::StandardInfusionPump",
             "CompetitiveBenchmarking::CompetingProduct"),
            {(edge["from"], edge["to"]) for edge in edges_of(model, "specialization")},
        )

    def test_missing_register_is_open_and_apply_writes_a_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._folder(tmp)
            result = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("Register: missing.", result.report)
            self.assertFalse((folder / "process" / "benchmark.yaml").exists())
            self.tool.execute("apply", folder, self.methodology)
            template = (folder / "process" / "benchmark.yaml").read_text(encoding="utf-8")
            self.assertIn("products: []", template)
            self.assertNotIn("rating", template)
            state = (folder / "process" / "benchmark_state.yaml").read_text(encoding="utf-8")
            self.assertIn("status: open", state)
            self.assertFalse((folder / "benchmark.sysml").exists())

    def test_open_until_every_product_has_a_lesson_and_done_without_needs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._folder(tmp)
            self.assertFalse((folder / "stakeholder_needs.sysml").exists())
            self._register(folder, (
                "products:\n"
                "  - name: PlainPump\n"
                "    description: A pump without temperature control.\n"
            ))
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2, result.report)
            self.assertIn("PlainPump has no note on what the team takes from it.",
                          result.report)
            text = (folder / "benchmark.sysml").read_text(encoding="utf-8")
            self.assertIn("part def PlainPump :> CompetingProduct", text)
            self._register(folder, (
                "products:\n"
                "  - name: PlainPump\n"
                "    description: A pump without temperature control.\n"
                "    lesson: Its stop is the standard to match.\n"
            ))
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("Status: done", result.report)

    def test_ratings_in_an_older_register_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._folder(tmp)
            self._register(folder, (
                "products:\n"
                "  - name: PlainPump\n"
                "    description: A pump without temperature control.\n"
                "    lesson: Its stop is the standard to match.\n"
                "    ratings:\n"
                "      NEED-1: 9\n"
            ))
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("Ratings were ignored for PlainPump", result.report)
            text = (folder / "benchmark.sysml").read_text(encoding="utf-8")
            self.assertNotIn("attribute", text)
            self.assertNotIn("satisfies", text)

    def test_a_bad_register_is_refused_and_nothing_is_written(self):
        cases = {
            "products:\n  - name: Surgeon\n":
                "product name 'Surgeon' is already used in the model",
            "products:\n  - name: plainPump\n": "name must be UpperCamelCase",
            "products:\n  - name: PlainPump\n  - name: PlainPump\n":
                "duplicate product 'PlainPump'",
        }
        for text, message in cases.items():
            with tempfile.TemporaryDirectory() as tmp:
                folder = self._folder(tmp)
                self._register(folder, text)
                result = self.tool.execute("apply", folder, self.methodology)
                self.assertEqual(result.code, 1, text)
                self.assertIn(message, result.report)
                self.assertFalse((folder / "benchmark.sysml").exists())
                self.assertFalse((folder / "process" / "benchmark_state.yaml").exists())

    def test_apply_keeps_the_positions_the_team_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._folder(tmp)
            shutil.copy(self.example / "process" / "benchmark.yaml",
                        folder / "process" / "benchmark.yaml")
            self.tool.execute("apply", folder, self.methodology)
            path = folder / "views" / "benchmark.json"
            view = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(view["name"], "Competitive benchmark")
            moved = "CompetitiveBenchmarking::GravityDripWithWarmer"
            view["nodes"][moved] = {"x": 900, "y": 15}
            path.write_text(json.dumps(view), encoding="utf-8")
            self.tool.execute("apply", folder, self.methodology)
            again = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(again["nodes"][moved], {"x": 900, "y": 15})

    def test_the_assistant_writes_the_benchmark_without_scores(self):
        from assistant.activities import BY_ID
        from assistant.config import load_settings
        from assistant.tools import run_tool
        activity = BY_ID["benchmark-competitive-products"]
        item = activity.apply_schema["properties"]["products"]["items"]
        self.assertEqual(sorted(item["properties"]), ["description", "lesson", "name"])
        self.assertIn("Do not score or rate the products", activity.rules)
        self.assertNotIn("1 to 5", activity.offer)
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._folder(tmp)
            settings = load_settings(environ={
                "ASSISTANT_BASE_URL": "https://example.test/v1",
                "ASSISTANT_API_KEY": "sk-test-secret",
                "ASSISTANT_MODEL": "test-model",
                "MODEL_FOLDER": str(folder),
                "EXPLORER_URL": "http://127.0.0.1:9/",
            }, files={})
            product = {
                "name": "PlainPump",
                "description": "A pump without temperature control.",
                "lesson": "Its stop is the standard to match.",
            }
            refused = run_tool("benchmark_apply", {"products": [
                dict(product, name="Surgeon"),
            ]}, settings)
            self.assertIn("Register was not written.", refused)
            self.assertFalse((folder / "process" / "benchmark.yaml").exists())
            # a rating sent anyway is not saved
            done = run_tool("benchmark_apply", {"products": [
                dict(product, ratings=[{"need": "NEED-1", "rating": 3}]),
            ]}, settings)
            self.assertIn("Benchmark competitive products is done.", done)
            saved = (folder / "process" / "benchmark.yaml").read_text(encoding="utf-8")
            self.assertIn("Its stop is the standard to match.", saved)
            self.assertNotIn("rating", saved)
            self.assertIn("Status: done", run_tool("benchmark_check", {}, settings))


class SystemArchitectureTests(unittest.TestCase):
    """Decompose the system and Define the interfaces: one register, two activities."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.tool = _load_methodology_tool("system_architecture.py")
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"
        cls.INTERFACES = cls.tool.INTERFACES_ID

    def _register(self, folder, payload):
        path = folder / "process" / "architecture.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.tool.dump_yaml(payload), encoding="utf-8")

    def _context(self, folder, entities):
        path = folder / "process" / "context.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.tool.dump_yaml({
            "system": "GreenhouseBox", "purpose": "Keeps seedlings warm.",
            "entities": entities,
        }), encoding="utf-8")

    def test_each_activity_names_one_consolidated_activity_of_its_own(self):
        import yaml

        declared = yaml.safe_load(self.methodology.read_text(encoding="utf-8"))
        references = {a["id"]: a["reference"] for a in declared["activities"]}
        self.assertEqual(
            {activity: reference.get("activity")
             for activity, reference in references.items()},
            {
                # spec 0083: names none; what it records is excluded by EC1
                "describe-the-project": None,
                "identify-stakeholders": "CA03",
                "define-system-context": "CA28",
                "define-operational-scenarios": "CA04",
                "define-stakeholder-needs": "CA05",
                "benchmark-competitive-products": "CA02",
                "define-system-requirements": "CA06",
                "decompose-the-system": "CA29",
                "define-the-interfaces": "CA30",
            },
        )
        for activity, reference in references.items():
            self.assertNotIn("also", reference, activity)
        # Rules version 6 (spec 0043), still in rules version 8 (spec 0075): PDD6-M33 is not in the repository.
        self.assertNotIn("supporting_method", references["define-operational-scenarios"])
        self.assertNotIn("supporting_steps", references["define-operational-scenarios"])
        self.assertEqual(references["benchmark-competitive-products"]["supporting_method"], "PDD6-M11")
        self.assertEqual(references["benchmark-competitive-products"]["supporting_steps"], ["PDD6-047"])

    def test_methodology_declares_the_two_activities_last(self):
        methodology_id, chunks = self.tool.load_methodology(self.methodology)
        self.assertEqual(methodology_id, "product-development")
        self.assertEqual(chunks["id"], "decompose-the-system")
        self.assertEqual(chunks["order"], 7)
        self.assertEqual(chunks["reference"]["activity"], "CA29")
        self.assertEqual(chunks["reference"]["steps"], ["PDD6-079", "PDD6-080"])
        self.assertIn("pp. 193-196", chunks["methods"][0]["source"])
        self.assertEqual(
            [rule["id"] for rule in chunks["method"]["exit"]],
            ["has-subsystems", "each-part-described"],
        )
        _, interfaces = self.tool.load_methodology(self.methodology, self.INTERFACES)
        self.assertEqual(interfaces["id"], "define-the-interfaces")
        self.assertEqual(interfaces["order"], 8)
        self.assertEqual(interfaces["reference"]["activity"], "CA30")
        self.assertEqual(interfaces["reference"]["tasks"], ["INCOSE-082", "INCOSE-103"])
        self.assertEqual(interfaces["reference"]["steps"], ["PDD6-082"])
        self.assertIn("p. 198", interfaces["methods"][0]["source"])
        self.assertEqual(interfaces["register"], chunks["register"])
        self.assertEqual(
            [rule["id"] for rule in interfaces["method"]["exit"]],
            ["each-subsystem-connected", "each-context-interaction-assigned"],
        )

    def test_check_example_is_done_and_does_not_write(self):
        watched = [
            self.example / name for name in (
                "architecture.sysml",
                "process/architecture.yaml",
                "process/decomposition_state.yaml",
                "process/interfaces_state.yaml",
                "views/decomposition.json",
                "views/interconnections.json",
            )
        ]
        before = {path: path.read_bytes() for path in watched}
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.tool.main(["check", str(self.example)])
        report = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Decompose the system is done.", report)
        self.assertIn("Subsystems: 5", report)
        self.assertIn(
            "Requirement coverage (does not block done):\n"
            "  - PowerUnit covers no system requirement.\n",
            report,
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.tool.main(["check", str(self.example), "--activity", "interfaces"])
        report = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Define the interfaces is done.", report)
        self.assertIn("Interfaces: 14", report)
        self.assertIn("FluidPath -> Patient — Temperature-controlled fluid (material). — outside", report)
        self.assertIn(
            "ThermalUnit -> OperatorPanel — Heat from the heat exchanger (energy, incidental). — inside",
            report,
        )
        self.assertNotIn("Requirement coverage", report)
        self.assertEqual({path: path.read_bytes() for path in watched}, before)

    def test_a_chunk_cannot_take_the_name_of_a_need(self):
        """Spec 0067 (REQ-ACTV-027): a chunk named like a need made the
        need's derivation resolve to the chunk."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "stakeholder_needs.sysml").write_text(
                "package StakeholderNeeds {\n"
                "    requirement def StakeholderNeed;\n"
                "    requirement <'NEED-6'> RemoteSupport : StakeholderNeed {\n"
                "        doc /* Help from far away. */\n"
                "    }\n}\n", encoding="utf-8")
            chunk = lambda name: {"name": name, "description": f"The {name}."}
            self._register(folder, {"system": "GreenhouseBox", "chunks": [
                chunk("Heating"), chunk("RemoteSupport")]})
            refused = self.tool.execute("apply", folder, self.methodology)
            self.assertNotEqual(refused.code, 0)
            self.assertIn(
                "the name 'RemoteSupport' is already a requirement in package "
                "StakeholderNeeds: choose another name, such as RemoteSupportModule",
                refused.report)
            self.assertEqual(refused.files, [])
            self._register(folder, {"system": "GreenhouseBox", "chunks": [
                chunk("Heating"), chunk("RemoteSupportModule")]})
            self.assertEqual(self.tool.execute("apply", folder, self.methodology).code, 0)

    def test_subsystems_hold_their_components(self):
        """Spec 0069 (REQ-ACTV-028): the register lists subsystems, each
        with its components; a component is a part of its subsystem."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {"system": "GreenhouseBox", "subsystems": [
                {"name": "Heating", "description": "Keeps the box warm.",
                 "requirements": [], "components": [
                     {"name": "Heater", "description": "Turns power into heat."},
                     {"name": "Fan", "description": "Moves the air.", "components": [
                         {"name": "FanMotor", "description": "Turns the fan."}]},
                     "a thermostat",
                 ]},
                {"name": "Housing", "description": "Holds the seedlings."},
            ]})
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            self.assertIn("Subsystems: 2, components: 3", result.report)
            self.assertIn("\n    Heater — Turns power into heat.", result.report)
            self.assertIn("\n      FanMotor — Turns the fan.", result.report)
            files = {str(k).replace("\\", "/"): v for k, v in result.files}
            text = files["architecture.sysml"]
            heating = text.split("part def Heating {")[1].split("}")[0]
            self.assertIn("part heater : Heater;", heating)
            self.assertIn("part fan : Fan;", heating)
            self.assertIn("Components not modeled yet: a thermostat.", heating)
            self.assertIn("part fanMotor : FanMotor;", text.split("part def Fan {")[1].split("}")[0])
            whole = text.split("part def GreenhouseBoxArchitecture")[1]
            self.assertIn("part heating : Heating;", whole)
            self.assertNotIn("part fan : Fan;", whole)
            state = self.tool.load_yaml(files["process/decomposition_state.yaml"])
            self.assertEqual([s["name"] for s in state["subsystems"]], ["Heating", "Housing"])
            self.assertEqual([c["name"] for c in state["subsystems"][0]["components"]],
                             ["Heater", "Fan"])
            # one subsystem is not a decomposition, however many components
            self._register(folder, {"system": "GreenhouseBox", "subsystems": [
                {"name": "Heating", "description": "Keeps the box warm.", "components": [
                    {"name": "Heater", "description": "Turns power into heat."}]}]})
            self.assertIn("The register has one subsystem.",
                          self.tool.execute("check", folder, self.methodology).report)
            # a component listed twice, or both keys, is refused
            self._register(folder, {"system": "GreenhouseBox", "subsystems": [
                {"name": "Heating", "description": "x.", "components": [
                    {"name": "Fan", "description": "y."}]},
                {"name": "Fan", "description": "z."}]})
            self.assertIn("'Fan' is listed twice",
                          self.tool.execute("check", folder, self.methodology).report)
            self._register(folder, {"system": "GreenhouseBox", "subsystems": [], "chunks": []})
            self.assertIn("both subsystems and chunks",
                          self.tool.execute("check", folder, self.methodology).report)

    def test_an_element_that_is_a_chunk_is_a_part_of_its_chunk(self):
        """Spec 0066 (REQ-ACTV-026): VacuumMotor listed under CleaningMechanism, and as a
        chunk of its own, is a part of CleaningMechanism and is drawn
        below it; no box lands on another."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            chunk = lambda name, *elements: {
                "name": name, "description": f"The {name}.", "elements": list(elements)}
            self._register(folder, {
                "system": "GreenhouseBox",
                "chunks": [
                    chunk("Heating", "Heater", "Fan", "a thermostat"),
                    chunk("Heater"), chunk("Fan"), chunk("Housing"),
                ],
                "interfaces": [{"from": "Fan", "to": "Housing", "item": "Warm air"}],
            })
            # an old view whose kept position sits where a new box would go
            (folder / "views").mkdir()
            (folder / "views" / "decomposition.json").write_text(json.dumps({
                "elements": [], "nodes": {"Architecture::Housing": {"x": 60, "y": 700}},
            }), encoding="utf-8")
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0, result.report)
            for relative, text in result.files:
                (folder / relative).parent.mkdir(parents=True, exist_ok=True)
                (folder / relative).write_text(text, encoding="utf-8")
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            heating = text.split("part def Heating {")[1].split("}")[0]
            self.assertIn("part heater : Heater;", heating)
            self.assertIn("part fan : Fan;", heating)
            self.assertIn("Components not modeled yet: a thermostat.", heating)
            whole = text.split("part def GreenhouseBoxArchitecture")[1]
            self.assertIn("part heating : Heating;", whole)
            self.assertIn("part housing : Housing;", whole)
            self.assertNotIn("part heater : Heater;", whole)
            model, _ = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            view = json.loads((folder / "views" / "decomposition.json").read_text(encoding="utf-8"))
            nodes = view["nodes"]
            self.assertEqual(len(view["elements"]), 5)
            self.assertEqual(nodes["Architecture::Housing"], {"x": 60, "y": 700})
            self.assertEqual(nodes["Architecture::Heater"]["y"],
                             nodes["Architecture::Fan"]["y"])
            self.assertGreater(nodes["Architecture::Heater"]["y"],
                               nodes["Architecture::Heating"]["y"])
            spots = list(nodes.values())
            for i, a in enumerate(spots):
                for b in spots[i + 1:]:
                    self.assertFalse(abs(a["x"] - b["x"]) < self.tool.BOX_W
                                     and abs(a["y"] - b["y"]) < self.tool.BOX_H, (a, b))
            # an interface to a nested chunk names its path in the whole
            # (still open: not every chunk has an interface yet)
            wired = self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            text = dict((str(k).replace("\\", "/"), v) for k, v in wired.files)[
                "architecture.sysml"]
            self.assertIn("connect heating.fan to housing", text)
            # an element in two chunks, or a chunk inside itself, is refused
            self._register(folder, {"system": "GreenhouseBox", "chunks": [
                chunk("Heating", "Fan"), chunk("Cooling", "Fan"), chunk("Fan")]})
            refused = self.tool.execute("apply", folder, self.methodology)
            self.assertNotEqual(refused.code, 0)
            self.assertIn("'Fan' is a component of both 'Heating' and 'Cooling'", refused.report)
            self._register(folder, {"system": "GreenhouseBox", "chunks": [
                chunk("Heating", "Fan"), chunk("Fan", "Heating")]})
            refused = self.tool.execute("apply", folder, self.methodology)
            self.assertIn("is inside itself", refused.report)

    def test_apply_reproduces_the_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            for name in ("stakeholders.sysml", "system_requirements.sysml"):
                shutil.copy(self.example / name, folder / name)
            for name in ("architecture.yaml", "context.yaml"):
                shutil.copy(self.example / "process" / name, folder / "process" / name)
            first = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(first.code, 0)
            self.assertIn(
                "Wrote architecture.sysml, views/decomposition.json, "
                "process/decomposition_state.yaml.",
                first.report,
            )
            second = self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(second.code, 0)
            self.assertIn(
                "Wrote architecture.sysml, views/interconnections.json, "
                "process/interfaces_state.yaml.",
                second.report,
            )
            for name in (
                "architecture.sysml",
                "views/decomposition.json",
                "views/interconnections.json",
                "process/decomposition_state.yaml",
                "process/interfaces_state.yaml",
            ):
                got = (folder / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                expected = (self.example / name).read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(
                    _without_options(name, got), _without_options(name, expected), name)

    def test_example_parses_with_parts_and_labelled_connections(self):
        # the chunks satisfy requirements (spec 0088), which derive from needs
        names = ["stakeholders.sysml", "stakeholder_needs.sysml",
                 "system_requirements.sysml", "architecture.sysml"]
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names],
            names,
        )
        self.assertEqual(model["warnings"], [])
        specs = {
            (e["from"], e["to"]) for e in edges_of(model, "specialization")
        }
        self.assertIn(
            ("Architecture::InfusionPumpArchitecture", "Stakeholders::InfusionPump"), specs
        )
        parts = {
            (e["from"], e["to"], e["label"])
            for e in edges_of(model, "composition") if e["label"]
        }
        self.assertIn(
            ("Architecture::InfusionPumpArchitecture", "Architecture::FluidPath", "fluidPath"),
            parts,
        )
        wires = {
            (e["from"], e["to"], e["label"]) for e in edges_of(model, "connector")
        }
        self.assertIn(
            ("Architecture::FluidPath", "Architecture::ThermalUnit", "Fluid (material)."),
            wires,
        )
        # Something outside the system is not a connection.
        self.assertFalse(any("Patient" in end for a, b, _ in wires for end in (a, b)))
        # Spec 0092: the part's text is its description; the satisfy and the
        # register already hold what it covers and what crosses the boundary.
        doc = node(model, "FluidPath")["doc"]
        self.assertTrue(doc.startswith("Holds the fluid and moves it to the patient."), doc)
        self.assertNotIn("Covers:", doc)
        self.assertNotIn("Outside the system", doc)

    def test_covered_requirements_are_satisfied_and_traced(self):
        """Spec 0088: a part that covers a requirement satisfies it, so the
        Traceability view lists it with its line."""
        from system_explorer import traceability
        names = sorted(p.name for p in self.example.glob("*.sysml"))
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names],
            names,
        )
        self.assertFalse(
            [w for w in model["warnings"] if "unresolved" in str(w)], model["warnings"])
        short = {n["id"]: n.get("shortName") for n in model["nodes"]}
        satisfied = {
            (e["from"], short.get(e["to"])) for e in edges_of(model, "satisfy")
        }
        self.assertIn(("Architecture::Controller", "REQ-2"), satisfied)
        self.assertIn(("Architecture::FluidPath", "REQ-6"), satisfied)
        elements = traceability.columns(model)["elements"]
        self.assertIn("Architecture::Controller", elements)
        self.assertIn("Architecture::FluidPath", elements)
        # the architecture definition covers nothing and stays off the trace
        self.assertNotIn("Architecture::InfusionPumpArchitecture", elements)
        # without system_requirements.sysml there is nothing to satisfy
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "GreenhouseBox",
                "subsystems": [
                    {"name": "Heater", "description": "Warms the air.",
                     "requirements": ["REQ-1"]},
                    {"name": "Controller", "description": "Switches the heater.",
                     "requirements": ["REQ-1"]},
                ],
                "interfaces": [],
            })
            self.tool.execute("apply", folder, self.methodology)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            self.assertIn("Covers: REQ-1.", text)
            self.assertNotIn("satisfy", text)
            self.assertNotIn("SystemRequirements", text)

    def test_covered_requirements_are_satisfied_and_traced(self):
        """Spec 0088: a part that covers a requirement satisfies it, so the
        Traceability view lists it with its line."""
        from system_explorer import traceability
        names = sorted(p.name for p in self.example.glob("*.sysml"))
        model = parse_models(
            [(self.example / name).read_text(encoding="utf-8") for name in names],
            names,
        )
        self.assertFalse(
            [w for w in model["warnings"] if "unresolved" in str(w)], model["warnings"])
        short = {n["id"]: n.get("shortName") for n in model["nodes"]}
        satisfied = {
            (e["from"], short.get(e["to"])) for e in edges_of(model, "satisfy")
        }
        self.assertIn(("Architecture::Controller", "REQ-2"), satisfied)
        self.assertIn(("Architecture::FluidPath", "REQ-6"), satisfied)
        elements = traceability.columns(model)["elements"]
        self.assertIn("Architecture::Controller", elements)
        self.assertIn("Architecture::FluidPath", elements)
        # the architecture definition covers nothing and stays off the trace
        self.assertNotIn("Architecture::InfusionPumpArchitecture", elements)
        # without system_requirements.sysml there is nothing to satisfy
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "GreenhouseBox",
                "subsystems": [
                    {"name": "Heater", "description": "Warms the air.",
                     "requirements": ["REQ-1"]},
                    {"name": "Controller", "description": "Switches the heater.",
                     "requirements": ["REQ-1"]},
                ],
                "interfaces": [],
            })
            self.tool.execute("apply", folder, self.methodology)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            self.assertIn("Covers: REQ-1.", text)
            self.assertNotIn("satisfy", text)
            self.assertNotIn("SystemRequirements", text)

    def test_one_chunk_or_no_description_stays_open_and_still_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "GreenhouseBox",
                "chunks": [{"name": "Heater", "description": ""}],
                "interfaces": [],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 2)
            self.assertIn("The register has one subsystem. A decomposition has at least 2.", result.report)
            self.assertIn("Heater has no description.", result.report)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            # No other file names the system, so this one defines it.
            self.assertIn("part def GreenhouseBox {", text)
            self.assertIn("part def GreenhouseBoxArchitecture :> GreenhouseBox {", text)
            self.assertIn("doc /* Description: not set. */", text)
            state = self.tool.load_yaml_file(folder / "process" / "decomposition_state.yaml")
            self.assertEqual(state["status"], "open")

    def test_bad_register_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "stakeholders.sysml").write_text(
                "package Stakeholders {\n    part def GreenhouseBox;\n    part def Gardener;\n}\n",
                encoding="utf-8",
            )
            (folder / "system_requirements.sysml").write_text(
                "package SystemRequirements {\n    requirement <'REQ-1'> Hold;\n}\n",
                encoding="utf-8",
            )
            self._context(folder, [
                {"name": "Gardener", "kind": "person", "interaction": "sets the temperature"},
            ])
            self._register(folder, {
                "system": "GreenhouseBox",
                "chunks": [
                    {"name": "Heater", "description": "Warms the air.", "requirements": ["REQ-9"]},
                    {"name": "Gardener", "description": "Not a chunk."},
                    {"name": "heater2", "description": "Bad name."},
                ],
                "interfaces": [
                    {"from": "Heater", "to": "Fan", "item": "Air"},
                    {"from": "Heater", "to": "Heater", "item": "Loop"},
                    {"from": "Heater", "to": "Gardener", "item": "Warmth", "kind": "sound"},
                ],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 1)
            self.assertIn("Model files were not changed.", result.report)
            self.assertIn("'REQ-9' is not a requirement in system_requirements.sysml", result.report)
            self.assertIn("the name 'Gardener' is already a part def in package Stakeholders", result.report)
            self.assertIn("chunks[2].name must be UpperCamelCase", result.report)
            self.assertIn("'Fan' is neither a subsystem, a component, nor a name on the context", result.report)
            self.assertIn("connects Heater to itself", result.report)
            self.assertIn(
                "kind 'sound' is not one of material, energy, signal, mechanical",
                result.report)
            self.assertFalse((folder / "architecture.sysml").exists())
            self.assertFalse((folder / "process" / "decomposition_state.yaml").exists())

    def test_mechanical_kind_is_written_and_matches_the_tool_schema(self):
        """Spec 0100 (REQ-ACTV-037): mechanical is a fourth kind, the same
        list in the register and in the assistant's tool."""
        from assistant.activities import ACTIVITIES
        act = next(a for a in ACTIVITIES if a.id == "define-the-interfaces")
        enum = (act.apply_schema["properties"]["interfaces"]["items"]
                ["properties"]["kind"]["enum"])
        self.assertEqual(tuple(enum), self.tool.KINDS)
        self.assertEqual(self.tool.KINDS,
                         ("material", "energy", "signal", "mechanical"))
        self.assertIn("every part it holds", act.rules)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "GreenhouseBox",
                "subsystems": [
                    {"name": "Frame", "description": "Holds the parts."},
                    {"name": "Motor", "description": "Drives the wheel."},
                ],
                "interfaces": [{
                    "from": "Frame", "to": "Motor",
                    "item": "Mounts the motor", "kind": "Mechanical",
                }],
            })
            result = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertIn("Mounts the motor (mechanical).", result.report)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            self.assertIn("doc /* Mounts the motor (mechanical). */", text)
            self._register(folder, {
                "system": "GreenhouseBox",
                "subsystems": [
                    {"name": "Frame", "description": "Holds the parts."},
                    {"name": "Motor", "description": "Drives the wheel."},
                ],
                "interfaces": [{
                    "from": "Frame", "to": "Motor",
                    "item": "Mounts the motor", "kind": "foo",
                }],
            })
            refused = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(refused.code, 1)
            self.assertIn(
                "kind 'foo' is not one of material, energy, signal, mechanical",
                refused.report)
            self.assertNotIn("foo", (folder / "architecture.sysml").read_text(
                encoding="utf-8"))

    def test_interconnections_view_lists_only_connected_chunks(self):
        """Spec 0074 (REQ-ACTV-029): a subsystem or component no connection
        touches is not on the interconnections view; with no connection
        yet, every one is."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._context(folder, [
                {"name": "Gardener", "kind": "person", "interaction": "sets the temperature"},
            ])
            payload = {
                "system": "GreenhouseBox",
                "chunks": [
                    {"name": "Heater", "description": "Warms the air."},
                    {"name": "Controller", "description": "Switches the heater."},
                    {"name": "Lid", "description": "Keeps the warm air in."},
                ],
                "interfaces": [],
            }
            view_path = folder / "views" / "interconnections.json"
            self._register(folder, payload)
            self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            view = json.loads(view_path.read_text(encoding="utf-8"))
            self.assertEqual(view["elements"], [
                "Architecture::Heater", "Architecture::Controller", "Architecture::Lid"])
            # Lid only meets something outside the system: no line, no box
            payload["interfaces"] = [
                {"from": "Controller", "to": "Heater", "item": "Switching signal"},
                {"from": "Gardener", "to": "Lid", "item": "Opening"},
            ]
            self._register(folder, payload)
            self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            view = json.loads(view_path.read_text(encoding="utf-8"))
            self.assertEqual(view["elements"],
                             ["Architecture::Heater", "Architecture::Controller"])
            self.assertEqual(set(view["nodes"]), set(view["elements"]))
            self.assertIn("part lid : Lid;",
                          (folder / "architecture.sysml").read_text(encoding="utf-8"))

    def test_interfaces_need_every_chunk_and_every_context_interaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._context(folder, [
                {"name": "Gardener", "kind": "person", "interaction": "sets the temperature"},
                {"name": "PottingBench", "kind": "environment", "interaction": "holds the box"},
            ])
            payload = {
                "system": "GreenhouseBox",
                "chunks": [
                    {"name": "Heater", "description": "Warms the air."},
                    {"name": "Controller", "description": "Switches the heater."},
                    {"name": "Lid", "description": "Keeps the warm air in."},
                ],
                "interfaces": [
                    {"from": "Controller", "to": "Heater", "item": "Switching signal"},
                    {"from": "Gardener", "to": "Controller", "item": "Target temperature"},
                ],
            }
            self._register(folder, payload)
            result = self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(result.code, 2)
            self.assertIn("Lid has no interface, and none of its components has one.", result.report)
            self.assertIn("No subsystem or component carries the interaction with PottingBench.", result.report)
            self.assertNotIn("interaction with Gardener", result.report)
            self.assertTrue((folder / "architecture.sysml").is_file())
            payload["interfaces"].append(
                {"from": "Lid", "to": "PottingBench", "item": "Weight of the box"}
            )
            self._register(folder, payload)
            result = self.tool.execute("apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(result.code, 0)
            state = self.tool.load_yaml_file(folder / "process" / "interfaces_state.yaml")
            self.assertEqual(state["status"], "done")
            self.assertTrue(state["interfaces"][2]["external"])

    def test_empty_context_does_not_finish_the_interfaces(self):
        """Spec 0097: no external entities does not meet the context rule.
        context: none does, when the team says the system has none. A
        context that names someone still has to be carried."""
        payload = {
            "system": "GreenhouseBox",
            "subsystems": [
                {"name": "Heater", "description": "Warms the air."},
                {"name": "Controller", "description": "Switches the heater."},
            ],
            "interfaces": [
                {"from": "Controller", "to": "Heater", "item": "Switching signal"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, payload)
            missing = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(missing.code, 2)
            self.assertIn("no external entities", missing.report)
            state = self.tool.load_yaml_file(
                folder / "process" / "interfaces_state.yaml")
            self.assertEqual(state["status"], "open")
            self._context(folder, [])
            empty = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(empty.code, 2)
            self.assertIn("no external entities", empty.report)
            self._context(folder, [
                {"name": "Gardener", "kind": "person",
                 "interaction": "sets the temperature"},
            ])
            payload["context"] = "none"
            self._register(folder, payload)
            blocked = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(blocked.code, 2)
            self.assertIn("interaction with Gardener", blocked.report)
            self._context(folder, [])
            done = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(done.code, 0, done.report)
            state = self.tool.load_yaml_file(
                folder / "process" / "interfaces_state.yaml")
            self.assertEqual(state["status"], "done")

    def test_nested_interfaces_are_edges_between_the_components(self):
        """Spec 0096: apply writes a path through the subsystem, and the
        parser draws that connection between the components on the view."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._register(folder, {
                "system": "GreenhouseBox",
                "context": "none",
                "subsystems": [
                    {"name": "Drive", "description": "Turns the wheel.",
                     "components": [
                         {"name": "TorqueSensor", "description": "Reads torque."},
                         {"name": "MotorController",
                          "description": "Drives the motor."},
                     ]},
                    {"name": "Power", "description": "Stores energy.",
                     "components": [
                         {"name": "BatteryPack", "description": "Holds the cells."},
                     ]},
                ],
                "interfaces": [
                    {"from": "TorqueSensor", "to": "MotorController",
                     "item": "Torque"},
                    {"from": "BatteryPack", "to": "MotorController",
                     "item": "Current"},
                ],
            })
            result = self.tool.execute(
                "apply", folder, self.methodology, self.INTERFACES)
            self.assertEqual(result.code, 0, result.report)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            self.assertIn(
                "connect drive.torqueSensor to drive.motorController", text)
            self.assertIn(
                "connect power.batteryPack to drive.motorController", text)
            model, _paths = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            type_edges = sorted(
                (e["from"], e["to"]) for e in edges_of(model, "connector")
                if e["from"].count("::") == 1 and e["to"].count("::") == 1
            )
            self.assertEqual(type_edges, [
                ("Architecture::BatteryPack", "Architecture::MotorController"),
                ("Architecture::TorqueSensor", "Architecture::MotorController"),
            ])
            view = json.loads(
                (folder / "views" / "interconnections.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(set(view["elements"]), {
                "Architecture::TorqueSensor",
                "Architecture::MotorController",
                "Architecture::BatteryPack",
            })

    def test_missing_register_check_writes_nothing_and_apply_creates_a_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._context(folder, [
                {"name": "Gardener", "kind": "person", "interaction": "sets the temperature"},
            ])
            checked = self.tool.execute("check", folder, self.methodology)
            self.assertEqual(checked.code, 2)
            self.assertIn("The register file is missing.", checked.report)
            self.assertFalse((folder / "process" / "architecture.yaml").exists())
            applied = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(applied.code, 2)
            template = (folder / "process" / "architecture.yaml").read_text(encoding="utf-8")
            self.assertIn("system: GreenhouseBox", template)
            self.assertIn("# Names on the context: Gardener", template)
            self.assertIn("mechanical", template)
            self.assertIn("subsystems: []", template)
            self.assertFalse((folder / "architecture.sysml").exists())

    def test_apply_keeps_positions_and_other_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "views").mkdir()
            other = folder / "views" / "context.json"
            other.write_text('{"version": 1, "name": "Context"}\n', encoding="utf-8")
            kept = folder / "views" / "decomposition.json"
            kept.write_text(json.dumps({
                "version": 1, "name": "My parts", "elements": [],
                "nodes": {"Architecture::Heater": {"x": 5, "y": 9}},
                "options": {"edgeLabels": False},
            }), encoding="utf-8")
            before = other.read_bytes()
            self._register(folder, {
                "system": "GreenhouseBox",
                "chunks": [
                    {"name": "Heater", "description": "Warms the air."},
                    {"name": "Controller", "description": "Switches the heater."},
                ],
                "interfaces": [],
            })
            result = self.tool.execute("apply", folder, self.methodology)
            self.assertEqual(result.code, 0)
            self.assertEqual(other.read_bytes(), before)
            view = json.loads(kept.read_text(encoding="utf-8"))
            self.assertEqual(view["name"], "My parts")
            self.assertEqual(view["nodes"]["Architecture::Heater"], {"x": 5, "y": 9})
            self.assertIn("Architecture::Controller", view["nodes"])
            self.assertEqual(view["options"], {"edgeLabels": False})
            self.assertFalse((folder / "views" / "interconnections.json").exists())


class AssistantTests(unittest.TestCase):
    """Local chat: provider client, stakeholder tools, and the session page."""

    def settings(self, folder, **extra):
        from assistant.config import load_settings
        environ = {
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_API_KEY": "sk-test-secret",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(folder),
            "EXPLORER_URL": "http://127.0.0.1:8199/",
            "ASSISTANT_PORT": "8201",
            "ASSISTANT_CHAT_PATH": "/chat/completions",
            "ASSISTANT_AUTH": "bearer",
        }
        environ.update(extra)
        return load_settings(environ=environ, files={})

    def test_environment_wins_over_env_file_and_the_key_is_not_a_setting_label(self):
        from assistant.config import load_settings, read_env_file
        text = "\n".join([
            "# comment",
            "ASSISTANT_MODEL=from-file",
            "ASSISTANT_API_KEY='file-secret'",
            "ASSISTANT_BASE_URL=http://files.example/v1",
            "",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text(text, encoding="utf-8")
            parsed = read_env_file(path)
        self.assertEqual(parsed["ASSISTANT_API_KEY"], "file-secret")
        settings = load_settings(
            environ={"ASSISTANT_MODEL": "from-env", "MODEL_FOLDER": tmp},
            files={
                "ASSISTANT_MODEL": "from-file",
                "ASSISTANT_API_KEY": "file-secret",
                "ASSISTANT_BASE_URL": "http://files.example/v1",
            },
        )
        self.assertEqual(settings.model, "from-env")
        self.assertEqual(settings.base_url, "http://files.example/v1")
        self.assertEqual(settings.api_key, "file-secret")

    def test_complete_uses_bearer_and_does_not_return_the_key(self):
        from assistant.provider import complete
        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({
                    "choices": [{
                        "message": {
                            "content": "Hello there",
                            "tool_calls": [{
                                "id": "c1",
                                "type": "function",
                                "function": {
                                    "name": "stakeholder_check",
                                    "arguments": "{}",
                                },
                            }],
                        },
                    }],
                }).encode()

        def urlopen(request, timeout=0):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            return Response()

        with tempfile.TemporaryDirectory() as tmp:
            result = complete(
                [{"role": "user", "content": "Hi"}],
                self.settings(Path(tmp)),
                tools=[{"type": "function"}],
                urlopen=urlopen,
            )
        self.assertEqual(result["content"], "Hello there")
        self.assertEqual(result["tool_calls"][0]["name"], "stakeholder_check")
        self.assertEqual(result["tool_calls"][0]["arguments"], {})
        self.assertEqual(captured["auth"], "Bearer sk-test-secret")
        self.assertTrue(captured["url"].endswith("/chat/completions"))
        self.assertNotIn("sk-test-secret", json.dumps(result))

    def test_api_key_header_mode(self):
        from assistant.provider import complete
        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({
                    "choices": [{"message": {"content": "ok"}}],
                }).encode()

        def urlopen(request, timeout=0):
            captured["api_key"] = request.get_header("Api-key")
            captured["auth"] = request.get_header("Authorization")
            return Response()

        with tempfile.TemporaryDirectory() as tmp:
            complete(
                [{"role": "user", "content": "Hi"}],
                self.settings(Path(tmp), ASSISTANT_AUTH="api-key"),
                urlopen=urlopen,
            )
        self.assertEqual(captured["api_key"], "sk-test-secret")
        self.assertIsNone(captured["auth"])

    def test_new_folder_opens_with_the_greeting(self):
        from assistant.agent import GREETING, GREETING_QUESTION, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            opening = opening_text(Path(tmp))
        # The greeting of Describe the project (spec 0083), which has one
        # method, so no list of methods; then one question to close.
        self.assertTrue(opening.startswith(GREETING), opening)
        self.assertNotIn("There are two methods:", opening)
        self.assertTrue(opening.endswith("\n\n" + GREETING_QUESTION), opening)
        self.assertTrue(GREETING_QUESTION.endswith("?"))

    def _done(self, folder, *names):
        _describe(folder)  # the first activity (spec 0083)
        process = Path(folder) / "process"
        process.mkdir(exist_ok=True)
        for name in names:
            (process / f"{name}_state.yaml").write_text(
                "status: done\n", encoding="utf-8"
            )

    def test_open_activity_skips_the_greeting(self):
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            _describe(folder)
            path = folder / "process" / "stakeholders_state.yaml"
            path.parent.mkdir()
            path.write_text(
                "activity: identify-stakeholders\n"
                "status: open\n"
                "exit:\n"
                "  - id: has-stakeholder\n"
                "    met: false\n"
                "    text: The list contains at least one stakeholder.\n"
                "    detail:\n"
                "      - The register has no stakeholders.\n",
                encoding="utf-8",
            )
            text = opening_text(folder)
        self.assertNotIn(GREETING, text)
        self.assertIn("identify stakeholders is still open", text)
        self.assertIn("The register has no stakeholders.", text)

    def test_finished_list_points_at_the_context(self):
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders")
            text = opening_text(folder)
        self.assertIn("Identify stakeholders is finished", text)
        self.assertIn("Next is Define the system context", text)
        self.assertIn("stakeholder list", text)
        self.assertNotIn(GREETING, text)
        self.assertNotIn("Define stakeholder needs", text)

    def test_open_needs_name_who_has_none(self):
        from assistant.agent import opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context", "scenarios")
            (folder / "process" / "needs_state.yaml").write_text(
                "activity: define-stakeholder-needs\n"
                "status: open\n"
                "exit:\n"
                "  - id: each-has-need\n"
                "    met: false\n"
                "    text: Every stakeholder has at least one stakeholder need.\n"
                "    detail:\n"
                "      - Surgeon has no stakeholder need.\n",
                encoding="utf-8",
            )
            text = opening_text(folder)
        self.assertIn("define stakeholder needs is still open", text)
        self.assertIn("Surgeon has no stakeholder need.", text)

    def test_finished_needs_point_at_system_requirements(self):
        # the benchmark is an optional addition, not the next step (spec 0059)
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context", "scenarios", "needs")
            text = opening_text(folder)
        self.assertIn("Define stakeholder needs is finished", text)
        self.assertIn("Next is Define system requirements", text)
        self.assertIn("shall", text)
        self.assertIn("work on another activity first", text)
        self.assertNotIn(GREETING, text)
        self.assertNotIn("Benchmark", text)

    def test_finished_core_offers_the_optional_benchmark(self):
        from assistant import activities
        from assistant.agent import _handoff_for, current_activity, opening_text
        bench = activities.BY_ID["benchmark-competitive-products"]
        self.assertTrue(bench.optional)
        self.assertIs(activities.ACTIVITIES[-1], bench)
        self.assertEqual(activities.count_word(), "eight")
        self.assertIsNone(activities.following(bench))
        needs = activities.BY_ID["define-stakeholder-needs"]
        self.assertEqual(activities.following(needs).id, "define-system-requirements")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context", "scenarios", "needs",
                       "system_requirements", "decomposition", "interfaces")
            self.assertEqual(current_activity(folder), (None, None))
            text = opening_text(folder)
            self.assertIn("The eight activities are finished", text)
            self.assertIn("optional addition is still open: Benchmark competitive products", text)
            last = activities.BY_ID["define-the-interfaces"]
            _marker, sentence, nxt = _handoff_for(last, None, folder)
            self.assertIsNone(nxt)
            self.assertIn("Benchmark competitive products", sentence)
            self._done(folder, "benchmark")
            self.assertNotIn("optional", opening_text(folder))
            # finishing the benchmark names no next activity
            _marker, sentence, nxt = _handoff_for(bench, None, folder)
            self.assertIsNone(nxt)
            self.assertIn("review or change an activity", sentence)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context", "scenarios", "needs", "benchmark")
            # a done benchmark does not move the line on
            self.assertEqual(current_activity(folder)[0].id, "define-system-requirements")
            _marker, sentence, _nxt = _handoff_for(bench, None, folder)
            self.assertIn("go back to Define system requirements", sentence)

    def test_prompt_lets_the_team_pick_any_activity_or_just_chat(self):
        from assistant.agent import system_message
        with tempfile.TemporaryDirectory() as tmp:
            prompt = system_message(self.settings(Path(tmp)))["content"]
        self.assertIn("The order is a\n  suggestion, not a gate", prompt)
        self.assertIn("any activity at any time", prompt)
        self.assertIn("Not every message is about an activity", prompt)
        self.assertIn("Optional additions, at any time: Benchmark competitive products", prompt)
        self.assertIn("9. Benchmark competitive products (optional; tools benchmark_check", prompt)

    def test_state_from_before_the_split_still_counts(self):
        from assistant.agent import opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            _describe(folder)
            (folder / "process").mkdir()
            (folder / "process" / "state.yaml").write_text(
                "activity: stakeholder-analysis\n"
                "status: open\n"
                "stakeholders:\n"
                "  - name: Surgeon\n"
                "    needs: []\n"
                "exit:\n"
                "  - id: each-has-need\n"
                "    met: false\n"
                "    text: Every stakeholder has at least one user need.\n",
                encoding="utf-8",
            )
            # The list exists, so that activity is done. The context is next.
            self.assertIn("Next is Define the system context", opening_text(folder))
            self._done(folder, "context", "scenarios")
            text = opening_text(folder)
        # The needs keep the old file's open status.
        self.assertIn("define stakeholder needs is still open", text)

    def test_open_system_requirements_names_the_gap(self):
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context", "scenarios", "needs", "benchmark")
            (folder / "process" / "system_requirements_state.yaml").write_text(
                "activity: define-system-requirements\n"
                "status: open\n"
                "exit:\n"
                "  - id: each-need-addressed\n"
                "    met: false\n"
                "    text: Every stakeholder need has at least one system requirement or an explicit deferred reason.\n"
                "    detail:\n"
                "      - NEED-2 has no system requirement and no deferred reason.\n",
                encoding="utf-8",
            )
            text = opening_text(folder)
        self.assertIn("define system requirements is still open", text)
        self.assertIn("NEED-2", text)
        self.assertNotIn(GREETING, text)

    def test_every_activity_done_says_so(self):
        from assistant.agent import opening_text
        example = Path(__file__).resolve().parents[1] / "methodology" / "example"
        self.assertIn("The eight activities are finished", opening_text(example))

    def test_prompt_names_system_requirements(self):
        from assistant.agent import TOOLS, system_message
        names = [tool["function"]["name"] for tool in TOOLS]
        self.assertIn("system_requirements_check", names)
        self.assertIn("system_requirements_apply", names)
        example = Path(__file__).resolve().parents[1] / "methodology" / "example"
        prompt = system_message(self.settings(example))["content"]
        self.assertIn("system_requirements_check", prompt)
        self.assertIn("The <system> shall", prompt)
        self.assertIn("only after the team has confirmed", prompt)

    def test_greeting_starts_with_the_description(self):
        # spec 0083: a new project first says what it is about
        from assistant.agent import GREETING, opening_text
        self.assertIn("description of what it is about", GREETING)
        self.assertNotIn("stakeholders", GREETING)
        self.assertNotIn("context diagram", GREETING)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(opening_text(Path(tmp)).startswith(GREETING))

    def test_open_context_continues(self):
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders")
            (folder / "process" / "context_state.yaml").write_text(
                "activity: define-system-context\n"
                "status: open\n"
                "exit:\n"
                "  - id: has-entity\n"
                "    met: false\n"
                "    text: At least one external entity is listed.\n"
                "    detail:\n"
                "      - The register has no external entities.\n",
                encoding="utf-8",
            )
            text = opening_text(folder)
        self.assertNotIn(GREETING, text)
        self.assertIn("still open", text)
        self.assertIn("The register has no external entities.", text)

    def test_finished_context_points_at_the_scenarios(self):
        from assistant.agent import GREETING, opening_text
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self._done(folder, "stakeholders", "context")
            text = opening_text(folder)
        self.assertIn("Next is Define operational scenarios", text)
        self.assertIn("one use of the product", text)
        self.assertNotIn(GREETING, text)
        self.assertNotIn("Define system requirements", text)

    def test_tools_and_prompt_follow_the_activity_order(self):
        from assistant import activities
        from assistant.agent import TOOLS, system_message
        names = [tool["function"]["name"] for tool in TOOLS]
        order = [
            "description_check", "stakeholder_check", "context_check", "scenarios_check", "needs_check",
            "system_requirements_check", "decomposition_check", "interfaces_check",
            "benchmark_check",
        ]
        self.assertEqual([name for name in names if name.endswith("_check")], order)
        for name in order:
            self.assertIn(name.replace("_check", "_apply"), names)
        self.assertEqual(len(activities.ACTIVITIES), 9)
        self.assertEqual(
            activities.view_files(),
            ["stakeholders.json", "context.json", "system-requirements.json",
             "decomposition.json", "interconnections.json", "benchmark.json"],
        )
        example = Path(__file__).resolve().parents[1] / "methodology" / "example"
        prompt = system_message(self.settings(example))["content"]
        self.assertIn("context_check", prompt)
        self.assertIn("A new or empty project starts with its description", prompt)
        self.assertIn("Take the people from the", prompt)
        self.assertNotIn("who maintains or disposes of it?", prompt)
        self.assertNotIn("user need", prompt.lower())
        self.assertIn("1. Describe the project (tools description_check, description_apply)", prompt)
        self.assertIn("8. Define the interfaces (tools interfaces_check, interfaces_apply)", prompt)
        self.assertIn(
            "9. Benchmark competitive products (optional; tools benchmark_check, "
            "benchmark_apply)", prompt)
        self.assertIn("Every activity is done.", prompt)
        self.assertLess(
            prompt.index("1. Describe the project"),
            prompt.index("2. Identify stakeholders"),
        )
        self.assertLess(
            prompt.index("2. Identify stakeholders"),
            prompt.index("3. Define the system context"),
        )
        # The methodology file names the repository entry and a source.
        self.assertIn("activity: CA28", prompt)
        self.assertIn("Ulrich and Eppinger", prompt)
        with tempfile.TemporaryDirectory() as tmp:
            empty = system_message(self.settings(Path(tmp)))["content"]
        self.assertIn("The current activity is Describe the project.", empty)
        self.assertIn("(not started)", empty)

    def test_context_apply_tool(self):
        from assistant.tools import run_tool
        register = {
            "system": "InfusionPump",
            "purpose": "Delivers fluid during a procedure.",
            "entities": [{
                "name": "PowerSupply",
                "kind": "external system",
                "interaction": "supplies power",
                "direction": "input",
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            report = run_tool("context_apply", register, self.settings(folder))
            self.assertIn("Status: done", report)
            text = (folder / "context.sysml").read_text(encoding="utf-8")
            self.assertIn("part def PowerSupply :> ExternalSystem", text)
            self.assertIn("connection suppliesPower connect powerSupply to system", text)
            saved = (folder / "process" / "context.yaml").read_text(encoding="utf-8")
            self.assertIn("kind: system", saved)
            self.assertIn("direction: in", saved)
            refused = run_tool(
                "context_apply",
                {
                    "system": "InfusionPump",
                    "purpose": "Delivers fluid.",
                    "entities": [{
                        "name": "Nurse",
                        "kind": "robot",
                        "interaction": "starts the pump",
                    }],
                },
                self.settings(folder),
            )
            self.assertIn("Register was not written.", refused)
            self.assertIn("kind: system", (folder / "process" / "context.yaml").read_text(encoding="utf-8"))

    def test_system_requirements_apply_tool(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "stakeholder_needs.sysml").write_text(
                "package StakeholderNeeds {\n    requirement <'NEED-1'> Warm;\n}\n",
                encoding="utf-8",
            )
            report = run_tool("system_requirements_apply", {
                "system": "InfusionPump",
                "requirements": [{
                    "id": "REQ-1",
                    "name": "StayWarm",
                    "need": "NEED-1",
                    "text": "The InfusionPump shall hold the set temperature.",
                }],
            }, self.settings(folder))
            self.assertIn("Status: done", report)
            text = (folder / "system_requirements.sysml").read_text(encoding="utf-8")
            self.assertIn("#derivation connection", text)
            self.assertIn("end #original ::> Warm;", text)
            self.assertIn("end #derive ::> StayWarm;", text)
            model = parse_models(
                [(folder / name).read_text(encoding="utf-8")
                 for name in ("stakeholder_needs.sysml", "system_requirements.sysml")],
                ["stakeholder_needs.sysml", "system_requirements.sysml"],
            )
            self.assertEqual(model["warnings"], [])
            derived = edges_of(model, "derive")
            self.assertEqual(derived[0]["from"], "SystemRequirements::StayWarm")
            self.assertEqual(derived[0]["to"], "StakeholderNeeds::Warm")
            rejected = run_tool("system_requirements_apply", {
                "system": "InfusionPump",
                "requirements": [{
                    "id": "REQ-9",
                    "name": "Missing",
                    "need": "NEED-9",
                    "text": "The InfusionPump shall do something.",
                }],
            }, self.settings(folder))
            self.assertIn("not written", rejected.lower())
            self.assertNotIn(
                "REQ-9",
                (folder / "system_requirements.sysml").read_text(encoding="utf-8"),
            )

    def test_apply_writes_the_model_and_a_bad_category_does_not(self):
        from assistant.tools import run_tool
        register = {
            "system": "InfusionPump",
            "stakeholders": [
                {
                    "name": "Surgeon",
                    "category": "customer",
                    "description": "Uses the device.",
                    "needs": [{
                        "id": "NEED-1",
                        "name": "SetTargetTemperature",
                        "text": "The surgeon needs to set a temperature.",
                    }],
                },
                {
                    "name": "SystemsEngineer",
                    "category": "Internal Stakeholder",
                    "description": "Develops the product.",
                    "needs": [{
                        "id": "NEED-2",
                        "name": "TraceableNeeds",
                        "text": "The engineer needs a trace to each need.",
                    }],
                },
                {
                    "name": "NotifiedBody",
                    "category": "regulatory",
                    "description": "Reviews the file.",
                    "needs": [{
                        "id": "NEED-3",
                        "name": "ShownConformity",
                        "text": "The body needs evidence of conformity.",
                    }],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            report = run_tool("stakeholder_apply", register, settings)
            self.assertIn("Status: done", report)
            model = parse_models(
                [(folder / name).read_text(encoding="utf-8")
                 for name in ("stakeholders.sysml", "stakeholder_needs.sysml")],
                ["stakeholders.sysml", "stakeholder_needs.sysml"],
            )
            self.assertEqual(model["warnings"], [])
            self.assertIn("Surgeon", [node["name"] for node in model["nodes"]])
            rejected = run_tool("stakeholder_apply", {
                "system": "InfusionPump",
                "stakeholders": [{
                    "name": "Surgeon",
                    "category": "client",
                    "needs": [{
                        "id": "NEED-9",
                        "name": "OtherNeed",
                        "text": "A need that must not be written.",
                    }],
                }],
            }, settings)
            self.assertIn("not written", rejected.lower())
            self.assertNotIn(
                "OtherNeed",
                (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "Rejected unknown tool",
                run_tool("delete_model", {}, settings),
            )

    def test_apply_accepts_other_and_interacts(self):
        from assistant.tools import run_tool
        register = {
            "system": "InfusionPump",
            "stakeholders": [{
                "name": "Sponsor",
                "category": "Other",
                "interacts": False,
                "description": "Pays for the work.",
                "needs": [{
                    "id": "NEED-1",
                    "name": "FinishedDevice",
                    "text": "The sponsor needs the device to be ready for purchase.",
                }],
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            report = run_tool("stakeholder_apply", register, self.settings(folder))
            self.assertIn("Status: done", report)
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("part def Sponsor :> Stakeholder {", text)
            self.assertIn("attribute interacts : Boolean = false;", text)
            self.assertIn("Category: Other.", text)

    def test_list_and_needs_are_two_tools_on_one_register(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            early = run_tool("needs_apply", {"needs": []}, settings)
            self.assertIn("Register was not written.", early)
            self.assertIn("Finish Identify stakeholders first.", early)
            listed = run_tool("stakeholder_apply", {
                "system": "GreenhouseBox",
                "stakeholders": [
                    {"name": "Gardener", "category": "customer", "relation": "affected"},
                    {"name": "Facilities", "category": "other"},
                ],
            }, settings)
            self.assertIn("Identify stakeholders is done.", listed)
            self.assertIn("Status: done", listed)
            self.assertFalse((folder / "stakeholder_needs.sysml").exists())
            unknown = run_tool("needs_apply", {"needs": [{
                "stakeholder": "Neighbor", "id": "NEED-9", "name": "QuietNight",
                "text": "The neighbor needs the fan to be quiet at night.",
            }]}, settings)
            self.assertIn("Register was not written.", unknown)
            self.assertIn("'Neighbor' is not on the stakeholder list", unknown)
            partial = run_tool("needs_apply", {"needs": [{
                "stakeholder": "Gardener", "id": "NEED-1", "name": "WarmSeedlings",
                "text": "The gardener needs the seedlings to stay warm.",
            }]}, settings)
            self.assertIn("Status: open", partial)
            self.assertIn("Facilities has no stakeholder need.", partial)
            done = run_tool("needs_apply", {"needs": [
                {"stakeholder": "Gardener", "id": "NEED-1", "name": "WarmSeedlings",
                 "text": "The gardener needs the seedlings to stay warm."},
                {"stakeholder": "Facilities", "id": "NEED-2", "name": "UnattendedNight",
                 "text": "The facilities team needs the box to work overnight unattended."},
            ]}, settings)
            self.assertIn("Define stakeholder needs is done.", done)
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("requirement <'NEED-2'> UnattendedNight : StakeholderNeed", needs)
            # Changing the list keeps the needs that were recorded.
            again = run_tool("stakeholder_apply", {
                "system": "GreenhouseBox",
                "stakeholders": [
                    {"name": "Gardener", "category": "customer"},
                    {"name": "Facilities", "category": "other"},
                    {"name": "Supplier", "category": "other"},
                ],
            }, settings)
            self.assertIn("Status: done", again)
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("WarmSeedlings", needs)
            self.assertIn("UnattendedNight", needs)
            self.assertIn("Supplier has no stakeholder need.",
                          run_tool("needs_check", {}, settings))

    def test_needs_apply_refuses_a_need_of_an_internal_stakeholder(self):
        """Spec 0058: the team's own roles are not asked for needs."""
        from assistant.tools import run_tool
        from assistant.activities import ACTIVITIES
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            run_tool("stakeholder_apply", {
                "system": "GreenhouseBox",
                "stakeholders": [
                    {"name": "Gardener", "category": "customer"},
                    {"name": "Developer", "category": "internal"},
                ],
            }, settings)
            refused = run_tool("needs_apply", {"needs": [
                {"stakeholder": "Gardener", "id": "NEED-1", "name": "WarmSeedlings",
                 "text": "The gardener needs the seedlings to stay warm."},
                {"stakeholder": "Developer", "id": "NEED-2", "name": "EasyBuild",
                 "text": "The developer needs the box to be easy to build."},
            ]}, settings)
            self.assertIn("Register was not written.", refused)
            self.assertIn("'Developer' is an internal stakeholder", refused)
            done = run_tool("needs_apply", {"needs": [
                {"stakeholder": "Gardener", "id": "NEED-1", "name": "WarmSeedlings",
                 "text": "The gardener needs the seedlings to stay warm."},
            ]}, settings)
            self.assertIn("Define stakeholder needs is done.", done)
        needs = next(a for a in ACTIVITIES if a.id == "define-stakeholder-needs")
        self.assertIn("Do not ask the internal stakeholders", needs.rules)

    def test_chunks_and_interfaces_are_two_tools_on_one_register(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            run_tool("context_apply", {
                "system": "GreenhouseBox",
                "purpose": "Keeps seedlings warm.",
                "entities": [{
                    "name": "Gardener", "kind": "person",
                    "interaction": "sets the target temperature",
                }],
            }, settings)
            early = run_tool("interfaces_apply", {"interfaces": []}, settings)
            self.assertIn("Finish Decompose the system first.", early)
            # the old argument name is refused, not silently ignored (spec 0069)
            old = run_tool("decomposition_apply", {
                "chunks": [{"name": "Heater", "description": "Warms the air."}],
            }, settings)
            self.assertTrue(old.startswith("Rejected: pass subsystems"), old)
            one = run_tool("decomposition_apply", {
                "subsystems": [{"name": "Heater", "description": "Warms the air."}],
            }, settings)
            self.assertIn("Status: open", one)
            self.assertIn("A decomposition has at least 2.", one)
            two = run_tool("decomposition_apply", {
                "subsystems": [
                    {"name": "Heater", "description": "Warms the air.",
                     "unmodeled": ["Heating mat"]},
                    {"name": "Controller", "description": "Switches the heater."},
                ],
            }, settings)
            self.assertIn("Decompose the system is done.", two)
            self.assertIn("views/decomposition.json", two)
            saved = (folder / "process" / "architecture.yaml").read_text(encoding="utf-8")
            self.assertIn("system: GreenhouseBox", saved)
            self.assertIn("subsystems:", saved)
            self.assertNotIn("chunks:", saved)
            self.assertIn("- Heating mat", saved)
            bad = run_tool("interfaces_apply", {"interfaces": [
                {"from": "Controller", "to": "Fan", "item": "Switching signal"},
            ]}, settings)
            self.assertIn("Register was not written.", bad)
            self.assertIn("'Fan' is neither a subsystem, a component, nor a name on the context", bad)
            inside = run_tool("interfaces_apply", {"interfaces": [
                {"from": "Controller", "to": "Heater", "item": "Switching signal",
                 "kind": "signal"},
            ]}, settings)
            self.assertIn("Status: open", inside)
            self.assertIn("No subsystem or component carries the interaction with Gardener.", inside)
            done = run_tool("interfaces_apply", {"interfaces": [
                {"from": "Controller", "to": "Heater", "item": "Switching signal",
                 "kind": "signal"},
                {"from": "Gardener", "to": "Controller", "item": "Target temperature"},
            ]}, settings)
            self.assertIn("Define the interfaces is done.", done)
            text = (folder / "architecture.sysml").read_text(encoding="utf-8")
            self.assertIn("part def GreenhouseBoxArchitecture :> GreenhouseBox {", text)
            self.assertIn("connection switchingSignal connect controller to heater {", text)
            self.assertNotIn("Outside the system", text)
            saved = (folder / "process" / "architecture.yaml").read_text(encoding="utf-8")
            self.assertIn("Target temperature", saved)
            self.assertNotIn("connect gardener", text)
            # Removing a subsystem removes the interfaces that ended at it.
            fewer = run_tool("decomposition_apply", {
                "subsystems": [
                    {"name": "Controller", "description": "Switches the heater."},
                    {"name": "Lamp", "description": "Lights the seedlings."},
                ],
            }, settings)
            self.assertIn("Status: done", fewer)
            saved = (folder / "process" / "architecture.yaml").read_text(encoding="utf-8")
            self.assertNotIn("Switching signal", saved)
            self.assertIn("Target temperature", saved)

    def test_scenarios_are_edited_with_the_activity_tool_and_then_recorded(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            self.assertIn("Rejected", run_tool("scenarios_apply", {"x": 1}, settings))
            empty = run_tool("scenarios_check", {}, settings)
            self.assertIn("The model has no use case with steps.", empty)
            self.assertFalse((folder / "process").exists())
            run_tool("stakeholder_apply", {
                "system": "GreenhouseBox",
                "stakeholders": [{"name": "Gardener"}],
            }, settings)
            for step in (
                {"op": "add-activity", "name": "GrowSeedlings",
                 "actors": ["Gardener", "GreenhouseBox"]},
                {"op": "add-action", "owner": "GrowSeedlings", "name": "Set Temperature",
                 "lane": "Gardener", "after": "start"},
                {"op": "add-action", "owner": "GrowSeedlings", "name": "Hold Temperature",
                 "lane": "GreenhouseBox", "after": "Set Temperature", "splice": True},
            ):
                self.assertNotIn("Not written", run_tool("edit_activity", step, settings))
            # The stakeholder file is generated, so the use case has its own file.
            self.assertTrue((folder / "scenarios.sysml").is_file())
            self.assertNotIn(
                "use case def",
                (folder / "stakeholders.sysml").read_text(encoding="utf-8"),
            )
            recorded = run_tool("scenarios_apply", {}, settings)
            self.assertIn("Define operational scenarios is done.", recorded)
            self.assertIn("GrowSeedlings — 2 steps — Gardener, GreenhouseBox", recorded)
            state = (folder / "process" / "scenarios_state.yaml").read_text(encoding="utf-8")
            self.assertIn("status: done", state)
            # Applying the list again does not lose the scenario.
            run_tool("stakeholder_apply", {}, settings)
            self.assertIn("Status: done", run_tool("scenarios_check", {}, settings))

    def test_a_review_alone_keeps_the_saved_requirements(self):
        # Specs 0077 and 0078: a part the call omits is kept as saved.
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            example = Path(__file__).resolve().parents[1] / "methodology" / "example"
            for name in ("stakeholders.sysml", "stakeholder_needs.sysml"):
                shutil.copy(example / name, folder / name)
            (folder / "process").mkdir()
            for name in ("stakeholders.yaml", "system_requirements.yaml"):
                shutil.copy(example / "process" / name, folder / "process" / name)
            settings = self.settings(folder)
            refused = run_tool("system_requirements_apply", {
                "reviews": [{"stakeholder": "Stranger", "agreed": True}],
            }, settings)
            self.assertIn("Register was not written.", refused)
            output = run_tool("system_requirements_apply", {
                "method": "agreed",
                "reviews": [{"stakeholder": "Surgeon", "agreed": True}],
            }, settings)
            self.assertIn("Surgeon: agreed.", output)
            saved = (folder / "process" / "system_requirements.yaml").read_text(encoding="utf-8")
            self.assertIn("REQ-6", saved)
            self.assertIn("NEED-7", saved)
            self.assertIn("stakeholder: Surgeon", saved)

    def test_the_assistant_writes_the_life_cycle_concepts_part_by_part(self):
        # Spec 0076: each part passed replaces the saved one, the rest is kept.
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            run_tool("stakeholder_apply", {
                "system": "GreenhouseBox", "stakeholders": [{"name": "Gardener"}],
            }, settings)
            for step in (
                {"op": "add-activity", "name": "GrowSeedlings", "actors": ["Gardener"]},
                {"op": "add-action", "owner": "GrowSeedlings", "name": "Set Temperature",
                 "lane": "Gardener", "after": "start"},
            ):
                run_tool("edit_activity", step, settings)
            refused = run_tool("scenarios_apply", {
                "method": "life-cycle-concepts",
                "stages": [{"stage": "operation", "scenarios": ["WaterPlants"]}],
            }, settings)
            self.assertIn("Register was not written.", refused)
            self.assertIn("WaterPlants (stage operation) is not a use case", refused)
            self.assertFalse((folder / "process" / "life_cycle_concepts.yaml").exists())
            first = run_tool("scenarios_apply", {
                "method": "life-cycle-concepts",
                "stages": [{"stage": "operation", "scenarios": ["GrowSeedlings"]}]
                + [{"stage": s, "not_relevant": "Not for this box."}
                   for s in ("transition", "maintenance", "disposal")],
                "usability": [{"performer": "Gardener", "skills": "Reads a thermometer."}],
            }, settings)
            self.assertIn("Status: open", first)
            done = run_tool("scenarios_apply", {
                "no_constraints": "The team has set none.",
                "operational_concept": "A gardener keeps seedlings warm in a greenhouse box.",
            }, settings)
            self.assertIn("Status: done", done)
            saved = (folder / "process" / "life_cycle_concepts.yaml").read_text(encoding="utf-8")
            self.assertIn("GrowSeedlings", saved)
            self.assertIn("Reads a thermometer.", saved)
            self.assertIn("The team has set none.", saved)

    def test_turn_calls_check_then_answers(self):
        from assistant.agent import run_turn

        def fake(messages, tools):
            if not any(item["role"] == "tool" for item in messages):
                names = [tool["function"]["name"] for tool in tools]
                self.assertIn("stakeholder_check", names)
                self.assertIn("stakeholder_apply", names)
                return {
                    "content": "",
                    "tool_calls": [{
                        "id": "1",
                        "name": "stakeholder_check",
                        "arguments": {},
                    }],
                }
            self.assertIn("Identify stakeholders", messages[-1]["content"])
            return {"content": "What is the product called?", "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            updated, notes, _view = run_turn(
                [{"role": "user", "content": "We are just starting."}],
                self.settings(Path(tmp)),
                fake,
            )
        self.assertEqual(updated[-1]["content"], "What is the product called?")
        self.assertEqual(notes, ["Checked: Identify stakeholders."])

    def test_replies_line_becomes_chips(self):
        from assistant.agent import split_replies
        from assistant.server import chat_payload

        text, replies = split_replies(
            "Which use first?\n\n"
            '[[replies: "CleanClassroom" | PerformMaintenance | Something else]]')
        self.assertEqual(text, "Which use first?")
        self.assertEqual(replies, ["CleanClassroom", "PerformMaintenance", "Something else"])
        self.assertEqual(split_replies("No question here."), ("No question here.", []))

        def fake(messages, tools):
            return {"content": "Is that list right?\n[[replies: Yes | No, change it]]",
                    "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            payload = chat_payload(
                {"messages": [{"role": "user", "content": "Hello"}]},
                self.settings(Path(tmp)), fake)
        self.assertEqual(payload["messages"][-1],
                         {"role": "assistant", "content": "Is that list right?"})
        self.assertEqual(payload["suggestions"], ["Yes", "No, change it"])

    def test_every_listed_option_gets_a_chip(self):
        """Spec 0061: a reply that lists options has one chip for each."""
        from assistant.agent import MAX_REPLIES, split_replies, system_message
        from assistant.server import chat_payload

        options = ["CleanClassroom", "PerformMaintenance", "ChargeBattery",
                   "EmptyDustbin", "UpdateSchedule"]
        line = "[[replies: " + " | ".join(options + ["Something else"]) + "]]"

        def fake(messages, tools):
            return {"content": "Which use case first?\n" + line, "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            payload = chat_payload(
                {"messages": [{"role": "user", "content": "Hello"}]},
                self.settings(Path(tmp)), fake)
            prompt = system_message(self.settings(Path(tmp)))["content"]
        # Five options and the way out: six chips, in the order listed.
        self.assertEqual(payload["suggestions"], options + ["Something else"])
        self.assertEqual(payload["messages"][-1]["content"], "Which use case first?")

        # The list still has an end.
        many = [f"Option{number}" for number in range(MAX_REPLIES + 4)]
        _text, kept = split_replies("Which?\n[[replies: " + " | ".join(many) + "]]")
        self.assertEqual(kept, many[:MAX_REPLIES])

        # The model is told to do it, and how many the explorer shows.
        self.assertIn("give one reply for each option", prompt)
        self.assertIn("Leave no listed\n  option without a reply", prompt)
        self.assertIn(f"at most {MAX_REPLIES} replies", prompt)
        self.assertIn(f"at most {MAX_REPLIES - 1} options", prompt)

        # The panel shows what the server sent, not only the first three.
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(encoding="utf-8")
        self.assertIn(f"const MAX_CHIPS = {MAX_REPLIES};", js)
        self.assertIn(".slice(0, MAX_CHIPS)", js)
        self.assertNotIn(".slice(0, 3)", js)

    def test_finishing_an_activity_puts_the_move_on_chip_first(self):
        from assistant.server import chat_payload

        def fake(messages, tools):
            if not any(item["role"] == "tool" for item in messages):
                return {"content": "", "tool_calls": [{
                    "id": "1", "name": "stakeholder_apply",
                    "arguments": {"system": "GreenhouseBox", "stakeholders": [
                        {"name": "Gardener", "category": "customer"}]},
                }]}
            return {"content": "The list is written.\n[[replies: Yes | Add someone]]",
                    "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            _describe(tmp)
            payload = chat_payload(
                {"messages": [{"role": "user", "content": "Gardener. Complete."}]},
                self.settings(Path(tmp)), fake)
        self.assertEqual(payload["error"], "", payload)
        self.assertEqual(payload["suggestions"], [
            "Stakeholders are done for now, let's create the first context "
            "diagram draft",
            "Yes",
            "Add someone",
        ])
        self.assertIn("check that it is correct", payload["messages"][-1]["content"])
        self.assertNotIn("[[", payload["messages"][-1]["content"])

    def test_prompt_offers_replies_and_skips_internal_stakeholders_on_context(self):
        from assistant.agent import system_message
        with tempfile.TemporaryDirectory() as tmp:
            content = system_message(self.settings(Path(tmp)))["content"]
        self.assertIn("[[replies: Yes | No, change it]]", content)
        self.assertIn("move on to the next step", content)
        self.assertIn("Do not ask about the internal stakeholders", content)

    def test_turn_stops_when_tools_do_not_finish(self):
        from assistant.agent import run_turn

        def fake(messages, tools):
            return {
                "content": "",
                "tool_calls": [{"id": "1", "name": "nope", "arguments": {}}],
            }

        with tempfile.TemporaryDirectory() as tmp:
            updated, notes, _view = run_turn(
                [{"role": "user", "content": "Hello"}],
                self.settings(Path(tmp)),
                fake,
            )
        self.assertIn("stopped", updated[-1]["content"])
        self.assertTrue(all(note.startswith("Rejected") for note in notes))

    def test_prompt_includes_shared_text_and_not_the_key(self):
        from assistant.agent import system_message
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "notes.txt").write_text(
                "The surgeon needs a quiet pump.", encoding="utf-8"
            )
            (folder / "brief.pdf").write_bytes(b"%PDF")
            content = system_message(self.settings(folder))["content"]
        self.assertIn("The surgeon needs a quiet pump.", content)
        self.assertIn("brief.pdf (PDF, not read)", content)
        self.assertIn("only after the team has confirmed", content)
        self.assertIn("A category is an optional tag", content)
        self.assertIn("do not mean the activity is still open", content)
        self.assertNotIn(
            "Categories are only customer, internal, or regulatory.", content
        )
        self.assertNotIn("sk-test-secret", content)

    def test_session_and_chat_hide_the_key(self):
        from assistant.agent import GREETING
        from assistant.server import make_handler
        from http.server import ThreadingHTTPServer

        def fake(messages, tools):
            return {"content": "What is the product called?", "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(Path(tmp))
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(settings, fake)
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                page = urllib.request.urlopen(base + "/").read().decode()
                self.assertIn("SE assistant", page)
                session = json.load(urllib.request.urlopen(base + "/api/session"))
                self.assertTrue(
                    session["messages"][0]["content"].startswith(GREETING))
                self.assertNotIn("sk-test-secret", json.dumps(session))
                body = json.dumps({
                    "messages": session["messages"] + [
                        {"role": "user", "content": "We are starting a pump."}
                    ],
                }).encode()
                request = urllib.request.Request(
                    base + "/api/chat", data=body,
                    headers={"Content-Type": "application/json"},
                )
                payload = json.load(urllib.request.urlopen(request))
                self.assertEqual(
                    payload["messages"][-1]["content"],
                    "What is the product called?",
                )
                self.assertNotIn("sk-test-secret", json.dumps(payload))
            finally:
                server.shutdown()
                server.server_close()

    def test_health_check_returns_ok(self):
        from assistant.server import make_handler
        from http.server import ThreadingHTTPServer
        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(Path(tmp))
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(settings)
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                response = json.load(urllib.request.urlopen(base + "/healthz"))
                self.assertEqual(response["status"], "ok")
            finally:
                server.shutdown()
                server.server_close()

    def test_basic_auth_protects_endpoints(self):
        from assistant.server import make_handler
        from http.server import ThreadingHTTPServer
        import base64
        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(
                Path(tmp),
                SE_AUTH_USER="testuser",
                SE_AUTH_PASSWORD="testpass",
            )
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(settings)
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                
                try:
                    urllib.request.urlopen(base + "/api/session")
                    self.fail("Expected 401 without auth")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 401)
                    self.assertIn("WWW-Authenticate", exc.headers)
                
                auth_string = base64.b64encode(b"testuser:testpass").decode()
                request = urllib.request.Request(
                    base + "/api/session",
                    headers={"Authorization": f"Basic {auth_string}"},
                )
                response = json.load(urllib.request.urlopen(request))
                self.assertIn("messages", response)
                
                bad_auth = base64.b64encode(b"wrong:wrong").decode()
                request = urllib.request.Request(
                    base + "/api/session",
                    headers={"Authorization": f"Basic {bad_auth}"},
                )
                try:
                    urllib.request.urlopen(request)
                    self.fail("Expected 401 with wrong credentials")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 401)
            finally:
                server.shutdown()
                server.server_close()

    def test_health_check_bypasses_auth(self):
        from assistant.server import make_handler
        from http.server import ThreadingHTTPServer
        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(
                Path(tmp),
                SE_AUTH_USER="testuser",
                SE_AUTH_PASSWORD="testpass",
            )
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(settings)
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                response = json.load(urllib.request.urlopen(base + "/healthz"))
                self.assertEqual(response["status"], "ok")
            finally:
                server.shutdown()
                server.server_close()

    def test_port_env_var_takes_precedence(self):
        from assistant.config import load_settings
        settings = load_settings(
            environ={"PORT": "9000", "ASSISTANT_PORT": "8201", "MODEL_FOLDER": "/tmp"},
            files={},
        )
        self.assertEqual(settings.port, 9000)

    def test_se_data_dir_overrides_model_folder(self):
        from assistant.config import load_settings
        settings = load_settings(
            environ={"SE_DATA_DIR": "/data/models", "MODEL_FOLDER": "/tmp"},
            files={},
        )
        # Compared as a path: on Windows the string is "\\data\\models".
        self.assertEqual(settings.model_folder, Path("/data/models"))

    def test_seed_model_folder_creates_example_model(self):
        from assistant.server import seed_model_folder
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "models"
            seed_model_folder(target)
            self.assertTrue(target.is_dir())
            self.assertTrue((target / "stakeholders.sysml").exists())
            self.assertTrue((target / "stakeholder_needs.sysml").exists())
            self.assertFalse((target / "user_needs.sysml").exists())
            self.assertTrue((target / "views").is_dir())

    def test_seed_model_folder_does_not_overwrite_existing(self):
        from assistant.server import seed_model_folder
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            existing = target / "my_model.sysml"
            existing.write_text("package MyModel { }", encoding="utf-8")
            seed_model_folder(target)
            self.assertTrue(existing.exists())
            self.assertFalse((target / "stakeholders.sysml").exists())

    def test_edit_activity_tool_writes_and_asks(self):
        from assistant.tools import run_tool
        from assistant.agent import run_turn
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "surgery.sysml").write_text(
                "package Surgery {\n    use case def PerformSurgery {}\n}\n",
                encoding="utf-8",
            )
            settings = self.settings(folder)
            missing = run_tool("edit_activity", {
                "op": "add-decision", "owner": "PerformSurgery",
                "after": "Assess Patient",
            }, settings)
            self.assertTrue(missing.startswith("Not written"))
            self.assertNotIn("decide", (folder / "surgery.sysml").read_text())

            def fake(messages, tools):
                names = [t["function"]["name"] for t in tools]
                self.assertIn("edit_activity", names)
                if not any(m.get("role") == "tool" for m in messages):
                    return {
                        "content": "",
                        "tool_calls": [{
                            "id": "1",
                            "name": "edit_activity",
                            "arguments": {
                                "op": "add-action",
                                "owner": "PerformSurgery",
                                "name": "Assess Patient",
                                "lane": "Surgeon",
                                "after": "start",
                                "splice": True,
                            },
                        }],
                    }
                return {"content": "Assess Patient is on the diagram.", "tool_calls": []}

            updated, notes, _view = run_turn(
                [{"role": "user", "content":
                  "In PerformSurgery, the surgeon assesses the patient first."}],
                settings, fake,
            )
            self.assertIn("Assess Patient is on the diagram.", updated[-1]["content"])
            self.assertTrue(any("sysml" in note.lower() for note in notes))
            written = (folder / "surgery.sysml").read_text(encoding="utf-8")
            self.assertIn("perform 'Assess Patient'", written)
            self.assertIn("part def Surgeon", written)


class EmbeddedAssistantTests(unittest.TestCase):
    """Tests for the embedded assistant in the explorer."""
    
    def test_assistant_error_handling(self):
        """Chat API returns proper errors when things go wrong."""
        from assistant.config import Settings as AssistantSettings
        
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.sysml").write_text("part def TestPart {}")
            
            # Test with settings that could fail
            settings = AssistantSettings(
                base_url="http://invalid.example.com/v1",
                api_key="test_key",
                model="test-model",
                model_folder=str(folder),
                explorer_url="http://localhost:8199/",
                methodology=str(folder / "methodology.yaml"),
                host="127.0.0.1",
                port=8201,
                chat_path="/chat/completions",
                auth="bearer",
                auth_user="",
                auth_password="",
            )
            
            handler = make_handler(folder, folder / "layout.json", assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                
                # /api/session should work even with invalid backend
                session = json.load(urllib.request.urlopen(base + "/api/session"))
                self.assertIn("messages", session)
                
            finally:
                server.shutdown()
                server.server_close()
    
    def test_add_model_element_tool(self):
        """The add_model_element tool creates valid SysML following model conventions."""
        from assistant.tools import run_tool
        from assistant.config import Settings as AssistantSettings
        
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = AssistantSettings(
                base_url="http://localhost:8080/v1",
                api_key="test",
                model="test",
                model_folder=str(folder),
                explorer_url="http://localhost:8199/",
                methodology=str(folder / "methodology.yaml"),
                host="127.0.0.1",
                port=8201,
                chat_path="/chat/completions",
                auth="bearer",
                auth_user="",
                auth_password="",
            )
            
            # Add a stakeholder (person) - creates part def, not actor def
            result = run_tool("add_model_element", {
                "element_type": "stakeholder",
                "name": "Nurse",
                "description": "Healthcare professional administering treatment",
            }, settings)
            
            self.assertIn("Added part def", result)
            self.assertIn("Nurse", result)
            
            # Check the file was created with Context naming
            context_file = folder / "SystemContext.sysml"
            self.assertTrue(context_file.exists())
            content = context_file.read_text()
            self.assertIn("part def Nurse", content)
            self.assertIn("Healthcare professional", content)
            self.assertNotIn("actor def", content)  # Should be part def, not actor def
            
            # Try to add duplicate - should fail
            result = run_tool("add_model_element", {
                "element_type": "stakeholder",
                "name": "Nurse",
                "description": "Duplicate",
            }, settings)
            self.assertIn("already exists", result)
            
            # Add another stakeholder
            result = run_tool("add_model_element", {
                "element_type": "stakeholder",
                "name": "Patient",
                "description": "Person receiving care",
            }, settings)
            self.assertIn("Added part def", result)
            
            # Verify both are in the same file
            content = context_file.read_text()
            self.assertIn("part def Nurse", content)
            self.assertIn("part def Patient", content)
    
    def test_hosted_commit_path(self):
        """In hosted mode, assistant edits are committed and pushed."""
        if not shutil.which("git"):
            self.skipTest("git not available")
        
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = Path(tmp) / "repo"
            repo_dir.mkdir()
            
            # Initialize a bare git repo to simulate the remote
            bare = Path(tmp) / "bare.git"
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            
            # Initialize the working repo
            subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True)
            subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo_dir, check=True)
            
            # Create initial model
            (repo_dir / "test.sysml").write_text("part def Initial {}")
            subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
            subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=repo_dir, check=True)
            subprocess.run(["git", "push", "-u", "origin", "main"], cwd=repo_dir, check=True)
            
            # Set up sync
            from system_explorer.cloud import GitSync
            sync = GitSync(str(bare), repo_dir, "main", token=None, async_push=False)
            
            # Create a mock user
            user = {"login": "testuser", "name": "Test User", "id": 12345}
            
            # Simulate assistant writing a file
            (repo_dir / "model_elements.sysml").write_text("actor def TestActor {}")
            
            # Commit and push
            sync.commit_and_push([repo_dir / "model_elements.sysml"], "Assistant: add TestActor", user)
            
            # Verify the commit was made with proper authorship
            result = subprocess.run(
                ["git", "log", "-1", "--format=%an|%ae"],
                cwd=repo_dir,
                capture_output=True,
                text=True,
                check=True
            )
            author_line = result.stdout.strip()
            self.assertIn("Test User", author_line)
            self.assertIn("12345+testuser@users.noreply.github.com", author_line)
    
    def test_assistant_routes_in_local_mode(self):
        """Assistant routes work in local mode without auth."""
        from assistant.config import Settings as AssistantSettings
        
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.sysml").write_text(
                'package Test { part def Motor; }', encoding="utf-8"
            )
            layout_path = folder / "layout.json"
            
            assistant_settings = AssistantSettings(
                base_url="http://test.com",
                api_key="test-key",
                model="test-model",
                model_folder=str(folder),
                explorer_url="http://localhost:8199",
                methodology=str(folder / "method.yaml"),
                host="127.0.0.1",
                port=8201,
                chat_path="/chat/completions",
                auth="bearer",
                auth_user="",
                auth_password="",
            )
            
            handler = make_handler(folder, layout_path, assistant_settings=assistant_settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                
                # Check /api/session
                session = json.load(urllib.request.urlopen(base + "/api/session"))
                self.assertIn("messages", session)
                self.assertIn("configured", session)
                
                # Check assistant panel CSS
                css = urllib.request.urlopen(base + "/assistant_panel.css").read().decode()
                self.assertIn("#assistantPanel", css)
                
                # Check assistant panel JS
                js = urllib.request.urlopen(base + "/assistant_panel.js").read().decode()
                self.assertIn("assistantPanel", js)
            finally:
                server.shutdown()
                server.server_close()

    def test_session_names_the_signed_in_user(self):
        """The page learns the login. The API key stays off the session."""
        from assistant.config import Settings as AssistantSettings
        from system_explorer.cloud import SESSION_COOKIE, CloudContext, GitHubAuth

        secret = "sk-test-secret"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.sysml").write_text(
                "package Test { part def Motor; }\n", encoding="utf-8")
            settings = AssistantSettings(
                base_url="http://test.com",
                api_key=secret,
                model="test-model",
                model_folder=str(folder),
                explorer_url="http://localhost:8199",
                methodology=str(folder / "method.yaml"),
                host="127.0.0.1",
                port=8201,
                chat_path="/chat/completions",
                auth="bearer",
                auth_user="",
                auth_password="",
            )
            handler = make_handler(
                folder, folder / "layout.json", assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}"
                session = json.load(urllib.request.urlopen(base + "/api/session"))
                self.assertEqual(session["user"], "")
                self.assertNotIn(secret, json.dumps(session))
            finally:
                server.shutdown()
                server.server_close()

            auth = GitHubAuth(
                "cid", "csec", "session-secret", "https://explorer.example",
                "team/model", allowed_users=["ada"],
            )

            class Sync:
                def pull(self):
                    return None

                def commit_and_push(self, paths, message, user=None):
                    return None

            cloud = CloudContext(Sync(), auth, folder)
            handler = make_handler(
                folder, folder / "layout.json", cloud, assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}"
                cookie = SESSION_COOKIE + "=" + auth.make_session(
                    {"login": "ada", "name": "Ada", "id": 7})
                request = urllib.request.Request(
                    base + "/api/session", headers={"Cookie": cookie})
                session = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(session["user"], "ada")
                body = json.dumps(session)
                self.assertNotIn(secret, body)
                self.assertNotIn("api_key", body)
            finally:
                server.shutdown()
                server.server_close()

    def test_local_explorer_reads_assistant_settings_from_env_file(self):
        """REQ-ASSIST-020: .env values enable the chat; the environment wins."""
        from assistant.config import explorer_settings, file_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / ".env").write_text(
                "# comment\n"
                "ASSISTANT_BASE_URL=https://from-file.test/v1\n"
                "ASSISTANT_MODEL='file-model'\n"
                "ASSISTANT_API_KEY=sk-file\n",
                encoding="utf-8",
            )
            with patch("assistant.config.Path.cwd", return_value=folder):
                files = file_settings()
            self.assertEqual(files["ASSISTANT_MODEL"], "file-model")

            # Only the file: the assistant is enabled from it.
            settings = explorer_settings(folder, "", 8199, environ={}, files=files)
            self.assertIsNotNone(settings)
            self.assertEqual(settings.base_url, "https://from-file.test/v1")
            self.assertEqual(settings.model, "file-model")
            self.assertEqual(settings.api_key, "sk-file")

            # A real environment variable wins; a blank one does not.
            settings = explorer_settings(
                folder, "", 8199,
                environ={"ASSISTANT_MODEL": "env-model", "ASSISTANT_API_KEY": ""},
                files=files,
            )
            self.assertEqual(settings.model, "env-model")
            self.assertEqual(settings.api_key, "sk-file")

            # Without files (hosted mode), the file is not consulted.
            self.assertIsNone(explorer_settings(folder, "", 8199, environ={}))

    def test_env_file_lookup_survives_a_missing_repo_root(self):
        """An installed package has no repo root; the cwd .env still counts."""
        from assistant.config import file_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / ".env").write_text("ASSISTANT_MODEL=m\n", encoding="utf-8")
            with patch("assistant.config.repo_root", side_effect=RuntimeError("no repo")), \
                 patch("assistant.config.Path.cwd", return_value=folder):
                self.assertEqual(file_settings(), {"ASSISTANT_MODEL": "m"})

    def test_assistant_disabled_when_not_configured(self):
        """Explorer works when assistant is not configured."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.sysml").write_text(
                'package Test { part def Motor; }', encoding="utf-8"
            )
            layout_path = folder / "layout.json"
            
            # No assistant_settings = assistant disabled
            handler = make_handler(folder, layout_path, assistant_settings=None)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                
                # Explorer should still work
                model = json.load(urllib.request.urlopen(base + "/api/model"))
                self.assertIn("nodes", model)
                
                # Assistant routes return 404
                try:
                    urllib.request.urlopen(base + "/api/session")
                    self.fail("Expected no /api/session route")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 404)
            finally:
                server.shutdown()
                server.server_close()
    
    def test_assistant_basic_auth_in_local_mode(self):
        """Assistant respects Basic Auth in local mode."""
        import base64
        from assistant.config import Settings as AssistantSettings
        
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.sysml").write_text(
                'package Test { part def Motor; }', encoding="utf-8"
            )
            layout_path = folder / "layout.json"
            
            assistant_settings = AssistantSettings(
                base_url="http://test.com",
                api_key="test-key",
                model="test-model",
                model_folder=str(folder),
                explorer_url="http://localhost:8199",
                methodology=str(folder / "method.yaml"),
                host="127.0.0.1",
                port=8201,
                chat_path="/chat/completions",
                auth="bearer",
                auth_user="admin",
                auth_password="secret",
            )
            
            handler = make_handler(folder, layout_path, assistant_settings=assistant_settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                
                # Without auth, should fail
                try:
                    urllib.request.urlopen(base + "/api/session")
                    self.fail("Expected 401 without auth")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 401)
                
                # With correct auth, should work
                auth_string = base64.b64encode(b"admin:secret").decode()
                request = urllib.request.Request(
                    base + "/api/session",
                    headers={"Authorization": f"Basic {auth_string}"},
                )
                session = json.load(urllib.request.urlopen(request))
                self.assertIn("messages", session)
            finally:
                server.shutdown()
                server.server_close()


    def test_chat_uses_the_tool_methodology_not_the_model_folder(self):
        """A model repo has no methodology file. Chat must still answer.

        Pointing the prompt at <model>/methodology/product-development.yaml
        raised FileNotFoundError inside the request and the socket closed.
        """
        from assistant.config import explorer_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "CoolSpineSystemContext.sysml").write_text(
                "package CoolSpineSystemContext {\n    part def Patient {}\n}\n",
                encoding="utf-8",
            )
            self.assertFalse((folder / "methodology").exists())
            settings = explorer_settings(
                folder, "http://127.0.0.1:8199/", 8199,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                    "ASSISTANT_API_KEY": "sk-test",
                },
            )
            self.assertTrue(settings.methodology.is_file())
            self.assertFalse(str(settings.methodology).startswith(str(folder)))
            self.assertIsNone(settings.configuration_error())

            def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                self.assertIn("add_model_element", json.dumps(tools))
                return {"content": "What does the nurse do?", "tool_calls": []}

            handler = make_handler(folder, folder / "layout.json", assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                body = json.dumps({"messages": [
                    {"role": "user", "content": "Add a nurse to the context"},
                ]}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chat",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with patch("assistant.provider.complete", fake):
                    payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(payload.get("error"), "")
                self.assertEqual(
                    payload["messages"][-1]["content"], "What does the nurse do?"
                )
            finally:
                server.shutdown()
                server.server_close()

    def test_chat_round_trip_adds_nurse_part_def(self):
        """A mocked provider calls add_model_element; the file and the reply update."""
        from assistant.config import explorer_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "CoolSpineSystemContext.sysml").write_text(
                "package CoolSpineSystemContext {\n    part def Patient {}\n}\n",
                encoding="utf-8",
            )
            settings = explorer_settings(
                folder, "http://127.0.0.1:8199/", 8199,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                    "ASSISTANT_API_KEY": "sk-test",
                },
            )

            def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                if messages and messages[-1].get("role") == "tool":
                    return {"content": "Added Nurse to the context.", "tool_calls": []}
                return {
                    "content": "",
                    "tool_calls": [{
                        "id": "call-1",
                        "name": "add_model_element",
                        "arguments": {
                            "element_type": "stakeholder",
                            "name": "Nurse",
                            "description": (
                                "Monitors the patient during cooling. "
                                "Works beside the anesthesiologist."
                            ),
                        },
                    }],
                }

            handler = make_handler(folder, folder / "layout.json", assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                body = json.dumps({"messages": [
                    {"role": "user", "content": "She monitors the patient during cooling."},
                ]}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chat",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with patch("assistant.provider.complete", fake):
                    payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(payload.get("error"), "")
                self.assertEqual(payload["messages"][-1]["content"], "Added Nurse to the context.")
                self.assertTrue(any("model" in note.lower() for note in payload["notes"]))
                text = (folder / "CoolSpineSystemContext.sysml").read_text(encoding="utf-8")
                self.assertIn("part def Nurse", text)
                self.assertNotIn("actor def", text)
                self.assertNotIn("..", text)
                self.assertIn("Works beside the anesthesiologist.", text)
            finally:
                server.shutdown()
                server.server_close()

    def test_chat_failure_is_json_not_a_dropped_connection(self):
        from assistant.config import explorer_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "m.sysml").write_text("package M { part def A {} }\n", encoding="utf-8")
            settings = explorer_settings(
                folder, "http://127.0.0.1/", 1,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                },
            )
            handler = make_handler(folder, folder / "layout.json", assistant_settings=settings)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]

                def explode(messages, bound, tools=None, timeout=90, urlopen=None):
                    raise RuntimeError("provider boom")

                body = json.dumps({"messages": [
                    {"role": "user", "content": "Hello"},
                ]}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chat",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with patch("assistant.provider.complete", explode):
                    try:
                        urllib.request.urlopen(request, timeout=10)
                        self.fail("expected an HTTP error with a JSON body")
                    except urllib.error.HTTPError as exc:
                        payload = json.loads(exc.read().decode())
                self.assertIn("provider boom", payload["error"])
                self.assertNotIn("sk-", json.dumps(payload))
            finally:
                server.shutdown()
                server.server_close()

    def test_hosted_session_cookie_can_call_chat(self):
        """Hosted mode accepts the signed session cookie. The cookie is not why chat failed."""
        from assistant.config import explorer_settings
        from system_explorer.cloud import SESSION_COOKIE, CloudContext, GitHubAuth
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "m.sysml").write_text("package M { part def A {} }\n", encoding="utf-8")
            settings = explorer_settings(
                folder, "", 8080,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                },
            )

            class Sync:
                def pull(self):
                    return None

                def commit_and_push(self, paths, message, user=None):
                    return None

            auth = GitHubAuth(
                "cid", "csec", "session-secret", "https://explorer.example",
                "PatrykPrezyna/spine-cooling-model", allowed_users=["ada"],
            )
            cloud = CloudContext(Sync(), auth, folder)
            handler = make_handler(
                folder, folder / "layout.json", cloud, assistant_settings=settings
            )
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                base = f"http://127.0.0.1:{port}"
                try:
                    urllib.request.urlopen(base + "/api/session", timeout=10)
                    self.fail("expected 401 without a session")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 401)

                cookie = SESSION_COOKIE + "=" + auth.make_session(
                    {"login": "ada", "name": "Ada", "id": 7}
                )

                def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                    return {"content": "What does the nurse do?", "tool_calls": []}

                body = json.dumps({"messages": [
                    {"role": "user", "content": "Add a nurse to the context"},
                ]}).encode()
                request = urllib.request.Request(
                    base + "/api/chat",
                    data=body,
                    headers={
                        "Content-Type": "application/json",
                        "Cookie": cookie,
                    },
                )
                with patch("assistant.provider.complete", fake):
                    payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(payload["messages"][-1]["content"], "What does the nurse do?")
            finally:
                server.shutdown()
                server.server_close()

    def test_hosted_anonymous_access_can_call_chat(self):
        """ALLOW_ANONYMOUS lets the page through, so the assistant must too."""
        from assistant.config import explorer_settings
        from system_explorer.cloud import CloudContext
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "m.sysml").write_text("package M { part def A {} }\n", encoding="utf-8")
            settings = explorer_settings(
                folder, "", 8080,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                },
            )

            class Sync:
                def pull(self):
                    return None

                def commit_and_push(self, paths, message, user=None):
                    return None

            cloud = CloudContext(Sync(), None, folder)
            handler = make_handler(
                folder, folder / "layout.json", cloud, assistant_settings=settings
            )
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]

                def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                    return {"content": "pong", "tool_calls": []}

                body = json.dumps({"messages": [
                    {"role": "user", "content": "Say pong"},
                ]}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chat",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with patch("assistant.provider.complete", fake):
                    payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(payload["messages"][-1]["content"], "pong")
            finally:
                server.shutdown()
                server.server_close()

    def test_hosted_chat_commits_the_requirements_register_and_view(self):
        """A chat that writes the model also commits the register and the table view."""
        from assistant.config import explorer_settings
        from system_explorer.cloud import CloudContext
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "pump.sysml").write_text("package P { part def Pump; }\n", encoding="utf-8")
            (folder / "process").mkdir()
            (folder / "process" / "system_requirements.yaml").write_text(
                "system: Pump\nrequirements: []\ndeferred: []\n", encoding="utf-8"
            )
            (folder / "views").mkdir()
            (folder / "views" / "system-requirements.json").write_text("{}\n", encoding="utf-8")
            (folder / "views" / "context.json").write_text("{}\n", encoding="utf-8")
            (folder / "views" / "stakeholders.json").write_text("{}\n", encoding="utf-8")
            (folder / "views" / "other.json").write_text("{}\n", encoding="utf-8")
            settings = explorer_settings(
                folder, "", 8080,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                },
            )
            committed = {}

            class Sync:
                def pull(self):
                    return None

                def commit_and_push(self, paths, message, user=None):
                    committed["paths"] = [Path(path).name for path in paths]
                    committed["message"] = message

            cloud = CloudContext(Sync(), None, folder)
            handler = make_handler(
                folder, folder / "layout.json", cloud, assistant_settings=settings
            )
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]

                def fake(body, bound, complete):
                    return {
                        "messages": [{"role": "assistant", "content": "done"}],
                        "notes": ["Updated the model from the system requirements register."],
                    }

                body = json.dumps({"messages": [
                    {"role": "user", "content": "Apply the requirements"},
                ]}).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chat",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with patch("assistant.server.chat_payload", fake):
                    payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertEqual(payload["messages"][-1]["content"], "done")
                self.assertEqual(
                    committed["message"], "Assistant: update model"
                )
                self.assertIn("pump.sysml", committed["paths"])
                self.assertIn("system_requirements.yaml", committed["paths"])
                self.assertIn("system-requirements.json", committed["paths"])
                self.assertIn("context.json", committed["paths"])
                self.assertIn("stakeholders.json", committed["paths"])
                self.assertNotIn("other.json", committed["paths"])
            finally:
                server.shutdown()
                server.server_close()

    def test_panel_assets_are_in_the_wheel(self):
        """pip install (the Docker image) must ship the chat panel files."""
        import zipfile
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", tmp, str(root)],
                stdout=subprocess.DEVNULL,
            )
            wheels = list(Path(tmp).glob("*.whl"))
            self.assertEqual(len(wheels), 1)
            names = zipfile.ZipFile(wheels[0]).namelist()
        self.assertIn("system_explorer/assistant_panel.js", names)
        self.assertIn("system_explorer/assistant_panel.css", names)
        self.assertIn(
            "system_explorer/examples/insulin-pump/InsulinPumpContext.sysml",
            names,
        )
        self.assertIn(
            "system_explorer/examples/insulin-pump/views/occlusion.json",
            names,
        )
        self.assertIn(
            "system_explorer/examples/insulin-pump/project.json", names,
        )
        page = (root / "src" / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn("function refreshAfterAssistantEdit", page)


class TraceLinkParserTests(unittest.TestCase):
    """Stakeholder features and derivation dependencies are trace edges."""

    def test_stakeholder_feature_and_derivation_dependency(self):
        model = parse_sysml("""
        package P {
            part def Surgeon;
            requirement def UserNeed;
            requirement <'NEED-1'> Warm : UserNeed {
                stakeholder surgeon : Surgeon;
            }
            requirement <'REQ-1'> Heat;
            #derivation dependency deriveHeat from 'REQ-1' to 'NEED-1';
        }
        """)
        self.assertEqual(model["warnings"], [])
        stakeholders = edges_of(model, "stakeholder")
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in stakeholders],
            [("P::Warm", "P::Surgeon", "surgeon")],
        )
        derived = edges_of(model, "derive")
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in derived],
            [("P::Heat", "P::Warm", "«derive»")],
        )

    def test_second_stakeholder_role_of_the_same_type_is_one_edge(self):
        model = parse_sysml("""
        package P {
            part def Surgeon;
            requirement def Need {
                stakeholder lead : Surgeon;
                stakeholder backup : Surgeon;
            }
        }
        """)
        self.assertEqual(len(edges_of(model, "stakeholder")), 1)
        self.assertEqual(model["warnings"], [])

    def test_unresolved_stakeholder_and_derive_warn(self):
        model = parse_sysml("""
        package P {
            requirement def Need {
                stakeholder ghost : Nobody;
            }
            #derivation dependency d from Missing to Need;
        }
        """)
        self.assertEqual(edges_of(model, "stakeholder"), [])
        self.assertEqual(edges_of(model, "derive"), [])
        text = " ".join(model["warnings"])
        self.assertIn("Nobody", text)
        self.assertIn("Missing", text)

    def test_derivation_connection_book_form(self):
        model = parse_sysml("""
        package P {
            requirement <'NEED-1'> Warm;
            requirement <'REQ-1'> Heat;
            #derivation connection {
                end #original ::> 'NEED-1';
                end #derive ::> 'REQ-1';
            }
        }
        """)
        self.assertEqual(model["warnings"], [])
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in edges_of(model, "derive")],
            [("P::Heat", "P::Warm", "«derive»")],
        )
        reversed_ends = parse_sysml("""
        package P {
            requirement def Warm;
            requirement def Heat;
            #derivation connection deriveHeat {
                end #derive ::> Heat;
                end #original ::> Warm;
            }
        }
        """)
        self.assertEqual(reversed_ends["warnings"], [])
        self.assertEqual(
            [(e["from"], e["to"]) for e in edges_of(reversed_ends, "derive")],
            [("P::Heat", "P::Warm")],
        )

    def test_refinement_and_trace_dependencies(self):
        model = parse_sysml("""
        package P {
            requirement def Warm;
            requirement def Heat;
            #refinement dependency r from Heat to Warm;
            #trace dependency t from Heat to Warm;
        }
        """)
        self.assertEqual(model["warnings"], [])
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in edges_of(model, "refine")],
            [("P::Heat", "P::Warm", "«refine»")],
        )
        self.assertEqual(
            [(e["from"], e["to"], e["label"]) for e in edges_of(model, "trace")],
            [("P::Heat", "P::Warm", "«trace»")],
        )

    def test_unresolved_derivation_connection_warns(self):
        model = parse_sysml("""
        package P {
            requirement def Warm;
            #derivation connection {
                end #original ::> Warm;
                end #derive ::> Missing;
            }
        }
        """)
        self.assertEqual(edges_of(model, "derive"), [])
        self.assertTrue(any("Missing" in warning for warning in model["warnings"]))
        incomplete = parse_sysml("""
        package P {
            #derivation connection {
                end #original ::> Warm;
            }
        }
        """)
        self.assertEqual(edges_of(incomplete, "derive"), [])
        self.assertTrue(any(
            "end #original and end #derive" in warning
            for warning in incomplete["warnings"]
        ))


class ModelEditTests(unittest.TestCase):
    """Quick-add writes standard SysML and the explorer's own check accepts it."""

    def test_stakeholder_use_case_and_actor_round_trip(self):
        from system_explorer.model_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "CoolSpineSystemContext.sysml").write_text(
                "package CoolSpineSystemContext {\n    part def Patient;\n}\n",
                encoding="utf-8",
            )
            added = apply_edit(folder, {
                "action": "add_stakeholder",
                "name": "the nurse",
                "description": "Watches the patient during cooling.",
            })
            self.assertTrue(added["ok"], added)
            self.assertEqual(added["addedIds"], ["CoolSpineSystemContext::TheNurse"])
            text = (folder / "CoolSpineSystemContext.sysml").read_text(encoding="utf-8")
            self.assertIn("part def TheNurse", text)
            self.assertIn("Watches the patient during cooling.", text)
            self.assertNotIn("actor def", text)

            case = apply_edit(folder, {
                "action": "add_use_case",
                "name": "Deliver cooling",
                "description": "Cool the patient to the target.",
            })
            self.assertTrue(case["ok"], case)
            use_text = (folder / "UseCases.sysml").read_text(encoding="utf-8")
            self.assertIn("use case def DeliverCooling", use_text)
            self.assertIn("package UseCases", use_text)

            linked = apply_edit(folder, {
                "action": "link_actor",
                "stakeholder": "TheNurse",
                "useCase": "DeliverCooling",
            })
            self.assertTrue(linked["ok"], linked)
            use_text = (folder / "UseCases.sysml").read_text(encoding="utf-8")
            self.assertIn("actor theNurse : TheNurse;", use_text)
            self.assertIn("private import CoolSpineSystemContext::*;", use_text)
            self.assertIn("CoolSpineSystemContext::TheNurse", linked["showIds"])
            self.assertIn("UseCases::DeliverCooling", linked["showIds"])

            again = apply_edit(folder, {
                "action": "link_actor",
                "stakeholder": "TheNurse",
                "useCase": "DeliverCooling",
            })
            self.assertFalse(again["ok"])
            self.assertIn("already", again["error"])

            dup = apply_edit(folder, {"action": "add_stakeholder", "name": "TheNurse"})
            self.assertFalse(dup["ok"])

            env = os.environ.copy()
            env["PYTHONPATH"] = str(SRC)
            checked = subprocess.run(
                [sys.executable, "-m", "system_explorer", str(folder), "--check"],
                capture_output=True, text=True, env=env,
            )
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            self.assertIn("no warnings", checked.stdout)

    def test_plain_words_and_refused_names(self):
        from system_explorer.model_edit import upper_camel, apply_edit
        self.assertEqual(upper_camel("Nurse"), "Nurse")
        self.assertEqual(upper_camel("notified body"), "NotifiedBody")
        self.assertIsNone(upper_camel("123"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "m.sysml").write_text("package M { part def A; }\n", encoding="utf-8")
            refused = apply_edit(folder, {"action": "add_stakeholder", "name": "..."})
            self.assertFalse(refused["ok"])
            self.assertFalse(list(folder.glob("*Context.sysml")))

    def test_restore_rejects_paths_outside_the_folder(self):
        from system_explorer.model_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "m.sysml").write_text("package M { part def A; }\n", encoding="utf-8")
            bad = apply_edit(folder, {"action": "restore_files", "files": [
                {"name": "../evil.sysml", "text": "package X { part def Z; }\n"},
            ]})
            self.assertFalse(bad["ok"])
            self.assertFalse((folder.parent / "evil.sysml").exists())
            wiped = apply_edit(folder, {"action": "restore_files", "files": [
                {"name": "m.sysml", "text": ""},
            ]})
            self.assertTrue(wiped["ok"], wiped)
            self.assertFalse((folder / "m.sysml").exists())

    def test_http_edit_and_hosted_commit(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "SystemContext.sysml").write_text(
                "package SystemContext {\n}\n", encoding="utf-8",
            )
            commits = []

            class Sync:
                def pull(self):
                    return None

                def commit_and_push(self, paths, message, user=None):
                    commits.append((paths, message, user))

            class Auth:
                def session_user(self, cookie):
                    return {"login": "ada", "name": "Ada", "id": 7}

            cloud = SimpleNamespace(sync=Sync(), auth=Auth(), repo_root=folder)
            handler = make_handler(folder, folder / "layout.json", cloud)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                body = json.dumps({
                    "action": "add_stakeholder",
                    "name": "Surgeon",
                    "description": "Uses the device.",
                }).encode()
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/model/edit",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                payload = json.load(urllib.request.urlopen(request, timeout=10))
                self.assertTrue(payload["ok"], payload)
                self.assertEqual(commits[0][1], "Add stakeholder Surgeon")
                self.assertEqual(commits[0][2]["login"], "ada")
                text = (folder / "SystemContext.sysml").read_text(encoding="utf-8")
                self.assertIn("part def Surgeon", text)
            finally:
                server.shutdown()
                server.server_close()


def _stakeholder_project(folder):
    """A copy of the worked example's stakeholder files: register, SysML, view."""
    example = Path(__file__).resolve().parents[1] / "methodology" / "example"
    folder = Path(folder)
    for name in ("stakeholders.sysml", "stakeholder_needs.sysml"):
        shutil.copy(example / name, folder / name)
    (folder / "process").mkdir(exist_ok=True)
    for name in ("stakeholders.yaml", "stakeholders_state.yaml", "needs_state.yaml"):
        shutil.copy(example / "process" / name, folder / "process" / name)
    (folder / "views").mkdir(exist_ok=True)
    shutil.copy(example / "views" / "stakeholders.json",
                folder / "views" / "stakeholders.json")
    return folder


class StakeholderViewEditTests(unittest.TestCase):
    """Spec 0037: the Stakeholders view edits the register, then regenerates."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_stakeholder_tool()

    def _register(self, folder):
        return self.tool.load_yaml_file(Path(folder) / "process" / "stakeholders.yaml")

    def _owner_and_need(self, folder, need_name):
        for person in self._register(folder)["stakeholders"]:
            for need in person.get("needs") or []:
                if need["name"] == need_name:
                    return person["name"], need
        return None, None

    def test_add_stakeholder_and_need_write_the_register_and_the_model(self):
        from system_explorer.stakeholder_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = _stakeholder_project(tmp)
            added = apply_edit(folder, {
                "action": "add_stakeholder", "name": "the anesthetist",
                "description": "Watches vital signs.",
                "category": "customer", "relation": "affected",
            })
            self.assertTrue(added["ok"], added)
            self.assertEqual(added["addedIds"], ["Stakeholders::TheAnesthetist"])
            self.assertIn("process/stakeholders.yaml", added["changed"])
            people = {p["name"]: p for p in self._register(folder)["stakeholders"]}
            self.assertEqual(people["TheAnesthetist"]["category"], "customer")
            self.assertEqual(people["TheAnesthetist"]["relation"], "affected")
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("part def TheAnesthetist :> Customer", text)
            self.assertIn("Watches vital signs.", text)

            need = apply_edit(folder, {
                "action": "add_need", "stakeholder": "TheAnesthetist",
                "text": "The anesthetist needs to read the fluid temperature at a glance.",
                "name": "Readable temperature",
            })
            self.assertTrue(need["ok"], need)
            self.assertEqual(need["addedIds"], ["StakeholderNeeds::ReadableTemperature"])
            owner, entry = self._owner_and_need(folder, "ReadableTemperature")
            self.assertEqual(owner, "TheAnesthetist")
            self.assertEqual(entry["id"], "NEED-8")  # after NEED-7, the highest
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("requirement <'NEED-8'> ReadableTemperature", needs)
            self.assertIn("stakeholder theAnesthetist : TheAnesthetist;", needs)
            state = (folder / "process" / "needs_state.yaml").read_text(encoding="utf-8")
            self.assertIn("NEED-8", state)
            model, _paths = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])

            dup = apply_edit(folder, {"action": "add_stakeholder", "name": "Nurse"})
            self.assertFalse(dup["ok"])
            self.assertIn("already", dup["error"])

    def test_connect_and_disconnect_a_need(self):
        from system_explorer.stakeholder_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = _stakeholder_project(tmp)
            linked = apply_edit(folder, {
                "action": "connect", "a": "Nurse", "b": "StableTemperature",
            })
            self.assertTrue(linked["ok"], linked)
            owner, need = self._owner_and_need(folder, "StableTemperature")
            self.assertEqual(owner, "Surgeon")
            self.assertEqual(need["also_stated_by"], ["Nurse"])
            model, _paths = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            ends = {
                e["to"] for e in edges_of(model, "stakeholder")
                if e["from"] == "StakeholderNeeds::StableTemperature"
            }
            self.assertEqual(ends, {"Stakeholders::Surgeon", "Stakeholders::Nurse"})

            again = apply_edit(folder, {
                "action": "connect", "a": "StableTemperature", "b": "Nurse",
            })
            self.assertFalse(again["ok"])
            self.assertIn("already", again["error"])
            wrong = apply_edit(folder, {"action": "connect", "a": "Nurse", "b": "Surgeon"})
            self.assertFalse(wrong["ok"])

            # Removing the owner hands the need to the stakeholder who shares it.
            moved = apply_edit(folder, {
                "action": "disconnect", "need": "StableTemperature",
                "stakeholder": "Surgeon",
            })
            self.assertTrue(moved["ok"], moved)
            owner, need = self._owner_and_need(folder, "StableTemperature")
            self.assertEqual(owner, "Nurse")
            self.assertNotIn("also_stated_by", need)

            # The last connection stays: a need is always stated by someone.
            last = apply_edit(folder, {
                "action": "disconnect", "need": "StableTemperature",
                "stakeholder": "Nurse",
            })
            self.assertFalse(last["ok"])
            self.assertIn("no other stakeholder", last["error"])

    def test_undo_puts_the_register_and_the_model_back(self):
        from system_explorer.model_edit import apply_edit as model_edit
        from system_explorer.stakeholder_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = _stakeholder_project(tmp)
            register = (folder / "process" / "stakeholders.yaml").read_text(encoding="utf-8")
            needs = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            linked = apply_edit(folder, {
                "action": "connect", "a": "Patient", "b": "StableTemperature",
            })
            self.assertTrue(linked["ok"], linked)
            undone = model_edit(folder, {
                "action": "restore_files",
                "files": [{"name": f["name"], "text": f["before"]} for f in linked["files"]],
            })
            self.assertTrue(undone["ok"], undone)
            self.assertIn("process/stakeholders.yaml", undone["changed"])
            self.assertEqual(
                (folder / "process" / "stakeholders.yaml").read_text(encoding="utf-8"),
                register)
            self.assertEqual(
                (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8"), needs)
            # Only process/*.yaml joins the bare *.sysml files; a view goes
            # back only as JSON (spec 0072).
            for name in ("process/../x.yaml", "views/stakeholders.json", "process/a.sysml"):
                refused = model_edit(folder, {
                    "action": "restore_files", "files": [{"name": name, "text": "x"}],
                })
                self.assertFalse(refused["ok"], name)

    def test_hand_written_stakeholders_are_not_edited(self):
        from system_explorer.stakeholder_edit import apply_edit, options
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "stakeholders.sysml").write_text(
                "package Stakeholders {\n    part def Nurse;\n}\n", encoding="utf-8")
            info = options(folder)
            self.assertFalse(info["editable"])
            self.assertIn("by hand", info["reason"])
            refused = apply_edit(folder, {"action": "add_stakeholder", "name": "Surgeon"})
            self.assertFalse(refused["ok"])
            self.assertFalse((folder / "process").exists())

    def test_empty_project_starts_a_register(self):
        from system_explorer.stakeholder_edit import apply_edit, options
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            info = options(folder)
            self.assertTrue(info["editable"])
            self.assertEqual(info["nextNeedId"], "NEED-1")
            self.assertIn("customer", [c["id"] for c in info["categories"]])
            self.assertIn("affected", [r["id"] for r in info["relations"]])
            added = apply_edit(folder, {"action": "add_stakeholder", "name": "Nurse"})
            self.assertTrue(added["ok"], added)
            self.assertTrue((folder / "process" / "stakeholders.yaml").is_file())
            self.assertIn("part def Nurse", (folder / "stakeholders.sysml").read_text(
                encoding="utf-8"))

    def test_shared_need_in_the_register(self):
        """`also_stated_by` adds stakeholder parameters and counts as a need."""
        methodology = Path(__file__).resolve().parents[1] / "methodology" / "product-development.yaml"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "process").mkdir()
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: Pump\n"
                "stakeholders:\n"
                "  - name: Surgeon\n"
                "    needs:\n"
                "      - id: NEED-1\n"
                "        name: StableTemperature\n"
                "        text: The surgeon needs a stable temperature.\n"
                "        also_stated_by:\n"
                "          - Nurse\n"
                "  - name: Nurse\n",
                encoding="utf-8")
            result = self.tool.execute("apply", folder, methodology, self.tool.NEEDS_ACTIVITY_ID)
            self.assertEqual(result.code, 0, result.report)
            text = (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
            self.assertIn("stakeholder surgeon : Surgeon;", text)
            self.assertIn("stakeholder nurse : Nurse;", text)
            self.assertNotIn("Stakeholders: Surgeon", text)
            errors = self.tool.validate_register({
                "system": "Pump",
                "stakeholders": [{"name": "Surgeon", "needs": [{
                    "id": "NEED-1", "name": "Stable", "text": "x",
                    "also_stated_by": ["Ghost"],
                }]}],
            }, methodology)
            self.assertTrue(any("Ghost" in e for e in errors), errors)

    def test_chat_keeps_shared_needs_in_step(self):
        """A stakeholder the chat removes drops out of `also_stated_by`."""
        from assistant.tools import _prune_shared
        people = _prune_shared([
            {"name": "Surgeon", "needs": [
                {"id": "NEED-1", "name": "A", "text": "x",
                 "also_stated_by": ["Nurse", "Ghost", "Surgeon"]},
                {"id": "NEED-2", "name": "B", "text": "y", "also_stated_by": ["Ghost"]},
            ]},
            {"name": "Nurse", "needs": []},
        ])
        self.assertEqual(people[0]["needs"][0]["also_stated_by"], ["Nurse"])
        self.assertNotIn("also_stated_by", people[0]["needs"][1])

    def test_http_routes(self):
        with ServerFixture() as srv:
            _stakeholder_project(srv.folder)
            info = json.loads(srv.get("/api/stakeholders"))
            self.assertTrue(info["editable"], info)
            self.assertIn("Nurse", info["stakeholders"])
            done = json.loads(srv.post("/api/stakeholders", {
                "action": "connect", "a": "Patient", "b": "StopWithoutDelay",
            }))
            self.assertTrue(done["ok"], done)
            self.assertIn("process/stakeholders.yaml", done["changed"])
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                srv.post("/api/stakeholders", {"action": "nonsense"})
            self.assertEqual(ctx.exception.code, 400)
            self.assertIn("Unknown edit", json.loads(ctx.exception.read())["error"])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class StakeholderBarDomTests(unittest.TestCase):
    """Spec 0037: the bar's buttons and a click-to-connect, run against stubs."""

    def test_connect_click_sends_one_stakeholder_and_one_need(self):
        js = viewer_js("// ---------------------------------------------------------------- stakeholder edits",
                       "function wireStakeholderEditing")
        setup = "\n".join([
            "document.body.innerHTML += '<div id=\"stakeholderBar\" class=\"hidden\">"
            "<button id=\"shAddBtn\"></button><button id=\"shNeedBtn\"></button>"
            "<button id=\"shConnectBtn\"></button><button id=\"shDisconnectBtn\"></button>"
            "<span id=\"stakeholderHint\"></span></div>';",
            "function edgeKey(d) { return d.kind + '|' + d.from + '|' + d.to + '|' + (d.label || ''); }",
            "let model = { nodes: [] };",
            "let mode = 'bdd';",
            "let expertMode = true;",
            "let activeViewId = 'stakeholders';",
            "let activeView = { id: 'stakeholders', elements: [] };",
            "let selection = null;",
            "let nodes = {",
            "  'Stakeholders::Nurse': { data: { name: 'Nurse' } },",
            "  'Stakeholders::Surgeon': { data: { name: 'Surgeon' } },",
            "  'StakeholderNeeds::Stable': { data: { name: 'Stable' } },",
            "};",
            "let edges = [{ data: { kind: 'stakeholder', from: 'StakeholderNeeds::Stable',",
            "  to: 'Stakeholders::Surgeon', label: 'surgeon' } }];",
            js,
            "stakeholderInfoKey = 'stakeholders';",
            "stakeholderInfo = { editable: true, stakeholders: ['Nurse', 'Surgeon'],",
            "  needs: [{ name: 'Stable' }] };",
            "const sent = [];",
            "stakeholderEdit = body => { sent.push(body); };",
            "selection = { type: 'node', id: 'Stakeholders::Nurse' };",
            "syncStakeholderBar();",
            "const connectOn = !document.getElementById('shConnectBtn').disabled;",
            "const dropOff = document.getElementById('shDisconnectBtn').disabled;",
            "shConnectFrom = 'Stakeholders::Nurse';",
            "syncStakeholderBar();",
            "const hint = document.getElementById('stakeholderHint').textContent;",
            "finishStakeholderConnect('Stakeholders::Surgeon');",
            "const samePair = sent.length;",
            "shConnectFrom = 'Stakeholders::Nurse';",
            "finishStakeholderConnect('StakeholderNeeds::Stable');",
            "selection = { type: 'edge', key: edgeKey(edges[0].data) };",
            "syncStakeholderBar();",
            "const dropOn = !document.getElementById('shDisconnectBtn').disabled;",
            "disconnectStakeholderEdge(edges[0]);",
        ])
        got = run_js(setup, """({
          shown: !document.getElementById('stakeholderBar').classList.contains('hidden'),
          connectOn, dropOff, dropOn, hint, samePair, sent
        })""")
        self.assertTrue(got["shown"])
        self.assertTrue(got["connectOn"])
        self.assertTrue(got["dropOff"])
        self.assertTrue(got["dropOn"])
        self.assertEqual(got["hint"], "Click the need this stakeholder states")
        self.assertEqual(got["samePair"], 0)  # two stakeholders: nothing sent
        self.assertEqual(got["sent"], [
            {"action": "connect", "a": "Nurse", "b": "Stable"},
            {"action": "disconnect", "need": "Stable", "stakeholder": "Surgeon"},
        ])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class TraceAndInterviewDomTests(unittest.TestCase):
    """The traceability view dims a thread; interview views show quick-add."""

    TRACE = """
    package Ctx {
        part def Surgeon;
        part def Nurse;
        part def Device;
        use case def Cool {
            actor surgeon : Surgeon;
            subject device : Device;
            satisfy requirement 'REQ-1';
        }
        requirement <'NEED-1'> Warm {
            stakeholder surgeon : Surgeon;
        }
        requirement <'REQ-1'> Heat;
        #derivation dependency d from 'REQ-1' to 'NEED-1';
        verification def Check {
            objective { verify requirement 'REQ-1'; }
        }
    }
    """

    def test_trace_closure_highlights_the_thread_and_dims_the_rest(self):
        model = parse_sysml(self.TRACE)
        js = viewer_js("const TRACE_KINDS", "function selectNode")
        ids = [n["id"] for n in model["nodes"]]
        edge_json = json.dumps([
            {"kind": e["kind"], "from": e["from"], "to": e["to"],
             "label": e.get("label") or ""}
            for e in model["edges"]
        ])
        setup = "\n".join([
            "function edgeKey(d) { return d.kind + '|' + d.from + '|' + d.to + '|' + (d.label || ''); }",
            "function isTraceView(v) {",
            "  if (!v || v.kind === 'activity') return false;",
            "  return ((v.name || '') + ' ' + (v.id || '')).toLowerCase().includes('trace');",
            "}",
            "function makeEl() { const d = document.createElement('div'); document.body.appendChild(d); return d; }",
            f"const ids = {json.dumps(ids)};",
            "let nodes = {};",
            "for (const id of ids) nodes[id] = { el: makeEl() };",
            f"const rawEdges = {edge_json};",
            "let edges = rawEdges.map(data => ({ data, el: makeEl() }));",
            "let selection = null;",
            "let activeView = { id: 'traceability', name: 'Traceability', kind: 'bdd' };",
            "let mode = 'bdd';",
            "function syncActivityBar() {}",
            js,
            "selection = { type: 'node', id: 'Ctx::Heat' };",
            "applySelection();",
        ])
        got = run_js(setup, """({
          focus: document.body.classList.contains('trace-focus'),
          heat: nodes['Ctx::Heat'].el.classList.contains('sel'),
          warm: nodes['Ctx::Warm'].el.classList.contains('hl'),
          surgeon: nodes['Ctx::Surgeon'].el.classList.contains('hl'),
          cool: nodes['Ctx::Cool'].el.classList.contains('hl'),
          check: nodes['Ctx::Check'].el.classList.contains('hl'),
          nurse: nodes['Ctx::Nurse'].el.className,
          derive: edges.find(e => e.data.kind === 'derive').el.classList.contains('hl'),
          satisfy: edges.find(e => e.data.kind === 'satisfy').el.classList.contains('hl')
        })""")
        self.assertTrue(got["focus"])
        self.assertTrue(got["heat"])
        self.assertTrue(got["warm"])
        self.assertTrue(got["surgeon"])
        self.assertTrue(got["cool"])
        self.assertTrue(got["check"])
        self.assertNotIn("hl", got["nurse"])
        self.assertNotIn("sel", got["nurse"])
        self.assertTrue(got["derive"])
        self.assertTrue(got["satisfy"])

    def test_click_on_a_trace_view_opens_the_sheet_too(self):
        # spec 0086 (was: the trace view kept the sheet closed)
        page = VIEWER_HTML.read_text(encoding="utf-8")
        self.assertNotIn("if (isTraceView(activeView)) hideSheet();", page)
        self.assertIn("  showSheet(nodeEl.dataset.id);\n});", page)

    def test_use_case_view_shows_quick_add_and_trace_view_does_not(self):
        elements = [n["id"] for n in parse_sysml(self.TRACE)["nodes"]]
        views = {
            "use-cases": {
                "name": "Use cases", "elements": elements, "nodes": {},
                "hiddenEdges": [], "view": None, "options": {},
            },
        }
        srv = ServerFixture(text=self.TRACE, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "use-cases", "home": False}),
                encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn('id="quickAdd"', dom)
            self.assertNotRegex(dom, r'<div id="quickAdd"[^>]*class="hidden"')
            self.assertIn("Stakeholder", dom)
            self.assertIn("Use case", dom)
            self.assertNotIn("trace-view", dom.split("<body", 1)[-1][:80])
        finally:
            srv.close()

        views = {
            "traceability": {
                "name": "Traceability", "elements": elements, "nodes": {},
                "hiddenEdges": [], "view": None, "options": {},
            },
        }
        srv = ServerFixture(text=self.TRACE, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "traceability", "home": False}),
                encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn('id="quickAdd" class="hidden"', dom)
            self.assertRegex(dom, r"<body[^>]*trace-view")
            self.assertNotIn('class="sheet"', dom.split("<body", 1)[0] + "BODY")
            self.assertNotRegex(dom, r"<body[^>]*\bsheet\b")
        finally:
            srv.close()

    def test_context_view_hides_quick_add(self):
        # spec 0003 amendment: the context diagram has no quick-add bar
        page = VIEWER_HTML.read_text(encoding="utf-8")
        body = page.split("function isInterviewView(v) {", 1)[1].split("\n}", 1)[0]
        self.assertNotIn('"context"', body)
        elements = [n["id"] for n in parse_sysml(self.TRACE)["nodes"]]
        views = {
            "context": {
                "name": "Context", "elements": elements, "nodes": {},
                "hiddenEdges": [], "view": None, "options": {},
            },
        }
        srv = ServerFixture(text=self.TRACE, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "context", "home": False}),
                encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn('id="quickAdd" class="hidden"', dom)
        finally:
            srv.close()

    def test_activity_view_hides_quick_add(self):
        views = {
            "activity-context": {
                "name": "Context activity", "kind": "activity",
                "activityOwner": "Ctx::Cool",
                "elements": [], "nodes": {}, "hiddenEdges": [],
                "view": None, "options": {},
            },
        }
        srv = ServerFixture(text=self.TRACE, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "activity-context"}),
                encoding="utf-8")
            dom = dump_dom(srv.url)
            self.assertIn('id="quickAdd" class="hidden"', dom)
            self.assertNotRegex(dom, r"<body[^>]*trace-view")
        finally:
            srv.close()

    def test_save_status_and_undo_buttons_are_on_the_toolbar(self):
        srv = ServerFixture(text=self.TRACE, views={
            "v": {"name": "Plain", "elements": [], "nodes": {},
                  "hiddenEdges": [], "view": None, "options": {}},
        })
        try:
            dom = dump_dom(srv.url)
            self.assertIn('id="undoBtn"', dom)
            self.assertIn('id="redoBtn"', dom)
            self.assertIn(">All changes saved<", dom)
            self.assertIn("Saving", (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8"))
        finally:
            srv.close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class RequirementsTableTests(unittest.TestCase):
    """Spec 0087: a requirements view is a table grouped by need."""

    MODEL = """
    package Req {
        part def Surgeon;
        part def Device;
        use case def Cool {
            subject device : Device;
            satisfy requirement 'REQ-1';
        }
        requirement <'NEED-2'> Quiet {
            stakeholder surgeon : Surgeon;
        }
        requirement <'NEED-1'> Warm {
            stakeholder surgeon : Surgeon;
            doc /* The patient stays warm. */
        }
        requirement <'REQ-10'> Sub;
        requirement <'REQ-1'> Heat {
            doc /* The device shall heat. */
        }
        requirement <'REQ-3'> Loose;
        #derivation dependency d1 from 'REQ-1' to 'NEED-1';
        #derivation dependency d2 from 'REQ-10' to 'REQ-1';
        verification def Check {
            objective { verify requirement 'REQ-1'; }
        }
    }
    """
    ELEMENTS = ["Req::Quiet", "Req::Warm", "Req::Sub", "Req::Heat", "Req::Loose"]

    def test_requirements_are_grouped_under_their_need(self):
        model = parse_sysml(self.MODEL)
        code = viewer_js("function reqSortKey(n)", "function reqTableShown")
        got = run_js(
            f"const M = {json.dumps(model)};\n" + code,
            f"""(() => {{
              const t = requirementTable(M.nodes, M.edges, {json.dumps(self.ELEMENTS + ['Gone::X'])});
              return {{
                groups: t.groups.map(g => [g.need.shortName,
                  g.statedBy.map(s => s.name), g.rows.map(r => r.node.shortName)]),
                loose: t.loose.map(r => r.node.shortName),
                sat: t.groups[0].rows[0].satisfiedBy.map(n => n.name),
                ver: t.groups[0].rows[0].verifiedBy.map(n => n.name),
                cols: [t.satisfy, t.verify],
              }};
            }})()""")
        # needs sort by id; a chained requirement sits under the root need;
        # a need with nothing derived is kept; ids sort numerically
        self.assertEqual(got["groups"], [
            ["NEED-1", ["Surgeon"], ["REQ-1", "REQ-10"]],
            ["NEED-2", ["Surgeon"], []],
        ])
        self.assertEqual(got["loose"], ["REQ-3"])
        self.assertEqual(got["sat"], ["Cool"])
        self.assertEqual(got["ver"], ["Check"])
        self.assertEqual(got["cols"], [True, True])

    def test_only_a_requirements_view_is_a_table(self):
        code = viewer_js("// A requirements view (spec 0087)",
                         "// The system context view")
        setup = ("function isTraceView(v) { return !!v && v.kind !== 'activity'"
                 " && ((v.name||'') + ' ' + (v.id||'')).toLowerCase().includes('trace'); }\n"
                 + code)
        got = run_js(setup, """[
          isRequirementsTableView({id: 'system-requirements', name: 'System requirements'}),
          isRequirementsTableView({id: 'traceability', name: 'Requirements trace'}),
          isRequirementsTableView({id: 'context', name: 'Context'}),
          isRequirementsTableView({id: 'a', name: 'Requirements', kind: 'activity'}),
        ]""")
        self.assertEqual(got, [True, False, False, False])

    def test_requirements_view_opens_as_a_table(self):
        views = {"system-requirements": {
            "name": "System requirements", "elements": self.ELEMENTS,
            "nodes": {}, "hiddenEdges": [], "view": None, "options": {},
        }}
        srv = ServerFixture(text=self.MODEL, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "system-requirements", "home": False}),
                encoding="utf-8")
            dom = dump_dom(srv.url + "/?view=system-requirements")
            self.assertRegex(dom, r"<body[^>]*req-table")
            self.assertNotRegex(dom, r'<div id="reqTable"[^>]* hidden')
            self.assertRegex(dom, r'class="rt-need"[^>]*data-id="Req::Warm"')
            self.assertIn('class="rt-req" data-id="Req::Heat"', dom)
            self.assertIn("Satisfied by", dom)
            self.assertIn("Stated by Surgeon", dom)
            self.assertIn("No requirement is derived from this need yet.", dom)
            self.assertIn("Not derived from a need", dom)
            self.assertIn(">Needs only<", dom)
            self.assertIn(">Table<", dom)
            # no title block above the table
            table = dom.split('id="reqTable"', 1)[1].split("<table", 1)[0]
            self.assertNotIn("<h1", table)
            self.assertNotIn("requirements from", table)
        finally:
            srv.close()

    def _table_page(self, then):
        model = parse_sysml(self.MODEL)
        code = viewer_js("function reqSortKey(n)",
                         "// validation warnings from the parser")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", \'<div id="reqTable"></div>\');',
            f"let model = {json.dumps(model)};",
            "let mode = 'bdd', selection = null, sheetShown = 0;",
            f"let activeView = {{ id: 'system-requirements', name: 'System requirements', elements: {json.dumps(self.ELEMENTS)} }};",
            "function isRequirementsTableView(v) { return true; }",
            "function applySelection() {}",
            "function hideSheet() {}",
            "function clearSelection() { selection = null; markReqTableRow(); }",
            "function selectNode(id) { selection = { type: 'node', id }; markReqTableRow(true); }",
            code,
            "renderReqTable();",
            "const P = document.getElementById('reqTable');",
            "const folded = () => [...P.querySelectorAll('tbody')].map(b => b.classList.contains('folded'));",
            "const btn = () => P.querySelector('.rt-foldall');",
            "const need = id => P.querySelector('tr.rt-need[data-id=\"' + id + '\"]');",
            then,
        ])
        return setup

    def test_needs_only_folds_every_requirement(self):
        setup = self._table_page("""
          const out = { start: folded(), label: btn().textContent };
          btn().click();
          out.all = folded(); out.label2 = btn().textContent;
          need('Req::Warm').click();
          out.one = folded();
          btn().click();
          out.back = folded();
          selectNode('Req::Heat');
          out.picked = folded();
          out.sel = P.querySelector('tr.sel').dataset.id;
        """)
        got = run_js(setup, "out")
        # groups: NEED-1 (2 rows), NEED-2 (none), the loose REQ-3
        self.assertEqual(got["start"], [False, False, False])
        self.assertEqual(got["label"], "Needs only")
        # a need with nothing derived has nothing to fold
        self.assertEqual(got["all"], [True, False, True])
        self.assertEqual(got["label2"], "Show requirements")
        self.assertEqual(got["one"], [False, False, True])
        # from a partly folded table the button folds every need again
        self.assertEqual(got["back"], [True, False, True])
        # selecting a folded requirement from the tree unfolds its need
        self.assertEqual(got["picked"], [False, False, True])
        self.assertEqual(got["sel"], "Req::Heat")

    def test_the_table_opens_no_detail_card(self):
        js = viewer_js(
            "// ------------------------------------------------------- detail sheet",
            "// ------------------------------------------------------- detail sheet end")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", '
            + json.dumps(DetailSheetTests.SHEET_DOM) + ");",
            "let model = " + json.dumps({
                "nodes": [{"id": "P::Heat", "name": "Heat", "kind": "requirement",
                           "doc": "Heats."}], "edges": []}) + ";",
            "let layout = { docs: {} };",
            "let nodes = {};",
            "let tableOn = true;",
            "function reqTableShown() { return tableOn; }",
            "function selectNode() {}",
            "function centerOn() {}",
            js,
            "showSheet('P::Heat');",
            "const onTable = document.body.classList.contains('sheet');",
            "tableOn = false; showSheet('P::Heat');",
        ])
        got = run_js(setup, "[onTable, document.body.classList.contains('sheet')]")
        self.assertEqual(got, [False, True])

    def test_a_deferred_need_shows_its_reason(self):
        # Spec 0098: the empty row says why the need was deferred.
        model = parse_sysml("""
        package Req {
            part def Cyclist;
            requirement <'NEED-5'> Fits {
                doc /* Fits with other cyclists. */
                stakeholder cyclist : Cyclist;
            }
            comment DeferredNeed5 about Fits /* Deferred: Already covered by the speed limit. */
        }
        """)
        self.assertEqual(model["warnings"], [])
        need = next(n for n in model["nodes"] if n["shortName"] == "NEED-5")
        self.assertEqual(need["deferred"], "Already covered by the speed limit.")
        code = viewer_js("function reqSortKey(n)",
                         "// validation warnings from the parser")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", \'<div id="reqTable"></div>\');',
            "let model = %s;" % json.dumps(model),
            "let mode = 'bdd', selection = null;",
            "let activeView = { id: 'system-requirements', name: 'System requirements',"
            " elements: ['Req::Fits'] };",
            "function isRequirementsTableView() { return true; }",
            "function applySelection() {}",
            "function hideSheet() {}",
            "function clearSelection() {}",
            "function selectNode() {}",
            code,
            "renderReqTable();",
        ])
        text = run_js(setup, "document.getElementById('reqTable').textContent")
        self.assertIn("Deferred: Already covered by the speed limit.", text)
        self.assertNotIn("No requirement is derived from this need yet.", text)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class DeepLinkDomTests(unittest.TestCase):
    """Opening ?project=&view= selects that view; a bad id shows a notice."""

    TEXT = "package Tiny {\n    part def Box;\n}\n"

    def _views(self):
        empty = {"elements": [], "nodes": {}, "hiddenEdges": [],
                 "view": None, "options": {}}
        return {
            "alpha": dict(empty, name="Alpha"),
            "beta": dict(empty, name="Beta"),
        }

    def _serve(self):
        srv = ServerFixture(text=self.TEXT, views=self._views())
        srv.layout_path.write_text(
            json.dumps({"activeView": "alpha", "version": 1}),
            encoding="utf-8")
        return srv

    def _notice(self, dom):
        match = re.search(r'id="linkNotice"[^>]*>([^<]*)<', dom)
        self.assertIsNotNone(match, dom[dom.find("linkNotice"):dom.find("linkNotice") + 200])
        return match.group(1)

    def _title(self, dom):
        match = re.search(r'id="viewTitle"[^>]*>([^<]*)<', dom)
        self.assertIsNotNone(match)
        return match.group(1)

    def test_view_query_opens_that_view(self):
        srv = self._serve()
        try:
            dom = dump_dom(srv.url + "/?project=model&view=beta")
            self.assertEqual(self._title(dom), "Beta")
            self.assertIn('id="copyLinkBtn"', dom)
            self.assertIn(">Copy link<", dom)
            self.assertEqual(self._notice(dom), "")
            self.assertIn('id="linkNotice" class="hidden"', dom)
        finally:
            srv.close()

    def test_unknown_view_shows_a_notice_and_the_usual_view(self):
        srv = self._serve()
        try:
            dom = dump_dom(srv.url + "/?view=missing")
            self.assertEqual(self._title(dom), "Alpha")
            self.assertEqual(self._notice(dom), "That view is not in this project.")
        finally:
            srv.close()

    def test_unknown_project_shows_a_notice(self):
        srv = self._serve()
        try:
            dom = dump_dom(srv.url + "/?project=no-such-project&view=beta")
            self.assertEqual(self._title(dom), "Alpha")
            self.assertEqual(self._notice(dom), "That project is not available.")
        finally:
            srv.close()


class ReviewTests(unittest.TestCase):
    """Spec 0081: the review form's questions and the e-mail it composes."""

    def test_unset_address_falls_back_to_the_default_and_off_hides(self):
        from system_explorer import review as review_mod
        self.assertTrue(review_mod.review_address(review_mod.DEFAULT_ADDRESS))
        for unset in (None, "", "   "):
            self.assertEqual(review_mod.configured_address(unset),
                             review_mod.DEFAULT_ADDRESS)
        for off in ("off", "OFF", "0", "none"):
            self.assertEqual(review_mod.configured_address(off), "")
        self.assertEqual(review_mod.configured_address(" a@b.org "), "a@b.org")

    def test_progress_mail_names_how_many_are_answered(self):
        from system_explorer import review as review_mod
        partial = review_mod.compose(
            {"q1": {"answer": "no"}, "q3": {"answer": "in part"}},
            project="Vacuum")
        self.assertEqual(partial["subject"],
                         "Expert review: Vacuum (progress: 2 of 6 answered)")
        self.assertIn("Project: Vacuum\nProgress: 2 of 6 questions answered. "
                      "More answers will follow.\n\n1. ", partial["body"])
        complete = review_mod.compose(
            {qid: {"answer": "yes"} for qid, _text in review_mod.QUESTIONS},
            project="Vacuum")
        self.assertEqual(complete["subject"], "Expert review: Vacuum")
        self.assertNotIn("Progress:", complete["body"])
        self.assertEqual((complete["answered"], complete["total"]), (6, 6))

    def test_compose_lists_every_question_and_answer(self):
        from system_explorer import review as review_mod
        self.assertEqual(len(review_mod.QUESTIONS), 6)
        # spec 0100: the intro says there are six, and question 6 stays
        # alternative A until the author decides
        self.assertTrue(review_mod.INTRO.startswith("There are six questions."))
        self.assertTrue(review_mod.QUESTIONS[5][1].startswith(
            "Could a colleague with less experience than you"))
        mail = review_mod.compose({
            "q1": {"answer": "yes", "reason": "The service technician."},
            "q2": {"answer": "maybe", "reason": "x" * 5000},
            "q4": "not a dict",
            "about": {"role": "Engineer", "se": "have used it",
                      "years": "12", "industry": "Medical"},
            "remarks": "Nice tool.",
            "extra": "ignored",
        }, to="review@example.org", project="Vacuum", link="http://h/?project=p1",
            reviewer="Anna")
        # one of six answered: a progress e-mail (spec 0084)
        self.assertEqual(mail["subject"],
                         "Expert review: Vacuum (progress: 1 of 6 answered)")
        self.assertEqual((mail["answered"], mail["total"]), (1, 6))
        body = mail["body"]
        self.assertIn("Project: Vacuum\nLink: http://h/?project=p1\n"
                      "Name given on the link: Anna\n", body)
        for number, (_qid, text) in enumerate(review_mod.QUESTIONS, start=1):
            self.assertIn(f"{number}. {text}", body)
        self.assertIn("Answer: yes\nReason: The service technician.", body)
        # an answer that is not yes / in part / no is not answered
        self.assertEqual(body.count("Answer: not answered"), 5)
        self.assertIn("x" * review_mod.FIELD_MAX, body)
        self.assertNotIn("x" * (review_mod.FIELD_MAX + 1), body)
        self.assertIn("Your role: Engineer", body)
        self.assertIn("Experience with systems engineering: have used it", body)
        self.assertIn("Other remarks\nNice tool.", body)
        self.assertNotIn("ignored", body)
        self.assertTrue(mail["mailto"].startswith(
            "mailto:review@example.org?subject=Expert%20review%3A%20Vacuum%20"
            "%28progress%3A%201%20of%206%20answered%29&body="))
        self.assertIn("%0D%0A", mail["mailto"])
        self.assertNotIn("\n", mail["mailto"])

    def test_review_address_is_checked(self):
        from system_explorer import review as review_mod
        self.assertEqual(review_mod.review_address(" a@b.org "), "a@b.org")
        for bad in ("", None, "nobody", "a b@c.org", "a@b@c", "a@b.org\nBcc: x@y"):
            self.assertEqual(review_mod.review_address(bad), "", bad)

    def test_review_api_is_off_without_an_address(self):
        with ServerFixture() as srv:
            config = json.loads(srv.get("/api/review"))
            self.assertFalse(config["enabled"])
            self.assertEqual(config["to"], "")
            with self.assertRaises(urllib.error.HTTPError) as caught:
                srv.post("/api/review/mail", {"answers": {}})
            self.assertEqual(caught.exception.code, 404)

    def test_review_api_serves_questions_and_composes_mail(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "model.sysml").write_text(SAMPLE, encoding="utf-8")
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
                folder, folder / "layout.json", review_email="review@example.org"))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                status, _, body = _http(port, "GET", "/api/review")
                self.assertEqual(status, 200)
                config = json.loads(body)
                self.assertTrue(config["enabled"])
                self.assertEqual(config["to"], "review@example.org")
                self.assertEqual([q["id"] for q in config["questions"]],
                                 ["q1", "q2", "q3", "q4", "q5", "q6"])
                self.assertEqual(config["answers"], ["yes", "in part", "no"])
                self.assertEqual(config["about"][-1]["choices"],
                                 ["none", "have used it", "have introduced it"])
                before = sorted(p.name for p in folder.rglob("*"))
                status, _, body = _http(port, "POST", "/api/review/mail", {
                    "answers": {"q3": {"answer": "in part", "reason": "Power."}},
                    "project": "Box"})
                self.assertEqual(status, 200, body)
                mail = json.loads(body)
                self.assertEqual(mail["to"], "review@example.org")
                self.assertIn("Answer: in part\nReason: Power.", mail["body"])
                # composing writes nothing
                self.assertEqual(sorted(p.name for p in folder.rglob("*")), before)
            finally:
                server.shutdown()
                server.server_close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class NameOnLinkDomTests(unittest.TestCase):
    """Spec 0080: a project link asks for the name before the project shows."""

    def test_a_project_link_asks_for_the_name_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            info = library.create_empty(name="Cooling Study")
            library.default_id = info["id"]
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
                root, root / "layout.json", library=library))
            url = f"http://127.0.0.1:{server.server_address[1]}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                dom = dump_dom(url + f"/?project={info['id']}")
                self.assertRegex(dom, r'<div id="nameScreen">')
                self.assertIn('id="nameProject">Cooling Study<', dom)
                # opened without a link, the project shows at once
                dom = dump_dom(url + "/")
                self.assertRegex(dom, r'<div id="nameScreen" hidden')
            finally:
                server.shutdown()
                server.server_close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ReviewDomTests(unittest.TestCase):
    """Spec 0081: the Review dialog shows the six questions and reads them back."""

    def test_review_button_opens_the_six_questions(self):
        from system_explorer import review as review_mod
        code = viewer_js("// Spec 0081: the review form",
                         'document.getElementById("reviewBtn").addEventListener')
        setup = (
            "document.body.innerHTML = '<div id=modalOverlay class=hidden>"
            "<div id=modalBox><div id=modalHead></div><div id=modalBody></div>"
            "<div id=modalFoot></div></div></div>"
            "<button id=reviewBtn hidden></button><pre id=out></pre>';\n"
            "const modalOverlay = document.getElementById('modalOverlay');\n"
            "const modalHead = document.getElementById('modalHead');\n"
            "const modalBody = document.getElementById('modalBody');\n"
            "const modalFoot = document.getElementById('modalFoot');\n"
            "function closeMenus() {}\nfunction closeModal() {}\n"
            "function flash() {}\nfunction storedPersonName() { return ''; }\n"
            "function escapeHtml(s) { return String(s).replace(/&/g, '&amp;')"
            ".replace(/</g, '&lt;').replace(/>/g, '&gt;')"
            ".replace(/\"/g, '&quot;'); }\n"
            + code
            + "\nreviewConfig = "
            + json.dumps(review_mod.review_config("review@example.org"))
            + ";\ntry { localStorage.removeItem(REVIEW_DRAFT_KEY); } catch (err) {}\nopenReviewForm();\n"
            "document.querySelector('input[name=rv-q2][value=\"in part\"]').checked = true;\n"
            "document.getElementById('rv-q2-reason').value = 'Noise.';\n"
            "document.querySelector('input[name=rv-about-se][value=none]').checked = true;\n"
            "const read = readReviewForm();\n"
            "const before = document.getElementById('rvSaved').textContent;\n"
            "const progressBefore = document.getElementById('rvProgress').textContent;\n"
            "saveReviewProgress();\n"
            "const draft = JSON.parse(localStorage.getItem(REVIEW_DRAFT_KEY));\n"
        )
        result = run_js(setup, "{questions: document.querySelectorAll('.rv-q').length,"
                        " save: !!document.getElementById('reviewSave'),"
                        " before: before,"
                        " progressBefore: progressBefore,"
                        " progress: document.getElementById('rvProgress').textContent,"
                        " intro: document.querySelector('#modalBody p').textContent,"
                        " saved: document.getElementById('rvSaved').textContent,"
                        " draft: draft.q2,"
                        " radios: document.querySelectorAll('.rv-q input[type=radio]').length,"
                        " open: !document.getElementById('modalOverlay').classList.contains('hidden'),"
                        " send: !!document.getElementById('reviewSend'),"
                        " copy: !!document.getElementById('reviewCopy'),"
                        " q2: read.q2, se: read.about.se, q1: read.q1.answer}")
        self.assertEqual(result["questions"], 6)
        self.assertEqual(result["radios"], 18)
        self.assertTrue(result["open"])
        self.assertTrue(result["send"])
        self.assertTrue(result["copy"])
        self.assertEqual(result["q2"], {"answer": "in part", "reason": "Noise."})
        self.assertEqual(result["se"], "none")
        self.assertEqual(result["q1"], "")
        # spec 0084: progress is saved, and the form says so
        self.assertTrue(result["save"])
        self.assertEqual(result["before"], "0 of 6 questions answered.")
        # spec 0100: the count is in the title, so a short window still
        # shows that there are six questions
        self.assertEqual(result["progressBefore"], "0 of 6 answered")
        self.assertEqual(result["progress"], "1 of 6 answered")
        self.assertTrue(result["intro"].startswith("There are six questions."))
        self.assertTrue(result["saved"].startswith("Saved in this browser at "),
                        result["saved"])
        self.assertTrue(result["saved"].endswith("1 of 6 questions answered."),
                        result["saved"])
        self.assertEqual(result["draft"], {"answer": "in part", "reason": "Noise."})


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ReadableNameTests(unittest.TestCase):
    """Spec 0100: Standard mode shows a CamelCase name as words."""

    def test_words_keep_acronyms_and_units_and_expert_keeps_the_identifier(self):
        names = viewer_js("function shownName(name)", "function sheetTitle(n)")
        nodes = viewer_js("function buildNodeContent(d)", "function fontFor(item)")
        got = run_js(
            "function displayOpts() { return {}; }\nlet expertMode = false;\n"
            + names + nodes,
            """(() => {
                const words = name => readableWords(name);
                const header = () => buildNodeContent({
                    name: "MotorCutOffAt25KmH", kind: "part def", shortName: "REQ-1",
                    abstract: false, attributes: [], parts: [],
                }).header.find(h => h.cls === "name").text;
                const standard = header();
                expertMode = true;
                const expert = header();
                return {
                    motor: words("MotorCutOffAt25KmH"),
                    hub: words("HubMotor"),
                    hmi: words("DisplayHMI"),
                    hmiCamel: words("DisplayHmi"),
                    usb: words("USBPort"),
                    heater: words("Heater"),
                    drive: words("drive"),
                    spaced: words("Motor cut off"),
                    speed: words("Speed25KmH"),
                    gps: words("GPSReceiver"),
                    standard, expert,
                    expertName: shownName("MotorCutOffAt25KmH"),
                };
            })()""")
        self.assertEqual(got["motor"], "Motor cut off at 25 km/h")
        self.assertEqual(got["hub"], "Hub motor")
        self.assertEqual(got["hmi"], "Display HMI")
        self.assertEqual(got["hmiCamel"], "Display HMI")
        self.assertEqual(got["usb"], "USB port")
        self.assertEqual(got["heater"], "Heater")
        self.assertEqual(got["drive"], "drive")
        self.assertEqual(got["spaced"], "Motor cut off")
        self.assertEqual(got["speed"], "Speed 25 km/h")
        self.assertEqual(got["gps"], "GPS receiver")
        self.assertEqual(got["standard"], "REQ-1 Motor cut off at 25 km/h")
        self.assertEqual(got["expert"], "REQ-1 MotorCutOffAt25KmH")
        self.assertEqual(got["expertName"], "MotorCutOffAt25KmH")

    def test_a_view_shows_the_words_on_the_diagram_and_in_the_table(self):
        text = (
            "package Bike {\n"
            "    part def HubMotor;\n"
            "    requirement <'REQ-1'> MotorCutOffAt25KmH {\n"
            "        doc /* The motor stops. */\n"
            "    }\n"
            "}\n"
        )
        elements = ["Bike::HubMotor", "Bike::MotorCutOffAt25KmH"]
        views = {
            "default": {"name": "Parts", "elements": ["Bike::HubMotor"],
                        "nodes": {}, "hiddenEdges": [], "view": None, "options": {}},
            "system-requirements": {
                "name": "System requirements",
                "elements": ["Bike::MotorCutOffAt25KmH"],
                "nodes": {}, "hiddenEdges": [], "view": None, "options": {},
            },
        }
        srv = ServerFixture(text=text, views=views)
        try:
            srv.layout_path.write_text(
                json.dumps({"activeView": "default"}), encoding="utf-8")
            diagram = dump_dom(srv.url + "/?view=default")
            self.assertIn(">Hub motor</text>", diagram)
            self.assertNotIn(">HubMotor</text>", diagram)
            table = dump_dom(srv.url + "/?view=system-requirements")
            self.assertIn('class="rt-name">Motor cut off at 25 km/h<', table)
            self.assertIn('class="rt-id">REQ-1<', table)
            self.assertNotIn('class="rt-name">MotorCutOffAt25KmH<', table)
        finally:
            srv.close()

    def test_what_changed_uses_the_words_until_expert_mode(self):
        code = (viewer_js("function shownName(name)", "function sheetTitle(n)")
                + viewer_js("function agoText(iso, now)", "function baselineGitNote"))
        got = run_js(
            "let expertMode = false;\nlet overviewSince = 'b1';\n"
            "let overviewChangesAll = false;\nlet overviewVisit = null;\n"
            "document.body.insertAdjacentHTML('beforeend',"
            "'<div id=\"ovChangeBar\"></div><div id=\"ovChangeList\"></div>');\n"
            + code
            + """
            const data = {
              baselines: [{id: "b1", name: "Review", at: "2026-12-01T00:00:00Z"}],
              changes: {
                since: {id: "b1", name: "Review", at: "2026-12-01T00:00:00Z"},
                added: [{id: "a", name: "MotorCutOffAt25KmH", kind: "requirement",
                         context: ""}],
                changed: [], removed: [],
              },
              status: {},
            };
            renderChanges(data, false, Date.parse("2026-12-12T00:00:00Z"));
            const standard = document.querySelector("#ovChangeList .ov-name").textContent;
            expertMode = true;
            renderChanges(data, false, Date.parse("2026-12-12T00:00:00Z"));
            const expert = document.querySelector("#ovChangeList .ov-name").textContent;
            """,
            "({standard: standard, expert: expert})")
        self.assertEqual(got["standard"], "Motor cut off at 25 km/h")
        self.assertEqual(got["expert"], "MotorCutOffAt25KmH")


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ProjectUrlTests(unittest.TestCase):
    """Spec 0100: the address bar names the project as soon as it is known."""

    def test_the_project_is_in_the_url_before_the_model_and_after_an_error(self):
        links = viewer_js("function linkQuery()", "function showLinkNotice")
        init = viewer_js("function noteOpenProject()",
                         'document.getElementById("overviewBtn")')
        setup = "\n".join([
            "document.body.insertAdjacentHTML('beforeend', '<div id=\"error\"></div>');",
            "let currentProjectId = null, ignoreLinkView = false, expertMode = false;",
            "let layout = {}, overviewOpen = false, activeViewId = null, model = null;",
            "const LAYOUT_VERSION = 1;",
            "async function loadProjectChrome() {",
            "  currentProjectId = 'p-bike';",
            "  return { current: { id: 'p-bike', name: 'Bike' } };",
            "}",
            "function showLinkNotice() {}",
            "function hideLinkNotice() {}",
            "function setOverviewOpen() {}",
            "function showProjectPicker() {}",
            "function hideProjectPicker() {}",
            "function showLockScreen() {}",
            "function needsName() { return false; }",
            "function showNameScreen() {}",
            "function setExpertMode() {}",
            "function setTreeOpen() {}",
            "function showWarnings() {}",
            "let atModel = '';",
            "async function fetchModel() {",
            "  atModel = location.search;",
            "  return { error: 'bad file' };",
            "}",
            "window.fetch = async () => ({ ok: true, json: async () => ({}) });",
            links,
            init,
            "history.replaceState(null, '', location.pathname + '?view=beta');",
            "init().then(() => {",
            "  document.getElementById('out').textContent = JSON.stringify({",
            "    atModel: atModel, atEnd: location.search,",
            "    error: document.getElementById('error').textContent,",
            "  });",
            "});",
        ])
        got = run_js(setup, "null")
        self.assertIn("project=p-bike", got["atModel"])
        self.assertIn("view=beta", got["atModel"])
        self.assertIn("project=p-bike", got["atEnd"])
        self.assertIn("view=beta", got["atEnd"])
        self.assertTrue(got["error"].startswith("Parse error:"), got["error"])

    def test_creating_a_project_sets_the_url_before_the_page_reloads_it(self):
        links = viewer_js("function linkQuery()", "function showLinkNotice")
        create = viewer_js("async function createProject(name)", "let followingLink")
        setup = "\n".join([
            "let left = '';",
            "async function saveBeforeLeave() { return true; }",
            "function setSaveStatus() {}",
            "function showLinkNotice() {}",
            "function hideLinkNotice() {}",
            "async function leaveProject() { left = location.search; }",
            "window.fetch = async () => ({ ok: true,",
            "  json: async () => ({ id: 'p-created', name: 'Bike' }) });",
            links,
            create,
            "createProject('Bike').then(() => {",
            "  document.getElementById('out').textContent = JSON.stringify({",
            "    left: left, now: location.search,",
            "  });",
            "});",
        ])
        got = run_js(setup, "null")
        self.assertIn("project=p-created", got["left"])
        self.assertIn("project=p-created", got["now"])


# ----------------------------------------------------------------------
# Projects (spec 0004) and the bundled insulin pump
# ----------------------------------------------------------------------

from system_explorer import projects as projects_mod  # noqa: E402

SPINE_SENTINEL = (
    "package Spine {\n"
    "    part def DoNotTouch {\n"
    "        doc /* sentinel-spine-cooling */\n"
    "    }\n"
    "}\n"
)


def _cookie_pair(set_cookie):
    return set_cookie.split(";", 1)[0]


def _http(port, method, path, body=None, cookie=None):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    response = conn.getresponse()
    result = (response.status, response.headers, response.read().decode("utf-8", "replace"))
    conn.close()
    return result


class ProjectLibraryTests(unittest.TestCase):
    def test_record_person_adds_and_refreshes_a_name(self):
        """Spec 0080: project.json lists who opened the project, newest first."""
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            info = library.create_empty(name="Cooling Study")
            meta_path = Path(tmp) / "projects" / info["id"] / "project.json"
            with patch.object(projects_mod, "_now",
                              return_value="2026-12-10T10:00:00Z"):
                first = library.record_person(
                    info["id"], "  Anna \n<b>Example</b> ")
            self.assertEqual(first["name"], "Anna bExample/b")
            self.assertEqual(first["files"], [meta_path.resolve()])
            with patch.object(projects_mod, "_now",
                              return_value="2026-12-10T11:00:00Z"):
                library.record_person(info["id"], "Ben")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["name"], "Cooling Study")
            self.assertEqual([p["name"] for p in meta["people"]],
                             ["Ben", "Anna bExample/b"])
            # the same name, case ignored, is refreshed, not added
            with patch.object(projects_mod, "_now",
                              return_value="2026-12-10T12:00:00Z"):
                library.record_person(info["id"], "anna bexample/b")
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(len(meta["people"]), 2)
            self.assertEqual(meta["people"][0], {
                "name": "anna bexample/b",
                "first": "2026-12-10T10:00:00Z",
                "last": "2026-12-10T12:00:00Z",
            })
            listed = [p for p in library.list_projects() if p["id"] == info["id"]][0]
            self.assertEqual(listed["people"][0]["name"], "anna bexample/b")
            with self.assertRaises(projects_mod.ProjectNameError):
                library.record_person(info["id"], " \t ")
            with self.assertRaises(FileNotFoundError):
                library.record_person("no-such-project", "Anna")
            with self.assertRaises(FileNotFoundError):
                library.record_person("example", "Anna")

    def test_empty_project_is_a_package_and_a_context_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            info = library.create_empty(owner="ada")
            model, paths = app_mod.load_folder(info["dir"])
            self.assertEqual(model["warnings"], [])
            # the one element is the system (spec 0063). "New project" is
            # still a reserved name, so the part def is NewProjectSystem.
            # The package is Project (spec 0100), not the display name.
            self.assertEqual(
                [(n["id"], n["kind"]) for n in model["nodes"]],
                [("Project::NewProjectSystem", "part def")],
            )
            self.assertEqual(
                {p.name for p in paths},
                {"Project.sysml", "ProjectContext.sysml"},
            )
            context = (info["dir"] / "ProjectContext.sysml").read_text(encoding="utf-8")
            self.assertIn("package ProjectContext", context)
            self.assertIn("private import Project::*;", context)

    def test_an_older_project_keeps_its_file_names(self):
        """Spec 0100: a project written as NewProject.sysml still opens,
        and a rename does not rename that file or its package."""
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            folder = library.projects_dir / "p-old"
            folder.mkdir(parents=True)
            (folder / "NewProject.sysml").write_text(
                "package NewProject {\n    part def Widget {\n    }\n}\n",
                encoding="utf-8")
            (folder / "NewProjectContext.sysml").write_text(
                "package NewProjectContext {\n    private import NewProject::*;\n}\n",
                encoding="utf-8")
            (folder / "project.json").write_text(json.dumps({
                "id": "p-old", "name": "Widget", "kind": "empty",
                "system": "Widget", "created": "2020-01-01T00:00:00Z",
            }), encoding="utf-8")
            model, _paths = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            self.assertIn("NewProject::Widget", [n["id"] for n in model["nodes"]])
            renamed = library.rename("p-old", "Gadget")
            self.assertEqual(renamed["name"], "Gadget")
            self.assertEqual(renamed["system"], "Gadget")
            self.assertTrue((folder / "NewProject.sysml").is_file())
            self.assertTrue((folder / "NewProjectContext.sysml").is_file())
            self.assertFalse((folder / "Project.sysml").exists())
            text = (folder / "NewProject.sysml").read_text(encoding="utf-8")
            self.assertIn("package NewProject {", text)
            self.assertIn("part def Gadget {", text)
            meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["name"], "Gadget")

    def test_create_stores_a_display_name_and_refuses_a_blank_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            info = library.create_empty(name="  Cooling Study  ")
            self.assertEqual(info["name"], "Cooling Study")
            self.assertEqual(info["id"], info["dir"].name)
            package = (info["dir"] / "Project.sysml").read_text(encoding="utf-8")
            self.assertIn("package Project {", package)
            # the name, as a SysML name, is the system part def (spec 0063)
            self.assertIn("    part def CoolingStudy {", package)
            self.assertNotIn("Cooling Study", package)
            meta = json.loads((info["dir"] / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["system"], "CoolingStudy")
            with self.assertRaises(projects_mod.ProjectNameError):
                library.create_empty(name="   ")
            with self.assertRaises(projects_mod.ProjectNameError):
                library.create_empty(name="x" * (projects_mod.NAME_MAX + 1))
            self.assertEqual(
                [p.name for p in (root / "projects").iterdir()], [info["id"]]
            )

    def test_rename_keeps_the_folder_and_the_sysml(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            info = library.copy_example(owner="ada")
            self.assertEqual(info["name"], projects_mod.EXAMPLE_COPY_NAME)
            before = {
                p.relative_to(info["dir"]).as_posix(): p.read_bytes()
                for p in info["dir"].rglob("*.sysml")
            }
            renamed = library.rename(info["id"], "  Clinic Pump  ")
            self.assertEqual(renamed["id"], info["id"])
            self.assertEqual(renamed["dir"], info["dir"])
            self.assertEqual(renamed["name"], "Clinic Pump")
            self.assertEqual(renamed["files"], [info["dir"] / "project.json"])
            meta = json.loads((info["dir"] / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["name"], "Clinic Pump")
            self.assertEqual(meta["id"], info["id"])
            self.assertEqual(meta["kind"], "copy")
            after = {
                p.relative_to(info["dir"]).as_posix(): p.read_bytes()
                for p in info["dir"].rglob("*.sysml")
            }
            self.assertEqual(after, before)
            self.assertEqual(library.list_projects()[0]["name"], "Clinic Pump")
            kept = (info["dir"] / "project.json").read_text(encoding="utf-8")
            for bad in ("", "   ", "\n\t", None, 3, "z" * (projects_mod.NAME_MAX + 1)):
                with self.assertRaises(projects_mod.ProjectNameError):
                    library.rename(info["id"], bad)
            self.assertEqual(
                (info["dir"] / "project.json").read_text(encoding="utf-8"), kept
            )
            exact = library.rename(info["id"], "y" * projects_mod.NAME_MAX)
            self.assertEqual(len(exact["name"]), projects_mod.NAME_MAX)

    def test_list_is_newest_first_and_the_root_is_not_a_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sentinel = root / "untouched.sysml"
            sentinel.write_text(SPINE_SENTINEL, encoding="utf-8")
            before = sentinel.read_bytes()
            library = projects_mod.ProjectLibrary(root)
            older = library.create_empty(name="Older")
            newer = library.create_empty(name="Newer")
            for info, stamp in (
                (older, "2020-01-01T00:00:00Z"),
                (newer, "2021-06-01T00:00:00Z"),
            ):
                meta_path = info["dir"] / "project.json"
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                meta["created"] = stamp
                meta_path.write_text(json.dumps(meta), encoding="utf-8")
            listed = library.list_projects()
            self.assertEqual(
                [item["id"] for item in listed],
                [newer["id"], older["id"]],
            )
            self.assertEqual([item["name"] for item in listed], ["Newer", "Older"])
            self.assertIsNone(library.resolve("repository"))
            self.assertEqual(
                library.assert_repository_file(sentinel), sentinel.resolve()
            )
            layout = root / "layout.json"
            self.assertEqual(
                library.assert_repository_file(layout), layout.resolve()
            )
            with self.assertRaises(PermissionError):
                library.assert_project_file(sentinel)
            with self.assertRaises(PermissionError):
                library.assert_repository_file(older["dir"] / "Project.sysml")
            outside = root.parent / "outside.sysml"
            with self.assertRaises(PermissionError):
                library.assert_repository_file(outside)
            with self.assertRaises(PermissionError):
                library.assert_repository_file(root / ".." / "outside.sysml")
            self.assertEqual(sentinel.read_bytes(), before)

    def test_ensure_project_creates_a_folder_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            self.assertEqual(library.list_projects(), [])
            info = library.ensure_project("fixture", "Fixture", "Fixture")
            self.assertEqual(info["id"], "fixture")
            self.assertEqual(info["name"], "Fixture")
            self.assertFalse(info["readOnly"])
            package = (info["dir"] / "Fixture.sysml").read_text(encoding="utf-8")
            context = (info["dir"] / "FixtureContext.sysml").read_text(encoding="utf-8")
            self.assertIn("package Fixture {", package)
            self.assertIn("package FixtureContext {", context)
            self.assertIn("private import Fixture::*;", context)
            meta = json.loads((info["dir"] / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["name"], "Fixture")
            self.assertEqual(meta["id"], "fixture")
            self.assertNotIn("password", json.dumps(meta).lower())
            marker = info["dir"] / "Fixture.sysml"
            marker.write_text(package + "\n// keep\n", encoding="utf-8")
            self.assertIsNone(library.ensure_project("fixture", "Fixture", "Fixture"))
            self.assertIn("// keep", marker.read_text(encoding="utf-8"))

    def test_password_env_names_and_render_blueprint(self):
        keys = (
            "PROJECT_PASSWORD_WARD_COOLING",
            "PROJECT_PASSWORD_PUMP",
        )
        for key in keys:
            os.environ.pop(key, None)
        os.environ["PROJECT_PASSWORD_WARD_COOLING"] = "dummy-ward"
        os.environ["PROJECT_PASSWORD_PUMP"] = "dummy-pump"
        try:
            self.assertEqual(
                app_mod.password_env_name("ward-cooling"),
                "PROJECT_PASSWORD_WARD_COOLING",
            )
            self.assertEqual(
                app_mod.project_password("ward-cooling"), "dummy-ward"
            )
            self.assertEqual(
                app_mod.password_env_name("pump"), "PROJECT_PASSWORD_PUMP"
            )
            self.assertEqual(app_mod.project_password("pump"), "dummy-pump")
            self.assertEqual(app_mod.password_env_name("Not An Id"), None)
            self.assertEqual(app_mod.project_password("Not An Id"), "")
            self.assertEqual(app_mod.project_password("nope!"), "")
            os.environ["PROJECT_PASSWORD_PUMP"] = "   "
            self.assertEqual(app_mod.project_password("pump"), "")
            os.environ.pop("PROJECT_PASSWORD_PUMP", None)
            self.assertEqual(app_mod.project_password("pump"), "")
        finally:
            for key in keys:
                os.environ.pop(key, None)
        text = Path(__file__).resolve().parents[1].joinpath("render.yaml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("COOL_SPINE_PASSWORD", text)
        self.assertNotIn("PERITASAI_PASSWORD", text)
        self.assertNotIn("dummy-ward", text)
        self.assertNotIn("dummy-pump", text)
        self.assertIn("PROJECTS_MODEL_DIR", text)

    def test_example_model_checks_clean_and_has_the_requested_content(self):
        folder = projects_mod.example_dir()
        model, _paths = app_mod.load_folder(folder)
        self.assertEqual(model["warnings"], [])
        names = {n["name"] for n in model["nodes"]}
        for stakeholder in (
            "Patient", "Caregiver", "Endocrinologist", "Regulator", "Manufacturer",
        ):
            self.assertIn(stakeholder, names)
        for use_case in (
            "DeliverBasalInsulin", "DeliverBolus", "HandleOcclusionAlarm",
        ):
            self.assertIn(use_case, names)
        # The occlusion steps are standard SysML v2. The swimlane parser
        # (spec 0002) reads them into one activity.
        text = (folder / "InsulinPumpUseCases.sysml").read_text(encoding="utf-8")
        self.assertNotIn("perform action", text)
        for snippet in (
            "actor pump : InsulinPump",
            "perform 'Raise Alarm'",
            "perform 'Notice Alarm'",
            "perform 'Check Line'",
            "action 'Raise Alarm'",
            "first start then 'Raise Alarm'",
            "decide decide1",
            "if clear then 'Clear Line'",
            "else 'Hold Delivery'",
            "merge merge1",
            "first merge1 then done",
        ):
            self.assertIn(snippet, text)
        kinds = {e["kind"] for e in model["edges"]}
        self.assertIn("satisfy", kinds)
        self.assertIn("verify", kinds)
        acts = [
            a for a in model["activities"]
            if a["owner"].endswith("HandleOcclusionAlarm")
        ]
        self.assertEqual(len(acts), 1)
        act = acts[0]
        self.assertEqual(act["decisions"], ["decide1"])
        self.assertEqual(act["merges"], ["merge1"])
        lanes = {(l["role"], l["type"], l["action"]) for l in act["lanes"]}
        self.assertIn(("pump", "InsulinPump", "Raise Alarm"), lanes)
        self.assertIn(("patient", "Patient", "Notice Alarm"), lanes)
        self.assertIn(("caregiver", "Caregiver", "Check Line"), lanes)
        self.assertIn(("caregiver", "Caregiver", "Clear Line"), lanes)
        self.assertIn(("pump", "InsulinPump", "Hold Delivery"), lanes)
        edges = {(e["from"], e["to"], e["label"]) for e in act["edges"]}
        self.assertIn(("start", "Raise Alarm", ""), edges)
        self.assertIn(("decide1", "Clear Line", "clear"), edges)
        self.assertIn(("decide1", "Hold Delivery", "no"), edges)
        self.assertIn(("merge1", "done", ""), edges)
        view = json.loads((folder / "views" / "occlusion.json").read_text())
        self.assertEqual(view["kind"], "activity")
        self.assertEqual(view["activityOwner"], act["owner"])
        proc = subprocess.run(
            [sys.executable, "-m", "system_explorer", str(folder), "--check"],
            cwd=SRC, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("no warnings", proc.stdout)

    def test_infusion_example_is_the_masterclass_file_and_checks_clean(self):
        folder = projects_mod.infusion_dir()
        text = (folder / "InfusionPumpExample.sysml").read_text(encoding="utf-8")
        self.assertIn("BruceDouglass/SysML-v2-MasterClass", text)
        self.assertIn("Apache License 2.0", text)
        self.assertIn("Bruce Powel Douglass", text)
        for snippet in (
            "package InfusionPumpExample {",
            "use case InfuseMedicationUC {",
            "assert constraint inv_stablePower {",
            "require constraint post_infusionComplete {",
            "state infusionBehavior {",
            "transition Infusing accept evLowPower then LowPowerHandling;",
            "transition Actions::Action::start then Infusing;",
            "view 'Infusion Pump UC View' : DS_Views::SymbolicViews::gv;",
        ):
            self.assertIn(snippet, text)
        notice = (folder / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("Apache License 2.0", notice)
        self.assertIn("ch5/InfusionPumpExample.sysml", notice)
        model, _paths = app_mod.load_folder(folder)
        self.assertEqual(model["warnings"], [])
        by_name = {n["name"]: n for n in model["nodes"]}
        self.assertEqual(by_name["InfuseMedicationUC"]["kind"], "use case")
        self.assertIn("in orderedDose : Real", by_name["InfuseMedicationUC"]["attributes"])
        self.assertEqual(
            by_name["LowPowerHandling"]["attributes"],
            ["entry switchToBackupPower", "entry alertClinician"],
        )
        transitions = {
            (e["from"].split("::")[-1], e["to"].split("::")[-1], e["label"])
            for e in model["edges"] if e["kind"] == "transition"
        }
        self.assertIn(("Infusing", "LowPowerHandling", "evLowPower"), transitions)
        self.assertIn(("Infusing", "Completed", "evInfusionComplete"), transitions)
        self.assertIn(("LowPowerHandling", "Infusing", "evPowerRestored"), transitions)
        self.assertIn(("Infusing", "Infusing", "evStartInfusion"), transitions)
        actors = {
            (e["to"].split("::")[-1], e["label"])
            for e in model["edges"] if e["kind"] == "association"
        }
        self.assertIn(("InfusionPump", "pump"), actors)
        self.assertIn(("Patient", "patient"), actors)
        self.assertIn(("Clinician", "clinician"), actors)
        # Different lengths must both come back false. The compare hashes
        # first, so this is not an early length check on the raw password.
        self.assertTrue(app_mod.passwords_match("dummy-cool-spine", "dummy-cool-spine"))
        self.assertFalse(app_mod.passwords_match("dummy", "dummy-cool-spine"))
        self.assertFalse(app_mod.passwords_match("dummy-cool-spine-extra", "dummy-cool-spine"))
        self.assertFalse(app_mod.passwords_match(None, "dummy-cool-spine"))
        proc = subprocess.run(
            [sys.executable, "-m", "system_explorer", str(folder), "--check"],
            cwd=SRC, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_example_files_are_package_data_in_the_wheel(self):
        # Same install path as the Docker image (`pip install .`). A previous
        # bug shipped the package without its data files.
        import zipfile
        root = Path(__file__).resolve().parents[1]
        pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("examples/insulin-pump/*.sysml", pyproject)
        self.assertIn("examples/insulin-pump/views/*.json", pyproject)
        self.assertIn("examples/infusion-pump/*.sysml", pyproject)
        self.assertIn("examples/infusion-pump/NOTICE", pyproject)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", tmp, str(root)],
                stdout=subprocess.DEVNULL,
            )
            wheels = list(Path(tmp).glob("*.whl"))
            self.assertEqual(len(wheels), 1)
            names = zipfile.ZipFile(wheels[0]).namelist()
        for rel in (
            "system_explorer/examples/insulin-pump/InsulinPumpContext.sysml",
            "system_explorer/examples/insulin-pump/InsulinPumpUseCases.sysml",
            "system_explorer/examples/insulin-pump/views/context.json",
            "system_explorer/examples/insulin-pump/views/occlusion.json",
            "system_explorer/examples/insulin-pump/layout.json",
            "system_explorer/examples/infusion-pump/InfusionPumpExample.sysml",
            "system_explorer/examples/infusion-pump/views/use-case.json",
            "system_explorer/examples/infusion-pump/views/behavior.json",
            "system_explorer/examples/infusion-pump/NOTICE",
            "system_explorer/examples/infusion-pump/LICENSE",
        ):
            self.assertIn(rel, names)


class ProjectServerTests(unittest.TestCase):
    """Local workspace: new project, list, and example."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sentinel = self.root / "CoolSpineSystemContext.sysml"
        self.sentinel.write_text(SPINE_SENTINEL, encoding="utf-8")
        self.before = self.sentinel.read_bytes()
        self.example_before = (
            projects_mod.example_dir() / "InsulinPumpContext.sysml"
        ).read_bytes()
        self.library = projects_mod.ProjectLibrary(self.root)
        info = self.library.create_empty()
        self.library.default_id = info["id"]
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.root, self.root / "layout.json", library=self.library),
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, body=None, cookie=None):
        return _http(self.port, method, path, body, cookie)

    def test_presence_records_the_name_in_project_json(self):
        """Spec 0080: the name given on a link is stored and listed."""
        project_id = self.library.default_id
        status, _, body = self.request(
            "POST", f"/api/projects/presence?project={project_id}",
            {"name": "Anna Example"})
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        self.assertTrue(answer["recorded"])
        self.assertEqual(answer["people"][0]["name"], "Anna Example")
        meta = json.loads((self.root / "projects" / project_id / "project.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(meta["people"][0]["name"], "Anna Example")
        status, _, listed = self.request("GET", f"/api/projects?project={project_id}")
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["people"][0]["name"], "Anna Example")
        status, _, err = self.request(
            "POST", f"/api/projects/presence?project={project_id}", {"name": "  "})
        self.assertEqual(status, 400, err)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_presence_records_nothing_for_an_example(self):
        """Spec 0080: an example has no project.json to write."""
        for project_id in ("example",):
            status, _, body = self.request(
                "POST", f"/api/projects/presence?project={project_id}",
                {"name": "Anna"})
            self.assertEqual(status, 200, body)
            self.assertEqual(json.loads(body), {"recorded": False})
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        self.assertFalse((self.root / "projects" / "example").exists())

    def test_startup_project_is_empty_and_root_model_is_unchanged(self):
        status, headers, body = self.request("GET", "/api/model")
        self.assertEqual(status, 200)
        model = json.loads(body)
        self.assertEqual(model["warnings"], [])
        self.assertNotIn("DoNotTouch", [n["name"] for n in model["nodes"]])
        self.assertIn("Project", model["package"])
        self.assertIn("ProjectContext", model["package"])
        pinned = headers["Set-Cookie"]
        self.assertTrue(pinned.startswith(projects_mod.PROJECT_COOKIE + "="))
        status, _, listed = self.request("GET", "/api/projects", cookie=_cookie_pair(pinned))
        self.assertEqual(status, 200)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["name"], "New project")
        self.assertTrue(payload["canCreate"])
        ids = [item["id"] for item in payload["projects"]]
        self.assertIn(payload["current"]["id"], ids)
        self.assertNotIn("repository", ids)
        self.assertFalse((self.root / "projects" / "peritasai").exists())
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_new_project_is_listed_and_can_be_opened(self):
        _, headers, _ = self.request("GET", "/api/projects")
        cookie = _cookie_pair(headers["Set-Cookie"])
        status, headers, body = self.request("POST", "/api/projects", {}, cookie)
        self.assertEqual(status, 200)
        created = json.loads(body)
        self.assertEqual(created["name"], "New project")
        opened = _cookie_pair(headers["Set-Cookie"])
        status, _, listed = self.request("GET", "/api/projects", cookie=opened)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["id"], created["id"])
        self.assertGreaterEqual(len(payload["projects"]), 2)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_example_loads_and_a_write_copies_it(self):
        status, headers, body = self.request("POST", "/api/projects/example", {})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["id"], "example")
        cookie = _cookie_pair(headers["Set-Cookie"])
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        model = json.loads(body)
        names = {n["name"] for n in model["nodes"]}
        self.assertIn("Patient", names)
        self.assertIn("HandleOcclusionAlarm", names)
        self.assertEqual(model["warnings"], [])
        self.assertTrue(any(e["kind"] == "satisfy" for e in model["edges"]))
        status, _, views = self.request("GET", "/api/views", cookie=cookie)
        self.assertEqual(status, 200)
        view_ids = {v["id"] for v in json.loads(views)}
        self.assertIn("context", view_ids)
        self.assertIn("occlusion", view_ids)
        status, headers, written = self.request(
            "PUT", "/api/views/context",
            {"version": 1, "name": "Context", "elements": [], "nodes": {}},
            cookie,
        )
        self.assertEqual(status, 200)
        saved = json.loads(written)
        self.assertTrue(saved["ok"])
        self.assertTrue(saved["switchedProject"])
        self.assertNotEqual(saved["switchedProject"], "example")
        copied = _cookie_pair(headers["Set-Cookie"])
        self.assertIn(saved["switchedProject"], copied)
        self.assertNotIn("example", copied)
        status, _, body = self.request("GET", "/api/model", cookie=copied)
        self.assertIn("Patient", {n["name"] for n in json.loads(body)["nodes"]})
        self.assertEqual(
            (projects_mod.example_dir() / "InsulinPumpContext.sysml").read_bytes(),
            self.example_before,
        )
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        status, _, listed = self.request("GET", "/api/projects", cookie=copied)
        self.assertEqual(status, 200)
        copied_payload = json.loads(listed)
        self.assertEqual(
            copied_payload["current"]["name"], projects_mod.EXAMPLE_COPY_NAME
        )
        self.assertEqual(copied_payload["current"]["id"], saved["switchedProject"])

    def test_new_project_uses_the_posted_name(self):
        _, headers, _ = self.request("GET", "/api/projects")
        cookie = _cookie_pair(headers["Set-Cookie"])
        before = {p.name for p in (self.root / "projects").iterdir()}
        status, _, err = self.request(
            "POST", "/api/projects", {"name": "   "}, cookie
        )
        self.assertEqual(status, 400)
        self.assertIn("project name is empty", err)
        status, _, err = self.request(
            "POST", "/api/projects", {"name": "x" * (projects_mod.NAME_MAX + 1)}, cookie
        )
        self.assertEqual(status, 400)
        self.assertIn("longer than", err)
        self.assertEqual(
            {p.name for p in (self.root / "projects").iterdir()}, before
        )
        status, headers, body = self.request(
            "POST", "/api/projects", {"name": "  Cooling Study  "}, cookie
        )
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        self.assertEqual(created["name"], "Cooling Study")
        opened = _cookie_pair(headers["Set-Cookie"])
        status, _, listed = self.request("GET", "/api/projects", cookie=opened)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["id"], created["id"])
        self.assertEqual(payload["current"]["name"], "Cooling Study")
        folder = self.root / "projects" / created["id"]
        meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["name"], "Cooling Study")
        self.assertEqual(meta["id"], created["id"])
        package = (folder / "Project.sysml").read_text(encoding="utf-8")
        self.assertIn("package Project {", package)
        self.assertIn("part def CoolingStudy", package)
        self.assertNotIn("Cooling Study", package)
        self.assertEqual(payload["current"]["system"], "CoolingStudy")
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_rename_persists_and_rejects_a_bad_name(self):
        _, headers, _ = self.request("GET", "/api/projects")
        cookie = _cookie_pair(headers["Set-Cookie"])
        status, _, listed = self.request("GET", "/api/projects", cookie=cookie)
        project_id = json.loads(listed)["current"]["id"]
        folder = self.root / "projects" / project_id
        before_sysml = {p.name: p.read_bytes() for p in folder.glob("*.sysml")}
        status, _, body = self.request(
            "POST", "/api/projects/rename", {"name": "Ward Cooling"}, cookie
        )
        self.assertEqual(status, 200, body)
        renamed = json.loads(body)
        self.assertEqual(renamed["id"], project_id)
        self.assertEqual(renamed["name"], "Ward Cooling")
        status, _, listed = self.request("GET", "/api/projects", cookie=cookie)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["id"], project_id)
        self.assertEqual(payload["current"]["name"], "Ward Cooling")
        match = [item for item in payload["projects"] if item["id"] == project_id]
        self.assertEqual(match[0]["name"], "Ward Cooling")
        meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["name"], "Ward Cooling")
        # the system part def is renamed with the project (spec 0063);
        # the package and the context file stay
        self.assertEqual(meta["system"], "WardCooling")
        self.assertTrue(renamed["modelChanged"])
        after = {p.name: p.read_text(encoding="utf-8") for p in folder.glob("*.sysml")}
        self.assertEqual(set(after), set(before_sysml))
        self.assertIn("package Project {", after["Project.sysml"])
        self.assertIn("part def WardCooling {", after["Project.sysml"])
        self.assertEqual((folder / "ProjectContext.sysml").read_bytes(),
                         before_sysml["ProjectContext.sysml"])
        kept = (folder / "project.json").read_bytes()
        for bad in ("", "   ", "\n\t", "z" * (projects_mod.NAME_MAX + 1)):
            status, _, err = self.request(
                "POST", "/api/projects/rename", {"name": bad}, cookie
            )
            self.assertEqual(status, 400, bad)
            self.assertIn("project name", err)
        self.assertEqual((folder / "project.json").read_bytes(), kept)
        status, _, body = self.request(
            "POST", "/api/projects/rename",
            {"name": "y" * projects_mod.NAME_MAX}, cookie,
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["name"], "y" * projects_mod.NAME_MAX)
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        self.assertTrue(folder.is_dir())

    def test_query_project_selects_that_project_and_unknown_does_not(self):
        info = self.library.create_empty(name="Linked")
        folder = self.root / "projects" / info["id"]
        (folder / "Marker.sysml").write_text(
            "package Marker {\n    part def FromLink;\n}\n",
            encoding="utf-8",
        )
        status, headers, page = self.request(
            "GET", "/?project=%s&view=context" % info["id"])
        self.assertEqual(status, 200)
        self.assertIn('id="copyLinkBtn"', page)
        self.assertNotIn("FromLink", page)
        self.assertNotIn("sentinel-spine-cooling", page)
        cookie = _cookie_pair(headers["Set-Cookie"])
        self.assertIn(info["id"], cookie)
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("FromLink", body)
        self.assertNotIn("DoNotTouch", body)

        status, headers, _ = self.request(
            "GET", "/?project=missing-project&view=context", cookie=cookie)
        self.assertEqual(status, 200)
        for item in headers.get_all("Set-Cookie") or []:
            self.assertNotIn("missing-project", item)
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("FromLink", body)
        self.assertNotIn("DoNotTouch", body)

        status, _, body = self.request(
            "GET", "/api/model?project=../%s" % info["id"], cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("FromLink", body)
        self.assertNotIn("DoNotTouch", body)

        status, headers, _ = self.request(
            "GET", "/?project=repository", cookie=cookie)
        self.assertEqual(status, 200)
        for item in headers.get_all("Set-Cookie") or []:
            self.assertNotIn("repository", item)
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("FromLink", body)
        self.assertNotIn("DoNotTouch", body)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_read_only_projects_cannot_be_renamed(self):
        status, headers, _ = self.request("POST", "/api/projects/example", {})
        self.assertEqual(status, 200)
        cookie = _cookie_pair(headers["Set-Cookie"])
        before_dirs = {p.name for p in (self.root / "projects").iterdir()}
        status, _, err = self.request(
            "POST", "/api/projects/rename", {"name": "Nope"}, cookie
        )
        self.assertEqual(status, 403, err)
        self.assertEqual(
            {p.name for p in (self.root / "projects").iterdir()}, before_dirs
        )
        status, _, err = self.request(
            "POST", "/api/projects/open", {"id": "repository"}
        )
        self.assertEqual(status, 404, err)
        self.assertFalse((self.root / "project.json").exists())
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_model_edit_writes_the_open_project(self):
        _, headers, _ = self.request("GET", "/api/projects")
        cookie = _cookie_pair(headers["Set-Cookie"])
        status, _, body = self.request("POST", "/api/model/edit", {
            "action": "add_stakeholder",
            "name": "Nurse",
            "description": "On the ward",
        }, cookie)
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertTrue(result["ok"])
        self.assertNotIn("switchedProject", result)
        status, _, model = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("Nurse", {n["name"] for n in json.loads(model)["nodes"]})
        self.assertEqual(list(self.root.glob("*.sysml")), [self.sentinel])
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_a_project_saves_its_own_files(self):
        status, headers, body = self.request("GET", "/api/projects")
        self.assertEqual(status, 200, body)
        cookie = _cookie_pair(headers["Set-Cookie"])
        project_id = json.loads(body)["current"]["id"]
        folder = self.root / "projects" / project_id
        status, _, written = self.request(
            "PUT", "/api/views/context",
            {"name": "Context", "elements": ["NewProject::System"]}, cookie,
        )
        self.assertEqual(status, 200, written)
        view = folder / "views" / "context.json"
        self.assertTrue(view.is_file())
        status, _, written = self.request(
            "POST", "/api/layout", {"docs": {"NewProject::System": "notes"}}, cookie
        )
        self.assertEqual(status, 200, written)
        layout = folder / "layout.json"
        self.assertIn("notes", layout.read_text(encoding="utf-8"))
        self.assertFalse((self.root / "layout.json").exists())
        self.assertFalse((self.root / "views").exists())
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        status, _, _ = self.request("DELETE", "/api/views/context", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertFalse(view.exists())

    def test_infusion_example_opens_and_a_write_copies_it(self):
        source = projects_mod.infusion_dir() / "InfusionPumpExample.sysml"
        before = source.read_bytes()
        status, headers, body = self.request(
            "POST", "/api/projects/example", {"id": "infusion"}
        )
        self.assertEqual(status, 200, body)
        opened = json.loads(body)
        self.assertEqual(opened["id"], "infusion")
        self.assertEqual(opened["name"], projects_mod.INFUSION_NAME)
        cookie = _cookie_pair(headers["Set-Cookie"])
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        model = json.loads(body)
        self.assertEqual(model["warnings"], [])
        names = {n["name"] for n in model["nodes"]}
        self.assertIn("InfuseMedicationUC", names)
        self.assertIn("Infusing", names)
        status, _, views = self.request("GET", "/api/views", cookie=cookie)
        view_ids = {v["id"] for v in json.loads(views)}
        self.assertIn("use-case", view_ids)
        self.assertIn("behavior", view_ids)
        status, _, listed = self.request("GET", "/api/projects", cookie=cookie)
        examples = {item["id"]: item["name"] for item in json.loads(listed)["examples"]}
        self.assertEqual(examples["example"], "Insulin pump")
        self.assertEqual(examples["infusion"], projects_mod.INFUSION_NAME)
        status, headers, written = self.request(
            "PUT", "/api/views/use-case",
            {"version": 1, "name": "Infuse medication", "elements": [], "nodes": {}},
            cookie,
        )
        self.assertEqual(status, 200, written)
        saved = json.loads(written)
        self.assertNotEqual(saved["switchedProject"], "infusion")
        status, _, listed = self.request(
            "GET", "/api/projects",
            cookie=_cookie_pair(headers["Set-Cookie"]),
        )
        self.assertEqual(
            json.loads(listed)["current"]["name"], projects_mod.INFUSION_COPY_NAME
        )
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_local_workspace_ignores_a_project_password(self):
        project_id = self.library.default_id
        env = "PROJECT_PASSWORD_" + project_id.upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        try:
            status, headers, body = self.request(
                "POST", "/api/projects/open", {"id": project_id}
            )
            self.assertEqual(status, 200, body)
            opened = json.loads(body)
            self.assertEqual(opened["name"], "New project")
            self.assertFalse(opened.get("locked"))
            self.assertFalse(opened.get("protected"))
            cookie = _cookie_pair(headers["Set-Cookie"])
            status, _, body = self.request("GET", "/api/model", cookie=cookie)
            self.assertEqual(status, 200)
            self.assertIn("NewProject", body)
            self.assertNotIn("dummy-secret", body)
            self.assertEqual(self.sentinel.read_bytes(), self.before)
        finally:
            os.environ.pop(env, None)


class ProjectCloudTests(unittest.TestCase):
    """Hosted mode: one project is open at a time, and none is created unasked."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.bare = root / "remote.git"
        _git(root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        seed = root / "seed"
        _git(root, "clone", "-q", str(self.bare), str(seed))
        (seed / "CoolSpineSystemContext.sysml").write_text(
            SPINE_SENTINEL, encoding="utf-8"
        )
        _git(seed, "add", "-A")
        _git(seed, "commit", "-q", "-m", "seed spine model")
        _git(seed, "push", "-q", "origin", "HEAD:main")
        self.work = root / "work"
        self.sync = cloud_mod.GitSync(
            str(self.bare), self.work, "main", pull_interval=0, async_push=False
        )
        self.sync.clone_or_update()
        self.sentinel = self.work / "CoolSpineSystemContext.sysml"
        self.before = self.sentinel.read_bytes()
        self.library = projects_mod.ProjectLibrary(self.work)
        self.auth = _stub_auth()

        ctx = cloud_mod.CloudContext(self.sync, self.auth, self.work)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.work, self.work / "layout.json", ctx, library=self.library),
        )
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, body=None, cookie=None):
        return _http(self.port, method, path, body, cookie)

    def sign_in(self, code="alice", cookie=None):
        """Sign in. Returns the cookies the browser holds afterwards."""
        held = f"{cloud_mod.STATE_COOKIE}=abc"
        if cookie:
            held += "; " + cookie
        status, headers, _ = self.request(
            "GET", f"/auth/callback?code={code}&state=abc", cookie=held,
        )
        self.assertEqual(status, 302, _)
        jar = {}
        for part in (cookie or "").split("; "):
            name, _, value = part.partition("=")
            if name and value:
                jar[name] = value
        for raw in headers.get_all("Set-Cookie"):
            name, _, value = _cookie_pair(raw).partition("=")
            if value:
                jar[name] = value
            else:
                jar.pop(name, None)
        return "; ".join(f"{name}={value}" for name, value in jar.items())

    def login(self, code="alice"):
        """Sign in, then start a project the way the page does it.

        Signing in creates nothing (spec 0022). Most tests here want a
        project of their own next to the root model, so they ask for one.
        """
        session = self.sign_in(code)
        status, headers, body = self.request("POST", "/api/projects", {}, session)
        self.assertEqual(status, 200, body)
        project = _cookie_pair([
            c for c in headers.get_all("Set-Cookie")
            if c.startswith(projects_mod.PROJECT_COOKIE + "=")
        ][0])
        return session + "; " + project

    def _saved_projects(self):
        return [p for p in self.library.list_projects() if p["id"] != "repository"]

    def test_sign_in_creates_no_project_and_opens_none(self):
        base = _git(self.bare, "rev-parse", "HEAD")
        cookie = self.sign_in()
        self.assertIn(cloud_mod.SESSION_COOKIE + "=", cookie)
        self.assertNotIn(projects_mod.PROJECT_COOKIE + "=", cookie)
        self.assertEqual(self._saved_projects(), [])
        self.assertFalse((self.work / "projects").exists())
        self.assertEqual(_git(self.bare, "rev-parse", "HEAD"), base)
        status, _, page = self.request("GET", "/", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn('id="projectPicker"', page)
        # No project is open: the list is offered and the model is not.
        status, headers, listed = self.request("GET", "/api/projects", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertFalse(headers.get_all("Set-Cookie"))
        payload = json.loads(listed)
        self.assertIsNone(payload["current"]["id"])
        self.assertTrue(payload["canCreate"])
        self.assertEqual(payload["projects"], [])
        self.assertIn('id="pickerNew"', page)
        self.assertIn("New project", page)
        self.assertIn("There is no project yet. Start one to begin.", page)
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 409)
        self.assertNotIn("DoNotTouch", body)
        status, _, _ = self.request(
            "PUT", "/api/views/context", {"name": "Context"}, cookie)
        self.assertEqual(status, 409)
        self.assertEqual(self._saved_projects(), [])
        self.assertEqual(_git(self.bare, "rev-parse", "HEAD"), base)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_a_project_is_created_only_when_the_user_asks(self):
        cookie = self.login()
        projects = self._saved_projects()
        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["owner"], "alice")
        status, _, body = self.request("GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200)
        model = json.loads(body)
        self.assertIn("Project", model["package"])
        self.assertNotIn("DoNotTouch", [n["name"] for n in model["nodes"]])
        committed = _git(self.work, "log", "-1", "--name-only", "--pretty=format:")
        self.assertTrue(any(line.startswith("projects/") for line in committed.split()))
        self.assertNotIn("CoolSpineSystemContext.sysml", committed.split())
        shown = _git(self.bare, "show", "main:CoolSpineSystemContext.sysml")
        self.assertIn("sentinel-spine-cooling", shown)
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_signing_in_again_reopens_the_same_project(self):
        cookie = self.login()
        opened = self._saved_projects()[0]["id"]
        base = _git(self.bare, "rev-parse", "HEAD")
        project = [part for part in cookie.split("; ")
                   if part.startswith(projects_mod.PROJECT_COOKIE + "=")][0]
        # The session ended; the browser still holds the project cookie.
        again = self.sign_in("alice", cookie=project)
        self.assertIn(project, again)
        status, _, listed = self.request("GET", "/api/projects", cookie=again)
        self.assertEqual(json.loads(listed)["current"]["id"], opened)
        self.assertEqual(len(self._saved_projects()), 1)
        self.assertEqual(_git(self.bare, "rev-parse", "HEAD"), base)

    def test_session_without_a_project_cookie_opens_nothing(self):
        cookie = self.auth.make_session({"login": "alice", "name": "Alice", "id": 42})
        status, headers, body = self.request(
            "GET", "/api/model", cookie=f"{cloud_mod.SESSION_COOKIE}={cookie}"
        )
        self.assertEqual(status, 409)
        self.assertNotIn("DoNotTouch", body)
        self.assertFalse(headers.get_all("Set-Cookie"))
        self.assertFalse((self.work / "projects").exists())
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        status, _, _ = self.request("GET", "/api/model")
        self.assertEqual(status, 401)

    def _session_and_project(self, cookie, headers):
        session = [part for part in cookie.split("; ")
                   if part.startswith(cloud_mod.SESSION_COOKIE + "=")][0]
        opened = _cookie_pair([
            c for c in headers.get_all("Set-Cookie")
            if c.startswith(projects_mod.PROJECT_COOKIE + "=")
        ][0])
        return session + "; " + opened

    def test_a_project_save_is_committed_as_the_user(self):
        cookie = self.login()
        status, _, listed = self.request("GET", "/api/projects", cookie=cookie)
        project_id = json.loads(listed)["current"]["id"]
        status, _, written = self.request(
            "POST", "/api/layout", {"docs": {"NewProject::System": "notes"}}, cookie)
        self.assertEqual(status, 200, written)
        log = _git(self.work, "log", "-1", "--format=%an <%ae>|%s").strip()
        self.assertEqual(
            log,
            "Alice <42+alice@users.noreply.github.com>|Update explorer layout",
        )
        remote = _git(self.bare, "log", "-1", "--format=%an <%ae>|%s").strip()
        self.assertEqual(remote, log)
        names = _git(self.work, "log", "-1", "--name-only", "--pretty=format:")
        self.assertIn(f"projects/{project_id}/layout.json", names.split())
        self.assertNotIn("CoolSpineSystemContext.sysml", names.split())
        shown = _git(self.bare, "show", f"main:projects/{project_id}/layout.json")
        self.assertIn("notes", shown)
        self.assertNotIn("dummy", shown)
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        status, _, written = self.request("POST", "/api/model/edit", {
            "action": "add_stakeholder",
            "name": "Nurse",
            "description": "On the ward",
        }, cookie)
        self.assertEqual(status, 200, written)
        self.assertTrue(json.loads(written)["ok"])
        texts = "\n".join(
            p.read_text(encoding="utf-8")
            for p in (self.work / "projects" / project_id).rglob("*.sysml"))
        self.assertIn("Nurse", texts)
        self.assertNotIn("Nurse", self.sentinel.read_text(encoding="utf-8"))
        committed = _git(self.work, "log", "-1", "--name-only", "--pretty=format:")
        self.assertIn(f"projects/{project_id}/ProjectContext.sysml", committed.split())
        self.assertEqual(self.sentinel.read_bytes(), self.before)

    def test_presence_is_committed(self):
        """Spec 0080: the name is committed with the project, as the user."""
        cookie = self.login()
        status, _, listed = self.request("GET", "/api/projects", cookie=cookie)
        project_id = json.loads(listed)["current"]["id"]
        status, _, body = self.request(
            "POST", "/api/projects/presence", {"name": "Anna Example"}, cookie)
        self.assertEqual(status, 200, body)
        shown = _git(self.bare, "show", f"main:projects/{project_id}/project.json")
        self.assertIn('"name": "Anna Example"', shown)
        message = _git(self.bare, "log", "-1", "--format=%s")
        self.assertEqual(message.strip(), "Anna Example opened the project")

    def test_named_create_and_rename_are_committed(self):
        cookie = self.login()
        session = [part for part in cookie.split("; ")
                   if part.startswith(cloud_mod.SESSION_COOKIE + "=")][0]
        base = _git(self.bare, "rev-parse", "HEAD")
        status, _, err = self.request(
            "POST", "/api/projects", {"name": "   "}, cookie
        )
        self.assertEqual(status, 400, err)
        self.assertIn("project name is empty", err)
        self.assertEqual(_git(self.bare, "rev-parse", "HEAD"), base)

        status, headers, body = self.request(
            "POST", "/api/projects", {"name": "  Cooling Study  "}, cookie
        )
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        self.assertEqual(created["name"], "Cooling Study")
        opened = session + "; " + _cookie_pair(headers["Set-Cookie"])
        status, _, listed = self.request("GET", "/api/projects", cookie=opened)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["id"], created["id"])
        self.assertEqual(payload["current"]["name"], "Cooling Study")
        shown = _git(
            self.bare, "show", f"main:projects/{created['id']}/project.json"
        )
        self.assertIn('"name": "Cooling Study"', shown)
        package = _git(
            self.bare, "show", f"main:projects/{created['id']}/Project.sysml"
        )
        self.assertIn("package Project {", package)
        self.assertNotIn("Cooling Study", package)

        before = _git(self.bare, "rev-parse", "HEAD")
        for bad in ("", "   ", "z" * (projects_mod.NAME_MAX + 1)):
            status, _, err = self.request(
                "POST", "/api/projects/rename", {"name": bad}, opened
            )
            self.assertEqual(status, 400, bad)
            self.assertIn("project name", err)
        self.assertEqual(_git(self.bare, "rev-parse", "HEAD"), before)

        status, _, body = self.request(
            "POST", "/api/projects/rename", {"name": "Ward Cooling"}, opened
        )
        self.assertEqual(status, 200, body)
        renamed = json.loads(body)
        self.assertEqual(renamed["id"], created["id"])
        self.assertEqual(renamed["name"], "Ward Cooling")
        status, _, listed = self.request("GET", "/api/projects", cookie=opened)
        payload = json.loads(listed)
        self.assertEqual(payload["current"]["name"], "Ward Cooling")
        names = {item["id"]: item["name"] for item in payload["projects"]}
        self.assertEqual(names[created["id"]], "Ward Cooling")
        shown = _git(
            self.bare, "show", f"main:projects/{created['id']}/project.json"
        )
        self.assertIn('"name": "Ward Cooling"', shown)
        message = _git(self.work, "log", "-1", "--pretty=%s")
        self.assertIn("Rename project to 'Ward Cooling'", message)
        self.assertTrue((self.work / "projects" / created["id"]).is_dir())
        self.assertFalse((self.work / "projects" / "Ward Cooling").exists())
        self.assertEqual(self.sentinel.read_bytes(), self.before)
        committed = _git(self.work, "log", "-1", "--name-only", "--pretty=format:")
        # the system part def is renamed in the same commit (spec 0063)
        self.assertEqual(
            sorted(line for line in committed.splitlines() if line.strip()),
            [f"projects/{created['id']}/Project.sysml",
             f"projects/{created['id']}/project.json"],
        )
        package = _git(
            self.bare, "show", f"main:projects/{created['id']}/Project.sysml"
        )
        self.assertIn("part def WardCooling", package)

    def test_a_project_stays_locked_until_the_session_is_unlocked(self):
        session = self.sign_in()
        status, _, body = self.request(
            "POST", "/api/projects", {"name": "Fixture"}, session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        env = "PROJECT_PASSWORD_" + created["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        try:
            status, headers, body = self.request(
                "POST", "/api/projects/open", {"id": created["id"]}, session)
            self.assertEqual(status, 200, body)
            opened = json.loads(body)
            self.assertEqual(opened["name"], "Fixture")
            self.assertTrue(opened["locked"])
            project = _cookie_pair([
                c for c in headers.get_all("Set-Cookie")
                if c.startswith(projects_mod.PROJECT_COOKIE + "=")
            ][0])
            locked = session + "; " + project
            status, _, page = self.request("GET", "/", cookie=locked)
            self.assertEqual(status, 200)
            self.assertIn('id="unlockForm"', page)
            self.assertNotIn('"name": "Fixture"', page)
            for path in ("/api/model", "/api/views", "/api/layout"):
                status, _, body = self.request("GET", path, cookie=locked)
                self.assertEqual(status, 403, path)
                self.assertNotIn('"nodes"', body)
                self.assertTrue(json.loads(body)["locked"])
            status, bad_headers, body = self.request(
                "POST", "/api/projects/unlock",
                {"password": "not-the-password"}, locked)
            self.assertEqual(status, 403, body)
            self.assertNotIn("not-the-password", body)
            self.assertFalse(bad_headers.get_all("Set-Cookie"))
            status, good_headers, body = self.request(
                "POST", "/api/projects/unlock",
                {"password": "dummy-secret"}, locked)
            self.assertEqual(status, 200, body)
            self.assertNotIn("dummy-secret", body)
            new_session = _cookie_pair([
                c for c in good_headers.get_all("Set-Cookie")
                if c.startswith(cloud_mod.SESSION_COOKIE + "=")
            ][0])
            unlocked = new_session + "; " + project
            status, _, body = self.request("GET", "/api/model", cookie=unlocked)
            self.assertEqual(status, 200)
            self.assertIn('"name": "Fixture"', body)
            status, _, body = self.request("GET", "/api/model", cookie=locked)
            self.assertEqual(status, 403)
            self.assertNotIn('"nodes"', body)
            status, _, written = self.request(
                "POST", "/api/layout", {"docs": {"ok": True}}, unlocked)
            self.assertEqual(status, 200, written)
            layout = self.work / "projects" / created["id"] / "layout.json"
            self.assertNotIn("dummy-secret", layout.read_text(encoding="utf-8"))
            saved = _git(self.work, "log", "-1", "--format=%an <%ae>|%s").strip()
            self.assertEqual(
                saved,
                "Alice <42+alice@users.noreply.github.com>|Update explorer layout",
            )
            self.assertEqual(self.sentinel.read_bytes(), self.before)
        finally:
            os.environ.pop(env, None)

    def test_deep_link_does_not_open_a_locked_project(self):
        holder = self.login()
        status, _, body = self.request(
            "POST", "/api/projects", {"name": "Fixture"}, holder)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        env = "PROJECT_PASSWORD_" + created["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        try:
            status, headers, page = self.request(
                "GET", f"/?project={created['id']}&view=context", cookie=holder)
            self.assertEqual(status, 200)
            self.assertNotIn('"name": "Fixture"', page)
            for item in headers.get_all("Set-Cookie") or []:
                if item.startswith(projects_mod.PROJECT_COOKIE + "="):
                    self.assertNotIn(created["id"], item.split(";", 1)[0])
            status, _, body = self.request(
                "GET", f"/api/model?project={created['id']}", cookie=holder)
            self.assertEqual(status, 200)
            self.assertNotIn('"name": "Fixture"', body)
            self.assertIn("NewProject", body)
            self.assertEqual(self.sentinel.read_bytes(), self.before)
        finally:
            os.environ.pop(env, None)

    def test_deep_link_opens_a_project_after_unlock(self):
        holder = self.login()
        status, _, body = self.request(
            "POST", "/api/projects", {"name": "Fixture"}, holder)
        created = json.loads(body)
        env = "PROJECT_PASSWORD_" + created["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        try:
            status, _, missed = self.request(
                "POST", "/api/projects/unlock",
                {"password": "dummy-secret", "id": created["id"]}, holder)
            self.assertEqual(status, 400, missed)
            self.assertNotIn("dummy-secret", missed)
            status, open_headers, opened = self.request(
                "POST", "/api/projects/open", {"id": created["id"]}, holder)
            self.assertEqual(status, 200, opened)
            self.assertTrue(json.loads(opened)["locked"])
            locked = self._session_and_project(holder, open_headers)
            status, good_headers, body = self.request(
                "POST", "/api/projects/unlock",
                {"password": "dummy-secret"}, locked)
            self.assertEqual(status, 200, body)
            new_session = _cookie_pair([
                c for c in good_headers.get_all("Set-Cookie")
                if c.startswith(cloud_mod.SESSION_COOKIE + "=")
            ][0])
            status, headers, page = self.request(
                "GET", f"/?project={created['id']}", cookie=new_session)
            self.assertEqual(status, 200)
            self.assertNotIn('"name": "Fixture"', page)
            pinned = [
                c for c in (headers.get_all("Set-Cookie") or [])
                if c.startswith(projects_mod.PROJECT_COOKIE + "=")
            ]
            self.assertTrue(pinned)
            self.assertIn(created["id"], pinned[0])
            status, _, body = self.request(
                "GET", "/api/model",
                cookie=new_session + "; " + _cookie_pair(pinned[0]))
            self.assertEqual(status, 200)
            self.assertIn('"name": "Fixture"', body)
            status, _, still = self.request(
                "GET", f"/api/model?project={created['id']}", cookie=holder)
            self.assertNotIn('"name": "Fixture"', still)
        finally:
            os.environ.pop(env, None)

    def test_startup_creates_no_built_in_project(self):
        self.assertFalse(hasattr(cloud_mod, "ensure_hosted_projects"))
        self.assertFalse((self.work / "projects" / "peritasai").exists())
        self.assertEqual(self._saved_projects(), [])
        session = self.sign_in()
        status, _, body = self.request(
            "POST", "/api/projects", {"name": "Fixture"}, session)
        created = json.loads(body)
        env = "PROJECT_PASSWORD_" + created["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        other = None
        try:
            status, headers, body = self.request(
                "POST", "/api/projects/open", {"id": created["id"]}, session)
            self.assertTrue(json.loads(body)["locked"])
            locked = self._session_and_project(session, headers)
            status, _, body = self.request(
                "POST", "/api/projects/unlock", {"password": "other"}, locked)
            self.assertEqual(status, 403)
            os.environ[env] = "   "
            status, _, body = self.request(
                "GET", f"/api/model?project={created['id']}", cookie=session)
            self.assertEqual(status, 200, body)
            self.assertIn('"name": "Fixture"', body)
            os.environ.pop(env, None)
            status, _, body = self.request(
                "POST", "/api/projects", {"name": "Other"}, session)
            other = json.loads(body)
            other_env = "PROJECT_PASSWORD_" + other["id"].upper().replace("-", "_")
            os.environ[other_env] = "dummy-other"
            status, _, body = self.request(
                "POST", "/api/projects/open", {"id": other["id"]}, session)
            self.assertTrue(json.loads(body)["locked"])
            self.assertEqual(json.loads(body)["name"], "Other")
        finally:
            os.environ.pop(env, None)
            if other is not None:
                os.environ.pop(
                    "PROJECT_PASSWORD_" + other["id"].upper().replace("-", "_"),
                    None)

    def test_anonymous_cannot_unlock_a_locked_project(self):
        info = self.library.create_empty(name="Fixture")
        self.sync.commit_and_push(info["files"], "Create project 'Fixture'")
        env = "PROJECT_PASSWORD_" + info["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        server = None
        try:
            cookie = f"{projects_mod.PROJECT_COOKIE}={info['id']}"
            ctx = cloud_mod.CloudContext(self.sync, None, self.work)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(
                    self.work, self.work / "layout.json", ctx, library=self.library),
            )
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            status, headers, body = _http(
                port, "POST", "/api/projects/open", {"id": info["id"]}, cookie)
            self.assertEqual(status, 200, body)
            self.assertTrue(json.loads(body)["locked"])
            pinned = _cookie_pair([
                c for c in headers.get_all("Set-Cookie")
                if c.startswith(projects_mod.PROJECT_COOKIE + "=")
            ][0])
            status, _, body = _http(port, "GET", "/api/model", cookie=pinned)
            self.assertEqual(status, 403)
            self.assertNotIn('"nodes"', body)
            status, _, body = _http(
                port, "POST", "/api/projects/unlock",
                {"password": "dummy-secret"}, cookie=pinned)
            self.assertEqual(status, 401)
            self.assertNotIn("dummy-secret", body)
            self.assertEqual(self.sentinel.read_bytes(), self.before)
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
            os.environ.pop(env, None)

    def test_a_locked_project_is_not_readable_from_another_project(self):
        locked_info = self.library.create_empty(name="Secret")
        note = locked_info["dir"] / "notes.md"
        note.write_text("secret-note", encoding="utf-8")
        self.sync.commit_and_push(locked_info["files"] + [note], "Add a note")
        cookie = self.login()
        env = "PROJECT_PASSWORD_" + locked_info["id"].upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        target = f"../{locked_info['id']}/notes.md"
        try:
            status, _, body = self.request(
                "GET", "/api/doc?path=" + urllib.parse.quote(target), cookie=cookie)
            self.assertEqual(status, 404)
            self.assertNotIn("secret-note", body)
        finally:
            os.environ.pop(env, None)
        status, _, body = self.request(
            "GET", "/api/doc?path=" + urllib.parse.quote(target), cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(body, "secret-note")
        status, _, body = self.request(
            "GET", "/api/doc?path=" + urllib.parse.quote(
                "../../CoolSpineSystemContext.sysml"), cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("sentinel-spine-cooling", body)

    def test_git_folder_is_not_served_or_listed(self):
        cookie = self.login()
        self.assertTrue((self.work / ".git" / "config").is_file())
        status, _, body = self.request(
            "GET", "/api/doc?path=" + urllib.parse.quote("../../.git/config"),
            cookie=cookie)
        self.assertEqual(status, 404)
        self.assertNotIn("[core]", body)
        status, _, body = self.request("GET", "/api/browse?path=", cookie=cookie)
        self.assertEqual(status, 200, body)
        names = [entry["name"] for entry in json.loads(body)["entries"]]
        self.assertNotIn(".git", names)
        status, _, _ = self.request("GET", "/api/browse?path=.git", cookie=cookie)
        self.assertEqual(status, 404)
        status, _, _ = self.request(
            "GET", "/api/browse?path=../../.git", cookie=cookie)
        self.assertEqual(status, 404)

    def test_one_project_cannot_read_a_locked_neighbours_files(self):
        secret = self.library.ensure_project("fixture", "Fixture", "Fixture")
        note = secret["dir"] / "notes.md"
        note.write_text("fixture-secret-note", encoding="utf-8")
        cookie = self.login()
        env = "PROJECT_PASSWORD_FIXTURE"
        os.environ[env] = "dummy-secret"
        try:
            status, _, body = self.request(
                "GET", "/api/doc?path=../fixture/notes.md", cookie=cookie)
            self.assertEqual(status, 404)
            self.assertNotIn("fixture-secret-note", body)
            status, _, body = self.request(
                "GET", "/api/browse?path=../fixture", cookie=cookie)
            self.assertEqual(status, 404)
            self.assertNotIn("notes.md", body)
        finally:
            os.environ.pop(env, None)
        status, _, body = self.request(
            "GET", "/api/doc?path=../fixture/notes.md", cookie=cookie)
        self.assertEqual((status, body), (200, "fixture-secret-note"))

@unittest.skipUnless(shutil.which("git"), "git not found")
class LocalBaselineGitTests(unittest.TestCase):
    """Spec 0085: Set baseline in the local explorer commits and pushes."""

    def setUp(self):
        from unittest.mock import patch
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.bare = root / "remote.git"
        _git(root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        self.repo = root / "repo"
        _git(root, "clone", "-q", str(self.bare), str(self.repo))
        for key, value in (("user.name", "Dev"), ("user.email", "dev@example.org"),
                           ("commit.gpgsign", "false"), ("core.fsmonitor", "false")):
            _git(self.repo, "config", key, value)
        (self.repo / "README.md").write_text("tool\n", encoding="utf-8")
        _git(self.repo, "add", "README.md")
        _git(self.repo, "commit", "-q", "-m", "seed")
        _git(self.repo, "push", "-q", "-u", "origin", "main")
        self.library = projects_mod.ProjectLibrary(self.repo)
        self.project = self.library.create_empty("dev", "Vacuum Cleaner")
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("SYSTEM_EXPLORER_NO_GIT", None)

    def remote_log(self):
        return _git(self.bare, "log", "--format=%s", "main").splitlines()

    def test_baseline_commits_only_the_project_and_pushes(self):
        from system_explorer import local_git
        # unrelated work in the repository stays as it is
        (self.repo / "README.md").write_text("tool, edited\n", encoding="utf-8")
        (self.repo / "notes.txt").write_text("staged\n", encoding="utf-8")
        _git(self.repo, "add", "notes.txt")
        result = local_git.commit_and_push([self.project["dir"]], "Set baseline Review 1")
        self.assertEqual(result, {"repo": True, "committed": True,
                                  "pushed": True, "error": ""})
        self.assertEqual(self.remote_log()[0], "Set baseline Review 1")
        files = _git(self.bare, "show", "--name-only", "--format=", "main").split()
        self.assertTrue(files)
        self.assertTrue(all(f.startswith("projects/") for f in files), files)
        status = _git(self.repo, "status", "--porcelain")
        self.assertIn(" M README.md", status)
        self.assertIn("A  notes.txt", status)
        # nothing new: no second commit
        again = local_git.commit_and_push([self.project["dir"]], "Set baseline 2")
        self.assertFalse(again["committed"])
        self.assertEqual(self.remote_log()[0], "Set baseline Review 1")
        # the whole repository is never committed this way
        whole = local_git.commit_and_push([self.repo], "Everything")
        self.assertFalse(whole["committed"])
        self.assertIn("whole repository", whole["error"])

    def test_a_failed_push_keeps_the_commit_and_says_why(self):
        from system_explorer import local_git
        _git(self.repo, "remote", "set-url", "origin", str(self.repo.parent / "gone.git"))
        result = local_git.commit_and_push([self.project["dir"]], "Set baseline X")
        self.assertTrue(result["committed"])
        self.assertFalse(result["pushed"])
        self.assertTrue(result["error"])
        self.assertIn("Set baseline X", _git(self.repo, "log", "-1", "--format=%s"))

    def test_set_baseline_in_the_local_explorer_commits(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
            self.repo, self.repo / "layout.json", library=self.library))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        cookie = f"{projects_mod.PROJECT_COOKIE}={self.project['id']}"
        status, _, body = _http(server.server_address[1], "POST", "/api/overview",
                                {"op": "baseline", "name": "Meeting 1"}, cookie)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["git"]["pushed"], True)
        self.assertEqual(self.remote_log()[0], "Set baseline Meeting 1")

    def test_off_outside_a_repository_and_with_the_switch(self):
        from system_explorer import local_git
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(local_git.commit_and_push([Path(tmp)], "x")["repo"], False)
        os.environ["SYSTEM_EXPLORER_NO_GIT"] = "1"
        self.assertEqual(
            local_git.commit_and_push([self.project["dir"]], "x")["repo"], False)


class DescribeProjectTests(unittest.TestCase):
    """Spec 0083: the first guided activity says what the project is about."""

    METHODOLOGY = Path(__file__).resolve().parents[1] / "methodology"

    def settings(self, folder):
        from assistant.config import load_settings
        return load_settings(environ={
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_API_KEY": "sk-test-secret",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(folder),
            "EXPLORER_URL": "http://127.0.0.1:9/",
        }, files={})

    def new_project(self, tmp, name="Vacuum Cleaner"):
        library = projects_mod.ProjectLibrary(Path(tmp))
        return library.create_empty("alice", name)["dir"]

    def script(self):
        from assistant.tools import methodology_module
        return methodology_module("project_description.py")

    def test_methodology_puts_the_description_first(self):
        import yaml
        declared = yaml.safe_load(
            (self.METHODOLOGY / "product-development.yaml").read_text(encoding="utf-8"))
        first = declared["activities"][0]
        self.assertEqual(first["id"], "describe-the-project")
        self.assertEqual(first["order"], 1)
        self.assertEqual(first["reference"]["repository"], "none")
        self.assertIn("EC1", first["reference"]["excluded"])
        self.assertEqual([a["order"] for a in declared["activities"]],
                         list(range(1, len(declared["activities"]) + 1)))
        self.assertEqual(_ACTIVITIES[0].id, "describe-the-project")
        self.assertEqual(_ACTIVITIES[1].id, "identify-stakeholders")
        from assistant import activities
        self.assertEqual(activities.count_word(), "eight")

    def test_done_when_the_overview_shows_a_description(self):
        from assistant.agent import current_activity
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.new_project(tmp)
            activity, state = current_activity(folder)
            self.assertEqual(activity.id, "describe-the-project")
            self.assertIsNone(state)
            # written in the Overview (spec 0063), not in the chat
            from system_explorer import system_element
            system_element.write_doc(folder, "VacuumCleaner",
                                     "A robot that vacuums day care floors.")
            activity, _state = current_activity(folder)
            self.assertEqual(activity.id, "identify-stakeholders")
            progress = overview_mod.method_progress(folder)
            self.assertEqual(progress[0]["status"], "done")
            self.assertEqual(progress[1]["status"], "next")
        with tempfile.TemporaryDirectory() as tmp:
            # an older project keeps the description in overview.json
            folder = Path(tmp)
            (folder / "overview.json").write_text(json.dumps(
                {"summary": "An infusion pump."}), encoding="utf-8")
            self.assertEqual(overview_mod.project_description(folder),
                             "An infusion pump.")
            self.assertEqual(current_activity(folder)[0].id,
                             "identify-stakeholders")

    def test_apply_writes_the_system_doc_of_a_new_project(self):
        script = self.script()
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.new_project(tmp)
            check = script.execute("check", folder)
            self.assertIn("Status: open", check.report)
            self.assertFalse((folder / "process").exists())
            too_long = script.execute("apply", folder, text="x" * 401)
            self.assertEqual(too_long.code, 1)
            self.assertIn("longer than 400", too_long.report)
            done = script.execute(
                "apply", folder, text="A robot that  vacuums day care floors.")
            self.assertEqual(done.code, 0, done.report)
            self.assertIn("Status: done", done.report)
            text = (folder / "Project.sysml").read_text(encoding="utf-8")
            self.assertIn("doc /* A robot that vacuums day care floors. */", text)
            self.assertFalse((folder / "overview.json").exists())
            state = (folder / "process" / "description_state.yaml").read_text(
                encoding="utf-8")
            self.assertIn("status: done", state)
            self.assertIn("system: VacuumCleaner", state)

    def test_chat_tool_writes_the_description(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.new_project(tmp)
            settings = self.settings(folder)
            refused = run_tool("description_apply", {"description": " "}, settings)
            self.assertIn("Rejected", refused)
            done = run_tool("description_apply", {
                "description": "A robot that vacuums day care floors."}, settings)
            self.assertIn("Describe the project is done.", done)
            self.assertIn("A robot that vacuums day care floors.",
                          run_tool("description_check", {}, settings))
            model, _paths = app_mod.load_folder(folder)
            self.assertEqual(
                overview_mod.system_info(folder, model)["doc"],
                "A robot that vacuums day care floors.")

    def test_new_project_greeting_asks_what_it_is_about(self):
        from assistant.agent import GREETING_QUESTION, opening_text, suggestions
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.new_project(tmp)
            opening = opening_text(folder)
            self.assertIn("description of what it is about", opening)
            self.assertTrue(opening.endswith(GREETING_QUESTION))
            self.assertIn("who is it for", GREETING_QUESTION)
            self.assertIn("Draft a description from what I tell you",
                          suggestions(folder))
            from system_explorer import system_element
            system_element.write_doc(folder, "VacuumCleaner", "A robot.")
            opening = opening_text(folder)
            self.assertIn("Describe the project is finished for this folder", opening)
            self.assertIn("who has a stake", opening)


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class DeferredCommitTests(unittest.TestCase):
    """Spec 0082: hosted saves wait for autosave, a baseline or Save version."""

    # the same hosted workspace as ProjectCloudTests, without its tests
    setUp_hosted = ProjectCloudTests.setUp
    tearDown = ProjectCloudTests.tearDown
    request = ProjectCloudTests.request
    sign_in = ProjectCloudTests.sign_in
    login = ProjectCloudTests.login

    def setUp(self):
        self.setUp_hosted()
        self.sync.autosave_seconds = 300  # deferred; the timer is not started
        self.sync.remind_seconds = 300

    def remote_subjects(self):
        return _git(self.bare, "log", "--format=%s", "main").splitlines()

    def status(self, cookie):
        status, _, body = self.request("GET", "/api/save-status", cookie=cookie)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def save_view(self, cookie, name="Context"):
        status, _, body = self.request(
            "PUT", "/api/views/context", {"name": name}, cookie)
        self.assertEqual(status, 200, body)

    def test_saves_are_pending_until_autosave(self):
        base = _git(self.bare, "rev-parse", "main")
        cookie = self.login()
        self.save_view(cookie)
        self.assertEqual(_git(self.bare, "rev-parse", "main"), base)
        info = self.status(cookie)
        self.assertTrue(info["deferred"])
        self.assertTrue(info["pending"])
        self.assertIsNotNone(info["unnamedSeconds"])
        self.assertEqual(info["remindSeconds"], 300)
        self.assertTrue(self.sync.autosave())
        log = _git(self.bare, "log", "-1", "--format=%an|%s%n%b", "main")
        self.assertTrue(log.startswith(cloud_mod.BOT_NAME + "|Autosave: "), log)
        self.assertIn("Update view 'Context' (Alice)", log)
        self.assertIn("Create project", log)
        info = self.status(cookie)
        self.assertFalse(info["pending"])
        # autosave does not name the changes: the reminder still counts
        self.assertIsNotNone(info["unnamedSeconds"])
        self.assertFalse(self.sync.autosave())  # nothing left

    def test_baseline_commits_the_project_at_once(self):
        cookie = self.login()
        self.save_view(cookie)
        status, _, body = self.request(
            "POST", "/api/overview", {"op": "baseline", "name": "Review 1"},
            cookie)
        self.assertEqual(status, 200, body)
        log = _git(self.bare, "log", "-1", "--format=%an|%s", "main").strip()
        self.assertEqual(log, "Alice|Set baseline Review 1")
        files = _git(self.bare, "show", "--name-only", "--format=", "main")
        self.assertIn("views/context.json", files)
        self.assertIn("project.json", files)
        info = self.status(cookie)
        self.assertFalse(info["pending"])
        self.assertIsNone(info["unnamedSeconds"])

    def test_save_version_names_the_changes(self):
        cookie = self.login()
        self.save_view(cookie)
        status, _, body = self.request(
            "POST", "/api/save-version", {"message": "  "}, cookie)
        self.assertEqual(status, 400, body)
        status, _, body = self.request(
            "POST", "/api/save-version", {"message": "Draw the context"},
            cookie)
        self.assertEqual(status, 200, body)
        result = json.loads(body)
        self.assertTrue(result["ok"])
        self.assertTrue(result["committed"])
        self.assertIsNone(result["unnamedSeconds"])
        log = _git(self.bare, "log", "-1", "--format=%an|%s", "main").strip()
        self.assertEqual(log, "Alice|Draw the context")
        files = _git(self.bare, "show", "--name-only", "--format=", "main")
        self.assertIn("views/context.json", files)

    def test_save_version_after_autosave_is_an_empty_commit(self):
        cookie = self.login()
        self.save_view(cookie)
        self.sync.autosave()
        status, _, body = self.request(
            "POST", "/api/save-version", {"message": "Context agreed"}, cookie)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.remote_subjects()[0], "Context agreed")
        files = _git(self.bare, "show", "--name-only", "--format=", "main")
        self.assertEqual(files.strip(), "")
        self.assertIsNone(self.status(cookie)["unnamedSeconds"])
        # nothing to name now: no second commit
        before = self.remote_subjects()
        status, _, body = self.request(
            "POST", "/api/save-version", {"message": "Again"}, cookie)
        self.assertEqual(status, 200, body)
        self.assertFalse(json.loads(body)["committed"])
        self.assertEqual(self.remote_subjects(), before)

    def test_unchanged_save_is_not_pending(self):
        cookie = self.login()
        self.save_view(cookie)
        self.request("POST", "/api/save-version", {"message": "Start"}, cookie)
        _, _, body = self.request("GET", "/api/views/context", cookie=cookie)
        status, _, _ = self.request(
            "PUT", "/api/views/context", json.loads(body), cookie)
        self.assertEqual(status, 200)
        info = self.status(cookie)
        self.assertFalse(info["pending"])
        self.assertIsNone(info["unnamedSeconds"])

    def test_flush_autosaves_pending_files(self):
        cookie = self.login()
        self.save_view(cookie)
        self.sync.flush()
        self.assertTrue(self.remote_subjects()[0].startswith("Autosave: "))
        shown = _git(self.bare, "show", "--name-only", "--format=", "main")
        self.assertIn("views/context.json", shown)

    def test_immediate_mode_reports_not_deferred(self):
        self.sync.autosave_seconds = 0
        cookie = self.login()
        self.assertTrue(self.remote_subjects()[0].startswith("Create project"))
        self.assertFalse(self.status(cookie)["deferred"])
        status, _, _ = self.request(
            "POST", "/api/save-version", {"message": "x"}, cookie)
        self.assertEqual(status, 409)

    def test_render_blueprint_serves_this_repository(self):
        text = Path(__file__).resolve().parents[1].joinpath(
            "render.yaml").read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]

        def value_of(key):
            idx = lines.index(f"- key: {key}")
            return lines[idx + 1]

        self.assertEqual(value_of("GITHUB_REPO"),
                         "value: PatrykPrezyna/SE_assistant")
        self.assertEqual(value_of("MODEL_PATH"), 'value: "."')
        self.assertEqual(value_of("AUTOSAVE_MINUTES"), 'value: "5"')
        self.assertEqual(value_of("REMIND_MINUTES"), 'value: "5"')
        # the server's own commits to projects/ must not redeploy it
        filt = text.split("buildFilter:", 1)[1].split("envVars:", 1)[0]
        self.assertNotIn("projects", filt)
        old = os.environ.get("AUTOSAVE_MINUTES")
        try:
            os.environ["AUTOSAVE_MINUTES"] = "2.5"
            self.assertEqual(cloud_mod._minutes("AUTOSAVE_MINUTES", 0), 150)
            os.environ["AUTOSAVE_MINUTES"] = "soon"
            self.assertEqual(cloud_mod._minutes("AUTOSAVE_MINUTES", 0), 0)
        finally:
            if old is None:
                os.environ.pop("AUTOSAVE_MINUTES", None)
            else:
                os.environ["AUTOSAVE_MINUTES"] = old


from system_explorer import project_store as store_mod  # noqa: E402


class _FakeHub:
    """GitHub's repository API, backed by local bare repositories. No network."""

    def __init__(self, root, login="patryk"):
        self.root = Path(root)
        self.login_name = login
        self.token = "ghp_TESTTOKEN_should_not_leak"
        self.repos = {}  # name -> bare path
        self.deleted = []
        self.calls = []
        self.fail_create = None  # (status, body) or None
        self.fail_push = False
        self.fail_delete = False

    def transport(self, method, url, payload, token):
        self.calls.append((method, url, payload))
        if token != self.token:
            raise AssertionError("transport saw a different token")
        if method == "GET" and url.rstrip("/").endswith("/user"):
            return 200, {"login": self.login_name, "type": "User"}, {}
        if method == "GET" and "/users/" in url:
            owner = url.rstrip("/").split("/")[-1]
            if owner == "acme":
                return 200, {"login": "acme", "type": "Organization"}, {}
            return 200, {"login": owner, "type": "User"}, {}
        if method == "POST" and (url.endswith("/user/repos") or "/orgs/" in url):
            if self.fail_create:
                return self.fail_create[0], self.fail_create[1], {}
            name = payload["name"]
            if self.fail_push:
                missing = self.root / "not-a-git-remote"
                return 201, {
                    "name": name, "clone_url": str(missing),
                    "default_branch": "main", "private": payload.get("private"),
                }, {}
            bare = self.root / f"{name}.git"
            _git(self.root, "init", "-q", "--bare", "-b", "main", str(bare))
            self.repos[name] = bare
            return 201, {
                "name": name, "clone_url": str(bare),
                "default_branch": "main", "private": payload.get("private"),
            }, {}
        if method == "GET" and "/repos" in url:
            body = [
                {"name": name, "clone_url": str(bare), "default_branch": "main"}
                for name, bare in self.repos.items()
            ]
            return 200, body, {}
        if method == "DELETE" and "/repos/" in url:
            name = url.rstrip("/").split("/")[-1]
            self.deleted.append(name)
            if self.fail_delete:
                return 500, {"message": "no"}, {}
            return 204, {}, {}
        return 404, {"message": "not found " + self.token}, {}

    def seed(self, name, files):
        """A repository that already has `files` on main."""
        bare = self.root / f"{name}.git"
        _git(self.root, "init", "-q", "--bare", "-b", "main", str(bare))
        seed = self.root / f"seed-{name}"
        _git(self.root, "clone", "-q", str(bare), str(seed))
        for rel, text in files.items():
            path = seed / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        _git(seed, "add", "-A")
        _git(seed, "commit", "-q", "-m", "seed " + name)
        _git(seed, "push", "-q", "origin", "HEAD:main")
        self.repos[name] = bare
        return bare


@unittest.skipUnless(shutil.which("git"), "git not found; skipping project repo tests")
class ProjectRepoTests(unittest.TestCase):
    """Spec 0095: a new hosted project is its own Git repository."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.hub = _FakeHub(self.root)
        self.bare = self.root / "code.git"
        _git(self.root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        seed = self.root / "code-seed"
        _git(self.root, "clone", "-q", str(self.bare), str(seed))
        (seed / "CoolSpineSystemContext.sysml").write_text(
            "package CoolSpineSystemContext {}\n", encoding="utf-8")
        _git(seed, "add", "-A")
        _git(seed, "commit", "-q", "-m", "seed code")
        _git(seed, "push", "-q", "origin", "HEAD:main")
        self.work = self.root / "work"
        self.sync = cloud_mod.GitSync(
            str(self.bare), self.work, "main", pull_interval=0, async_push=False)
        self.sync.clone_or_update()
        self.library = projects_mod.ProjectLibrary(self.work)
        self.projects_root = self.root / "project-repos"
        self.server = None

    def tearDown(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        store = getattr(self, "store", None)
        if store is not None:
            for sync in list(store._syncs.values()):
                sync.stop_autosave()
        self.tmp.cleanup()

    def _store(self, **kwargs):
        github = store_mod.GitHubRepos(self.hub.token, self.hub.transport)
        settings = dict(
            owner="patryk", prefix="se-project-", private=True, branch="main",
            autosave_seconds=0, remind_seconds=300, pull_interval=0,
            async_push=False,
        )
        settings.update(kwargs)
        self.store = store_mod.ProjectStore(
            self.library, github, self.projects_root, **settings)
        return self.store

    def _serve(self, store):
        auth = _stub_auth()
        ctx = cloud_mod.CloudContext(self.sync, auth, self.work, store)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.work, self.work / "layout.json", ctx,
                         library=self.library),
        )
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.session = f"{cloud_mod.SESSION_COOKIE}=" + auth.make_session(
            {"login": "alice", "name": "Alice", "id": 42})

    def _cookie_after(self, headers, extra=""):
        jar = self.session
        if extra:
            jar = extra
        for raw in headers.get_all("Set-Cookie") or []:
            pair = _cookie_pair(raw)
            if pair.startswith("sx_project="):
                return jar + "; " + pair
        return jar

    def test_a_403_names_the_permissions_and_hides_the_token(self):
        token = self.hub.token

        def transport(method, url, payload, got):
            self.assertEqual(got, token)
            if method == "POST":
                return 403, {"message": "nope " + token}, {}
            if url.rstrip("/").endswith("/user"):
                return 200, {"login": "patryk"}, {}
            return 200, {"login": "patryk", "type": "User"}, {}

        repos = store_mod.GitHubRepos(token, transport)
        with self.assertRaises(store_mod.GitHubError) as caught:
            repos.create_repo("patryk", "se-project-x", private=True,
                              description="d", kind="user")
        text = str(caught.exception)
        self.assertEqual(caught.exception.status, 403)
        self.assertIn("Administration", text)
        self.assertIn("Contents", text)
        self.assertIn("repo scope", text)
        self.assertNotIn(token, text)

        def transport_422(method, url, payload, got):
            return 422, {"message": "name taken " + token}, {}

        repos = store_mod.GitHubRepos(token, transport_422)
        with self.assertRaises(store_mod.GitHubError) as caught:
            repos.create_repo("patryk", "se-project-x", private=True,
                              description="d", kind="user")
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("[token]", str(caught.exception))
        self.assertNotIn(token, str(caught.exception))

    def test_user_and_org_endpoints_and_a_bad_owner(self):
        repos = store_mod.GitHubRepos(self.hub.token, self.hub.transport)
        self.assertEqual(repos.account_kind("patryk"), "user")
        self.assertEqual(repos.account_kind("Patryk"), "user")
        self.assertEqual(repos.account_kind("acme"), "org")
        store = self._store(owner="Patryk")
        store._ready()
        self.assertEqual(store.owner, "patryk")
        self.assertEqual(store._kind, "user")
        with self.assertRaises(store_mod.GitHubError) as caught:
            repos.account_kind("someone-else")
        self.assertIn("not an organization", str(caught.exception))
        self.assertNotIn(self.hub.token, str(caught.exception))
        repos.create_repo("patryk", "se-project-a", private=True,
                          description="one", kind="user")
        repos.create_repo("acme", "se-project-b", private=False,
                          description="two", kind="org")
        posts = [url for method, url, _payload in self.hub.calls if method == "POST"]
        self.assertTrue(any(url.endswith("/user/repos") for url in posts), posts)
        self.assertTrue(any("/orgs/acme/repos" in url for url in posts), posts)
        created = [payload for method, _url, payload in self.hub.calls
                   if method == "POST"]
        self.assertEqual(created[0]["private"], True)
        self.assertEqual(created[1]["private"], False)
        self.assertEqual(created[0]["auto_init"], False)

        def page(method, url, payload, token):
            if "page=2" in url:
                return 200, [{"name": "b"}], {}
            return 200, [{"name": "a"}], {
                "Link": '<https://api.github.com/user/repos?page=2>; rel="next"',
            }

        listed = store_mod.GitHubRepos("t", page).list_repos("patryk", "user")
        self.assertEqual([item["name"] for item in listed], ["a", "b"])

    def test_startup_clones_prefix_matches_only(self):
        kept = "p20260101120000-ab12"
        self.hub.seed("se-project-kept", {
            "README.md": "# Kept\n",
            "src/app.py": "print('left alone')\n",
            "model/project.json": json.dumps({
                "id": kept, "name": "Kept", "kind": "empty",
            }) + "\n",
            "model/NewProject.sysml": "package NewProject {}\n",
        })
        self.hub.seed("se-project-notes-only", {"README.md": "not a project\n"})
        self.hub.seed("notes", {"readme.md": "nope\n"})
        legacy_id = "p20260101120000-cccc"
        self.hub.seed("se-project-legacy", {
            "model/project.json": json.dumps({
                "id": legacy_id, "name": "Remote copy", "kind": "empty",
            }) + "\n",
            "model/NewProject.sysml": "package NewProject {}\n",
        })
        legacy = self.library.projects_dir / legacy_id
        legacy.mkdir(parents=True)
        (legacy / "project.json").write_text(json.dumps({
            "id": legacy_id, "name": "Local copy", "kind": "empty",
        }) + "\n", encoding="utf-8")
        (legacy / "NewProject.sysml").write_text(
            "package NewProject {}\n", encoding="utf-8")
        count = self._store().adopt()
        self.assertEqual(count, 1)
        listed = {item["id"]: item["name"] for item in self.library.list_projects()
                  if item["id"] != "repository"}
        self.assertEqual(listed[kept], "Kept")
        self.assertNotIn("notes-only", "".join(listed))
        self.assertEqual(listed[legacy_id], "Local copy")
        self.assertNotIn(legacy_id, self.store._syncs)
        kept_src = (self.projects_root / "se-project-kept" / "src" / "app.py")
        self.assertEqual(kept_src.read_text(encoding="utf-8"), "print('left alone')\n")
        # a second boot pulls the same clone instead of failing
        self.assertEqual(self.store.adopt(), 1)

    def test_a_failed_push_removes_the_new_repository(self):
        self.hub.fail_push = True
        store = self._store()
        with self.assertRaises(store_mod.GitHubError) as caught:
            store.create_project(name="Ward Cooling", user={"login": "alice",
                                                           "name": "Alice", "id": 42})
        self.assertNotIn(self.hub.token, str(caught.exception))
        self.assertEqual(len(self.hub.deleted), 1)
        self.assertEqual(self.hub.deleted[0], "se-project-ward-cooling")
        self.assertFalse(self.projects_root.exists() and any(self.projects_root.iterdir()))
        self.assertEqual(
            [item["id"] for item in self.library.list_projects()
             if item["id"] != "repository"],
            [],
        )

    def test_new_project_commits_to_its_repo_not_the_code_repo(self):
        store = self._store()
        self._serve(store)
        status, headers, body = _http(
            self.port, "POST", "/api/projects", {"name": "Ward Cooling"},
            self.session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        self.assertEqual(created["name"], "Ward Cooling")
        code_log = _git(self.bare, "log", "--format=%s", "main")
        self.assertEqual(code_log.strip(), "seed code")
        repo_name = "se-project-ward-cooling"
        self.assertIn(repo_name, self.hub.repos)
        self.assertNotIn("se-project-" + created["id"], self.hub.repos)
        project_log = _git(self.hub.repos[repo_name], "log", "--format=%s", "main")
        self.assertIn("Create project 'Ward Cooling'", project_log)
        meta = json.loads(_git(
            self.hub.repos[repo_name], "show", "main:model/project.json"))
        self.assertEqual(meta["id"], created["id"])
        self.assertEqual(meta["git"]["owner"], "patryk")
        self.assertEqual(meta["git"]["name"], repo_name)
        self.assertEqual(meta["git"]["dir"], "model")
        text = _git(self.hub.repos[repo_name], "show", "main:model/Project.sysml")
        self.assertIn("part def WardCooling", text)
        readme = _git(self.hub.repos[repo_name], "show", "main:README.md")
        self.assertIn("System Explorer", readme)
        self.assertIn("`model/`", readme)
        author = _git(self.hub.repos[repo_name], "log", "--format=%an", "main")
        self.assertIn("Alice", author.splitlines()[0])
        # a blank name never calls GitHub
        before = len(self.hub.calls)
        status, _, _ = _http(
            self.port, "POST", "/api/projects", {"name": "  "}, self.session)
        self.assertEqual(status, 400)
        self.assertEqual(len(self.hub.calls), before)

    def test_baseline_and_named_save_push_the_project_repo(self):
        store = self._store(autosave_seconds=3600)
        self._serve(store)
        status, headers, body = _http(
            self.port, "POST", "/api/projects", {"name": "Ward Cooling"},
            self.session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        cookie = self._cookie_after(headers)
        repo = self.hub.repos["se-project-ward-cooling"]
        status, _, body = _http(
            self.port, "POST", "/api/views", {"name": "Power"}, cookie)
        self.assertEqual(status, 200, body)
        self.assertNotIn("Create view", _git(repo, "log", "--format=%s", "main"))
        status, _, body = _http(
            self.port, "POST", "/api/overview",
            {"op": "baseline", "name": "First"}, cookie)
        self.assertEqual(status, 200, body)
        log = _git(repo, "log", "--format=%s", "main")
        self.assertIn("Set baseline First", log)
        self.assertNotIn("Create view", _git(self.bare, "log", "--format=%s", "main"))
        self.assertNotIn("Set baseline", _git(self.bare, "log", "--format=%s", "main"))
        status, _, body = _http(
            self.port, "POST", "/api/save-version",
            {"message": "Named the rest"}, cookie)
        # the baseline already committed the pending view, so this names
        # an empty commit when the scope still has an autosave mark, or
        # reports that nothing is waiting. Either way it must not touch
        # the code repository.
        self.assertIn(status, (200, 409), body)
        self.assertEqual(
            _git(self.bare, "log", "--format=%s", "main").strip(), "seed code")

    def test_a_legacy_project_still_commits_to_the_code_repo(self):
        info = self.library.create_empty(name="Already Here")
        self.sync.commit_and_push(
            info["files"], f"Create project '{info['name']}'",
            {"login": "alice", "name": "Alice", "id": 42}, push_now=True)
        store = self._store()
        self._serve(store)
        status, headers, body = _http(
            self.port, "POST", "/api/projects/open", {"id": info["id"]},
            self.session)
        self.assertEqual(status, 200, body)
        cookie = self._cookie_after(headers)
        status, _, body = _http(
            self.port, "POST", "/api/views", {"name": "Legacy"}, cookie)
        self.assertEqual(status, 200, body)
        code_log = _git(self.bare, "log", "--format=%s", "main")
        self.assertIn("Create view 'Legacy'", code_log)
        self.assertEqual(self.hub.repos, {})

    def test_create_permission_error_is_shown_as_json(self):
        self.hub.fail_create = (403, {"message": "forbidden " + self.hub.token})
        store = self._store()
        self._serve(store)
        status, _, body = _http(
            self.port, "POST", "/api/projects", {"name": "Ward Cooling"},
            self.session)
        self.assertEqual(status, 403, body)
        payload = json.loads(body)
        self.assertIn("Administration", payload["error"])
        self.assertIn("Contents", payload["error"])
        self.assertNotIn(self.hub.token, body)
        self.assertNotIn(self.hub.token, payload["error"])
        self.assertEqual(
            _git(self.bare, "log", "--format=%s", "main").strip(), "seed code")
        listed = [item["id"] for item in self.library.list_projects()
                  if item["id"] != "repository"]
        self.assertEqual(listed, [])

    def test_a_project_file_is_served_until_the_project_is_locked(self):
        store = self._store()
        self._serve(store)
        status, headers, body = _http(
            self.port, "POST", "/api/projects", {"name": "Ward Cooling"},
            self.session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        status, headers, _ = _http(
            self.port, "POST", "/api/projects/open", {"id": created["id"]},
            self.session)
        self.assertEqual(status, 200)
        cookie = self._cookie_after(headers)
        status, _, body = _http(
            self.port, "GET", "/api/doc?path=" + urllib.parse.quote("Project.sysml"),
            cookie=cookie)
        self.assertEqual(status, 200, body)
        self.assertIn("package Project {", body)
        for blocked in ("../README.md", "../.git/config", "../src/app.py"):
            status, _, blocked_body = _http(
                self.port, "GET",
                "/api/doc?path=" + urllib.parse.quote(blocked),
                cookie=cookie)
            self.assertEqual(status, 404, blocked)
            self.assertNotIn("System Explorer", blocked_body)
        env = "PROJECT_PASSWORD_" + created["id"].upper().replace("-", "_")
        os.environ[env] = "secret"
        try:
            status, _, locked_body = _http(
                self.port, "GET",                 "/api/doc?path=" + urllib.parse.quote(
                    "Project.sysml"),
                cookie=cookie)
            self.assertEqual(status, 403)
            self.assertNotIn("package Project {", locked_body)
        finally:
            os.environ.pop(env, None)

    def test_copying_an_example_is_its_own_repository(self):
        store = self._store()
        info = store.copy_example(owner="alice", example_id="example",
                                  user={"login": "alice", "name": "Alice", "id": 42})
        repo_name = info["git"]["name"]
        self.assertEqual(repo_name, "se-project-insulin-pump-example")
        log = _git(self.hub.repos[repo_name], "log", "--format=%s", "main")
        self.assertIn("Copy ", log)
        self.assertEqual(
            _git(self.bare, "log", "--format=%s", "main").strip(), "seed code")
        self.assertFalse((self.work / "projects" / info["id"]).exists())

    def test_a_second_project_with_the_same_name_gets_a_suffix(self):
        store = self._store()
        first = store.create_project(name="Electric Bike", user={
            "login": "alice", "name": "Alice", "id": 42})
        second = store.create_project(name="Electric bike", user={
            "login": "alice", "name": "Alice", "id": 42})
        self.assertEqual(first["git"]["name"], "se-project-electric-bike")
        self.assertEqual(second["git"]["name"], "se-project-electric-bike-2")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["name"], "Electric Bike")
        self.assertEqual(second["name"], "Electric bike")

    def test_renaming_keeps_the_repository_and_the_id(self):
        store = self._store()
        self._serve(store)
        status, headers, body = _http(
            self.port, "POST", "/api/projects", {"name": "Electric Bike"},
            self.session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        cookie = self._cookie_after(headers)
        status, _, body = _http(
            self.port, "POST", "/api/projects/rename",
            {"name": "Cargo Bike"}, cookie)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["id"], created["id"])
        self.assertEqual(json.loads(body)["name"], "Cargo Bike")
        repo = self.hub.repos["se-project-electric-bike"]
        meta = json.loads(_git(repo, "show", "main:model/project.json"))
        self.assertEqual(meta["id"], created["id"])
        self.assertEqual(meta["name"], "Cargo Bike")
        self.assertEqual(meta["git"]["name"], "se-project-electric-bike")
        self.assertNotIn("se-project-cargo-bike", self.hub.repos)

    def test_a_save_leaves_files_outside_the_model_folder(self):
        store = self._store()
        info = store.create_project(name="Electric Bike", user={
            "login": "alice", "name": "Alice", "id": 42})
        repo_name = info["git"]["name"]
        bare = self.hub.repos[repo_name]
        side = self.root / "side"
        _git(self.root, "clone", "-q", str(bare), str(side))
        (side / "src").mkdir()
        (side / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
        _git(side, "add", "src/app.py")
        _git(side, "commit", "-q", "-m", "software")
        _git(side, "push", "-q", "origin", "HEAD:main")
        clone = self.projects_root / repo_name
        (clone / "src").mkdir()
        (clone / "src" / "notes.py").write_text("leave me\n", encoding="utf-8")
        readme = clone / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8") + "\nEdited.\n",
                          encoding="utf-8")
        model = clone / "model" / "Project.sysml"
        model.write_text(model.read_text(encoding="utf-8") + "\n// edited\n",
                         encoding="utf-8")
        sync = store.sync_for(info["id"])
        sync.commit_and_push([model], "Edit the model", {
            "login": "alice", "name": "Alice", "id": 42}, push_now=True)
        committed = _git(bare, "log", "-1", "--name-only", "--pretty=format:")
        self.assertEqual(
            [line for line in committed.splitlines() if line.strip()],
            ["model/Project.sysml"],
        )
        self.assertIn("print(1)", _git(bare, "show", "main:src/app.py"))
        self.assertIn("// edited", _git(bare, "show", "main:model/Project.sysml"))
        self.assertIn("software", _git(bare, "log", "--format=%s", "main"))
        with self.assertRaises(subprocess.CalledProcessError):
            _git(bare, "show", "main:src/notes.py")
        self.assertIn("Edited.", readme.read_text(encoding="utf-8"))
        self.assertNotIn("Edited.", _git(bare, "show", "main:README.md"))

    def test_the_page_shows_the_create_error(self):
        src = Path(__file__).resolve().parents[1].joinpath(
            "src", "system_explorer", "viewer.html").read_text(encoding="utf-8")
        start = src.index("async function createProject")
        chunk = src[start:src.index("async function followDeepLink")]
        self.assertIn("data.error", chunk)
        self.assertIn("showLinkNotice", chunk)

    def test_render_blueprint_sets_project_repository_vars(self):
        text = Path(__file__).resolve().parents[1].joinpath(
            "render.yaml").read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]

        def value_of(key):
            idx = lines.index(f"- key: {key}")
            return lines[idx + 1]

        self.assertEqual(value_of("PROJECTS_STORAGE"), "value: github")
        self.assertEqual(value_of("PROJECTS_REPO_PREFIX"), "value: se-project-")
        self.assertEqual(value_of("PROJECTS_REPO_PRIVATE"), 'value: "true"')
        self.assertEqual(value_of("PROJECTS_REPO_OWNER"), "sync: false")

    def test_legacy_storage_and_a_bad_prefix_are_refused_up_front(self):
        saved = {name: os.environ.get(name) for name in (
            "PROJECTS_STORAGE", "PROJECTS_REPO_PREFIX", "PROJECTS_WORK_DIR")}
        try:
            os.environ["PROJECTS_STORAGE"] = "legacy"
            self.assertIsNone(store_mod.open_store(
                self.library, self.hub.token, self.work))
            os.environ["PROJECTS_STORAGE"] = "github"
            os.environ["PROJECTS_REPO_PREFIX"] = "has space"
            with self.assertRaises(ValueError):
                store_mod.open_store(self.library, self.hub.token, self.work)
            os.environ["PROJECTS_REPO_PREFIX"] = "se-project-"
            os.environ["PROJECTS_WORK_DIR"] = str(self.work / "inside")
            with self.assertRaises(ValueError):
                store_mod.open_store(self.library, self.hub.token, self.work)
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


class ProjectCliTests(unittest.TestCase):
    def _serve(self, folder, *extra):
        import socket
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC)
        proc = subprocess.Popen(
            [sys.executable, "-m", "system_explorer", str(folder),
             "--no-open", "--port", str(port), *extra],
            cwd=str(SRC), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        deadline = time.time() + 20
        last = None
        while time.time() < deadline:
            if proc.poll() is not None:
                self.fail(proc.stdout.read())
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/projects", timeout=1
                ) as response:
                    return proc, port, response.read().decode("utf-8")
            except Exception as exc:
                last = exc
                time.sleep(0.1)
        proc.kill()
        self.fail(f"server did not start: {last}")

    def _stop(self, proc):
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

    def test_workspace_start_creates_no_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sentinel = root / "CoolSpineSystemContext.sysml"
            sentinel.write_text(SPINE_SENTINEL, encoding="utf-8")
            before = sentinel.read_bytes()
            proc, port, body = self._serve(root, "--workspace")
            try:
                listed = json.loads(body)
                self.assertIsNone(listed["current"]["id"])
                self.assertTrue(listed["canCreate"])
                self.assertEqual(listed["projects"], [])
                self.assertFalse((root / "projects").exists())
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/api/model", timeout=5)
                self.assertEqual(ctx.exception.code, 409)
                self.assertEqual(sentinel.read_bytes(), before)
            finally:
                self._stop(proc)

    def test_empty_folder_is_a_workspace_with_no_project_yet(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, _port, body = self._serve(Path(tmp))
            try:
                listed = json.loads(body)
                self.assertIsNone(listed["current"]["id"])
                self.assertTrue(listed["canCreate"])
                self.assertEqual(listed["projects"], [])
                self.assertEqual(os.listdir(tmp), [])
            finally:
                self._stop(proc)

    def test_workspace_start_opens_the_newest_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            older = library.create_empty(name="Older")
            meta_path = older["dir"] / "project.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["created"] = "2020-01-01T00:00:00Z"
            meta_path.write_text(json.dumps(meta), encoding="utf-8")
            newer = library.create_empty(name="Newer")
            for _ in range(2):  # a second start changes nothing
                proc, port, body = self._serve(root)
                try:
                    listed = json.loads(body)
                    self.assertEqual(listed["current"]["id"], newer["id"])
                    self.assertEqual(listed["current"]["name"], "Newer")
                    model = json.loads(urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/api/model", timeout=5
                    ).read().decode("utf-8"))
                    self.assertIn("Project", model["package"])
                finally:
                    self._stop(proc)
                self.assertEqual(
                    sorted(p.name for p in (root / "projects").iterdir()),
                    sorted([older["id"], newer["id"]]))


class DeepLinkReturnTests(unittest.TestCase):
    def test_keeps_project_and_view_only(self):
        from system_explorer.app import explorer_return_path
        self.assertEqual(
            explorer_return_path("/?view=beta&project=model&e=nope"),
            "/?project=model&view=beta",
        )
        self.assertEqual(
            explorer_return_path("/?view=context"),
            "/?view=context",
        )

    def test_rejects_off_site_and_other_paths(self):
        from system_explorer.app import explorer_return_path
        self.assertEqual(explorer_return_path("https://evil.example/"), "/")
        self.assertEqual(explorer_return_path("//evil.example"), "/")
        self.assertEqual(explorer_return_path("/api/model?project=repository"), "/")
        self.assertEqual(explorer_return_path("/?project=../x"), "/")
        self.assertEqual(explorer_return_path("/?project="), "/")
        self.assertEqual(explorer_return_path("/"), "/")
        self.assertEqual(explorer_return_path(None), "/")


class DeepLinkSourceTests(unittest.TestCase):
    def test_page_ships_copy_link_and_history_updates(self):
        src = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn('id="copyLinkBtn"', src)
        self.assertIn(">Copy link<", src)
        self.assertNotIn('id="copyLinkBtn" class="expert-only"', src)
        self.assertNotIn('id="copyLinkBtn" class="edit-only"', src)
        self.assertIn('id="linkNotice"', src)
        self.assertIn("function copyDeepLink()", src)
        self.assertIn("window.history.pushState", src)
        self.assertIn("window.history.replaceState", src)
        self.assertIn("That project is not available.", src)
        self.assertIn("That view is not in this project.", src)
        body = src.split("function leaveProject()", 1)[1].split("\nfunction ", 1)[0]
        self.assertNotIn("location.reload", body)
        self.assertIn("return init()", body)


class ChatPersistenceTests(unittest.TestCase):
    def test_sanitize_keeps_the_last_40_and_drops_extra_fields(self):
        from assistant.server import MAX_MESSAGES, sanitize_messages

        raw = []
        for i in range(MAX_MESSAGES + 10):
            role = "assistant" if i % 2 else "user"
            raw.append({
                "role": role,
                "content": f"m{i}",
                "api_key": "sk-secret",
            })
        # The request always ends with the new user turn.
        raw.append({"role": "user", "content": "last", "api_key": "sk-secret"})
        clean = sanitize_messages(raw)
        self.assertEqual(len(clean), MAX_MESSAGES)
        self.assertEqual(clean[-1], {"role": "user", "content": "last"})
        self.assertEqual(set(clean[0]), {"role", "content"})
        self.assertNotIn("sk-secret", json.dumps(clean))
        self.assertEqual(clean[0]["content"], f"m{len(raw) - MAX_MESSAGES}")


class PersistenceSourceTests(unittest.TestCase):
    def test_chat_is_stored_in_local_storage(self):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        html = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn('id="assistantNewChat"', html)
        self.assertIn(">New conversation<", html)
        self.assertIn('localStorage.setItem', js)
        self.assertIn('"sx-chat:"', js)
        self.assertIn("assistantSetProject", js)
        self.assertIn("function newConversation()", js)
        self.assertNotIn("ASSISTANT_API_KEY", js)
        self.assertNotIn("api_key", js)

    def test_viewer_flushes_a_pending_save_on_leave(self):
        src = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn(">All changes saved<", src)
        self.assertIn("function flushPendingSave", src)
        self.assertIn("function scheduleAutosave", src)
        self.assertIn('addEventListener("pagehide"', src)
        self.assertIn('addEventListener("visibilitychange"', src)
        self.assertIn("keepalive", src)
        self.assertIn('addEventListener("beforeunload"', src)
        self.assertIn("evt.returnValue", src)
        self.assertIn("function saveBeforeLeave()", src)
        self.assertIn("const VIEWPORT_MIN_MS = 30000", src)
        self.assertIn('"sx-camera:"', src)
        self.assertNotIn("(dragged || panned)", src)


@unittest.skipUnless(shutil.which("git"), "git not found; skipping git flush tests")
class GitSyncFlushTests(unittest.TestCase):
    def _pair(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        bare = root / "remote.git"
        work = root / "work"
        _git(root, "init", "-q", "--bare", "-b", "main", str(bare))
        _git(root, "init", "-q", "-b", "main", str(work))
        (work / "a.txt").write_text("a\n", encoding="utf-8")
        _git(work, "add", "a.txt")
        _git(work, "commit", "-q", "-m", "seed")
        _git(work, "remote", "add", "origin", str(bare))
        _git(work, "push", "-q", "origin", "HEAD:main")
        sync = cloud_mod.GitSync(str(bare), work, "main", async_push=True)
        sync.push_delay = 30
        return bare, work, sync

    def test_no_git_command_runs_outside_a_removed_checkout(self):
        # A push timer that fires after a test removed its checkout once
        # ran git in the process's working directory: the developer's
        # own clone, where it staged files.
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp) / "removed-checkout"
        sync = cloud_mod.GitSync("unused", gone, "main", async_push=False)
        with patch.object(cloud_mod.subprocess, "run") as run:
            sync.pull(force=True)
            with self.assertRaises(RuntimeError):
                sync.push()
            with self.assertRaises(RuntimeError):
                sync.commit_and_push([gone / "a.txt"], "Add", None)
        run.assert_not_called()

    def test_flush_pushes_a_commit_still_waiting_on_the_timer(self):
        bare, work, sync = self._pair()
        (work / "note.txt").write_text("hello\n", encoding="utf-8")
        sync.commit_and_push(
            [work / "note.txt"], "Add note",
            {"login": "ada", "name": "Ada", "id": 7},
        )
        self.assertNotIn("Add note", _git(bare, "log", "--format=%s", "main"))
        self.assertIn("Add note", _git(work, "log", "--format=%s", "main"))
        sync.flush()
        remote = _git(bare, "log", "--format=%s", "main")
        self.assertIn("Add note", remote)
        sync.flush()
        self.assertEqual(remote, _git(bare, "log", "--format=%s", "main"))

    def test_the_timer_still_pushes(self):
        bare, work, sync = self._pair()
        sync.push_delay = 0.05
        (work / "note.txt").write_text("later\n", encoding="utf-8")
        sync.commit_and_push([work / "note.txt"], "Later", None)
        deadline = time.time() + 3
        remote = ""
        while time.time() < deadline:
            remote = _git(bare, "log", "--format=%s", "main")
            if "Later" in remote:
                break
            time.sleep(0.05)
        self.assertIn("Later", remote)
        sync.flush()

    def test_serve_until_stopped_flushes(self):
        from http.server import BaseHTTPRequestHandler

        class Quiet(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

        flushed = []

        class Sync:
            def flush(self, timeout=30):
                flushed.append(timeout)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)

        def stop():
            time.sleep(0.2)
            server.shutdown()

        threading.Thread(target=stop, daemon=True).start()
        cloud_mod.serve_until_stopped(server, Sync())
        server.server_close()
        self.assertEqual(flushed, [30])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ViewportCoalesceTests(unittest.TestCase):
    def test_a_burst_of_camera_moves_schedules_one_write(self):
        src = viewer_js("const VIEWPORT_MIN_MS", "function flash")
        setup = """
let delays = [];
const realSetTimeout = window.setTimeout;
window.setTimeout = (fn, ms) => {
  delays.push(ms);
  return realSetTimeout(fn, 60000);
};
let view = {tx: 0, ty: 0, s: 1};
let activeViewId = "context";
let activeView = {};
let currentProject = {readOnly: false};
let currentProjectId = "pump";
let dirty = false;
let saveCalls = 0;
function applyView() {}
function save() { saveCalls += 1; return Promise.resolve(); }
""" + src + """
rememberCamera();
view.tx = 10;
rememberCamera();
view.s = 2;
rememberCamera();
const burstDelays = delays.slice();
const stashed = localStorage.getItem("sx-camera:pump:context");
lastViewportWrite = Date.now();
viewportTimer = null;
rememberCamera();
const laterDelay = delays[delays.length - 1];
const beforeReadOnly = delays.length;
currentProject.readOnly = true;
localStorage.removeItem("sx-camera:pump:context");
view.tx = 99;
rememberCamera();
const readOnlyKey = localStorage.getItem("sx-camera:pump:context");
localStorage.removeItem("sx-camera:pump:context");
const extraTimers = delays.length - beforeReadOnly;
"""
        out = run_js(setup, """({
          burst: burstDelays, saveCalls, stashed, dirty, laterDelay,
          extraTimers, readOnlyKey
        })""")
        self.assertEqual(out["burst"], [1500])
        self.assertEqual(out["saveCalls"], 0)
        self.assertFalse(out["dirty"])
        cam = json.loads(out["stashed"])
        self.assertEqual(cam, {"tx": 10, "ty": 0, "s": 2})
        # The wait is 30 s minus the time since the last write. The page
        # reads the clock twice, so a tick between the reads gives 29999.
        self.assertGreater(out["laterDelay"], 29000)
        self.assertLessEqual(out["laterDelay"], 30000)
        self.assertEqual(out["extraTimers"], 0)
        self.assertIsNone(out["readOnlyKey"])

    def test_context_camera_is_read_as_pan_and_zoom(self):
        src = viewer_js("function cameraFields", "async function saveIfDirty")
        setup = """
let view = {tx: 0, ty: 0, s: 1};
let activeView = {view: {x: 24, y: 24, k: 1}};
let applied = null;
let fitted = false;
function applyView() { applied = {tx: view.tx, ty: view.ty, s: view.s}; }
function fitView() { fitted = true; }
""" + src + """
restoreViewTransform();
const fromContext = {applied, fitted, view: {tx: view.tx, ty: view.ty, s: view.s}};
fitted = false;
activeView = {view: {tx: 8, ty: 9, s: 1.5, x: 1, y: 2, k: 9}};
restoreViewTransform();
const prefersViewer = {tx: view.tx, ty: view.ty, s: view.s};
activeView = {view: null};
restoreViewTransform();
const fellBack = fitted;
"""
        out = run_js(setup, """({
          fromContext, prefersViewer, fellBack
        })""")
        self.assertEqual(out["fromContext"]["applied"], {"tx": 24, "ty": 24, "s": 1})
        self.assertFalse(out["fromContext"]["fitted"])
        self.assertEqual(out["prefersViewer"], {"tx": 8, "ty": 9, "s": 1.5})
        self.assertTrue(out["fellBack"])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ChatPersistenceDomTests(unittest.TestCase):
    def test_transcript_is_per_project_and_can_be_cleared(self):
        script = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        stored = json.dumps({
            "version": 1,
            "messages": [
                {"role": "assistant", "content": "Hello from the server"},
                {"role": "user", "content": "Add a pump"},
                {"role": "assistant", "content": "What does it do?"},
                {"role": "note", "content": "Added a new element to the model."},
            ],
        })
        setup = """
function el(tag, id) {
  const n = document.createElement(tag);
  if (id) n.id = id;
  document.body.appendChild(n);
  return n;
}
el("button", "assistantToggle");
el("div", "assistantPanel");
el("div", "assistantMessages");
el("textarea", "assistantInputText");
el("button", "assistantSend");
el("button", "assistantClose");
el("button", "assistantNewChat");
window.confirm = () => true;
window.__sent = null;
localStorage.setItem("sx-chat:ada:pump", %s);
window.fetch = (url, opts) => {
  if (String(url).indexOf("/api/session") >= 0) {
    return Promise.resolve({
      ok: true, status: 200,
      json: async () => ({
        messages: [{role: "assistant", content: "Hello from the server"}],
        configured: true, user: "ada", configMessage: "",
      }),
      text: async () => "",
    });
  }
  window.__sent = opts && opts.body;
  return Promise.resolve({
    ok: true, status: 200,
    text: async () => JSON.stringify({
      messages: [
        {role: "user", content: "Hi", api_key: "sk-secret"},
        {role: "assistant", content: "Reply", api_key: "sk-secret"},
      ],
      notes: ["Added a new element to the model."],
      error: "",
    }),
  });
};
%s
assistantSetProject("pump");
(async () => {
  for (let i = 0; i < 8; i++) await Promise.resolve();
  const shown = document.getElementById("assistantMessages").textContent;
  assistantSetProject("other");
  const other = document.getElementById("assistantMessages").textContent;
  assistantSetProject("pump");
  const back = document.getElementById("assistantMessages").textContent;
  document.getElementById("assistantInputText").value = "Hi";
  document.getElementById("assistantSend").click();
  for (let i = 0; i < 8; i++) await Promise.resolve();
  const storedNow = localStorage.getItem("sx-chat:ada:pump");
  document.getElementById("assistantNewChat").click();
  const cleared = document.getElementById("assistantMessages").textContent;
  const clearedKey = localStorage.getItem("sx-chat:ada:pump");
  localStorage.removeItem("sx-chat:ada:pump");
  localStorage.removeItem("sx-chat:ada:other");
  document.getElementById("out").textContent = JSON.stringify({
    shown, other, back, cleared, clearedKey, storedNow,
    sent: window.__sent,
  });
})();
""" % (json.dumps(stored), script)
        result = run_js(setup, "null")
        self.assertIn("Add a pump", result["shown"])
        self.assertIn("Added a new element to the model.", result["shown"])
        self.assertNotIn("Add a pump", result["other"])
        self.assertIn("Hello from the server", result["other"])
        self.assertIn("Add a pump", result["back"])
        sent = json.loads(result["sent"])
        texts = [m["content"] for m in sent["messages"]]
        self.assertLessEqual(len(sent["messages"]), 40)
        self.assertIn(
            "What does it do?\n(Added a new element to the model.)", texts)
        self.assertTrue(all(set(m) == {"role", "content"} for m in sent["messages"]))
        self.assertNotIn("sk-secret", json.dumps(sent))
        self.assertNotIn("api_key", result["storedNow"])
        self.assertNotIn("sk-secret", result["storedNow"])
        self.assertIn("Reply", result["storedNow"])
        self.assertIsNone(result["clearedKey"])
        self.assertNotIn("Add a pump", result["cleared"])
        self.assertIn("Hello from the server", result["cleared"])


class ChatSyncButtonTests(unittest.TestCase):
    """Spec 0089: the button above Send writes the conversation into the
    diagram on screen."""

    def test_button_sits_above_send_and_the_viewer_keeps_the_view(self):
        html = (SRC / "system_explorer" / "viewer.html").read_text(encoding="utf-8")
        actions = html.split('<div id="assistantActions">')[1].split("</div>")[0]
        self.assertLess(actions.index('id="assistantSync"'),
                        actions.index('id="assistantSend"'))
        self.assertIn("async function showSyncedConversation(focusView, keepId)", html)
        self.assertIn("function currentCanvasView()", html)
        self.assertIn("async function saveCanvasBeforeSync()", html)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ChatSyncButtonDomTests(unittest.TestCase):
    """Spec 0089: the panel's side of the Write-to-diagram button."""

    def test_sync_sends_the_request_and_shows_the_view_on_screen(self):
        script = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        stored = json.dumps({
            "version": 1,
            "messages": [
                {"role": "assistant", "content": "Hello"},
                {"role": "user", "content": "Add a teacher as a stakeholder"},
                {"role": "assistant", "content": "Shall I add Teacher?"},
            ],
        })
        setup = """
function el(tag, id) {
  const n = document.createElement(tag);
  if (id) n.id = id;
  document.body.appendChild(n);
  return n;
}
el("button", "assistantToggle");
el("div", "assistantPanel");
el("div", "assistantMessages");
el("textarea", "assistantInputText");
el("button", "assistantSync");
el("button", "assistantSend");
el("button", "assistantClose");
el("button", "assistantNewChat");
window.__calls = [];
localStorage.setItem("sx-chat::pump", %s);
window.currentCanvasView = () => ({id: "traceability", name: "Traceability"});
window.saveCanvasBeforeSync = async () => { window.__calls.push("saved"); };
window.showSyncedConversation = async (focus, keep) => {
  window.__calls.push(["shown", focus, keep]);
};
window.refreshAfterAssistantEdit = async () => { window.__calls.push("refresh"); };
window.fetch = (url, opts) => {
  if (String(url).indexOf("/api/session") >= 0) {
    return Promise.resolve({
      ok: true, status: 200,
      json: async () => ({
        messages: [{role: "assistant", content: "Hello"}],
        configured: true, user: "", configMessage: "",
      }),
      text: async () => "",
    });
  }
  window.__calls.push("sent");
  window.__sent = opts && opts.body;
  const sent = JSON.parse(opts.body).messages;
  return Promise.resolve({
    ok: true, status: 200,
    text: async () => JSON.stringify({
      messages: sent.concat([{role: "assistant", content: "Written."}]),
      notes: [], view: "", error: "",
    }),
  });
};
%s
(async () => {
  for (let i = 0; i < 8; i++) await Promise.resolve();
  const sync = document.getElementById("assistantSync");
  assistantSetProject("empty");
  for (let i = 0; i < 4; i++) await Promise.resolve();
  const disabledWithoutTalk = sync.disabled;
  assistantSetProject("pump");
  for (let i = 0; i < 4; i++) await Promise.resolve();
  const enabledAfterTalk = !sync.disabled;
  document.getElementById("assistantInputText").value = "a draft";
  sync.click();
  for (let i = 0; i < 20; i++) await Promise.resolve();
  await new Promise(r => setTimeout(r, 50));
  localStorage.removeItem("sx-chat::pump");
  localStorage.removeItem("sx-chat::empty");
  document.getElementById("out").textContent = JSON.stringify({
    disabledWithoutTalk, enabledAfterTalk, calls: window.__calls,
    sent: window.__sent,
    draft: document.getElementById("assistantInputText").value,
  });
})();
""" % (json.dumps(stored), script)
        result = run_js(setup, "null")
        self.assertTrue(result["disabledWithoutTalk"])
        self.assertTrue(result["enabledAfterTalk"])
        # saved first, then the request, then the view on screen is shown
        self.assertEqual(result["calls"],
                         ["saved", "sent", ["shown", "", "traceability"]])
        last = json.loads(result["sent"])["messages"][-1]
        self.assertEqual(last["role"], "user")
        self.assertIn("Write the current state of this conversation into the model",
                      last["content"])
        self.assertIn('"Traceability" diagram', last["content"])
        self.assertEqual(result["draft"], "a draft")


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ChatFromTheOverviewDomTests(unittest.TestCase):
    """Spec 0059: an Overview row sends its sentence to the chat; the free
    chat only opens the panel."""

    def test_say_sends_or_waits_in_the_input_and_focus_opens(self):
        script = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        setup = """
function el(tag, id) {
  const n = document.createElement(tag);
  if (id) n.id = id;
  document.body.appendChild(n);
  return n;
}
el("button", "assistantToggle");
el("div", "assistantPanel");
el("div", "assistantMessages");
el("textarea", "assistantInputText");
el("button", "assistantSend");
el("button", "assistantClose");
el("button", "assistantNewChat");
window.__sent = [];
window.fetch = (url, opts) => {
  if (String(url).indexOf("/api/session") >= 0) {
    return Promise.resolve({
      ok: true, status: 200,
      json: async () => ({
        messages: [{role: "assistant", content: "Hello"}],
        configured: true, user: "ada", configMessage: "",
      }),
    });
  }
  window.__sent.push(JSON.parse(opts.body));
  return new Promise(() => {});  // the reply never comes: still loading
};
%s
assistantSetProject("say-test");
(async () => {
  for (let i = 0; i < 8; i++) await Promise.resolve();
  document.body.classList.remove("assistant-open");
  assistantFocus();
  const opened = document.body.classList.contains("assistant-open");
  const sentAfterFocus = window.__sent.length;
  assistantSay("Let's start Define system requirements.");
  const first = window.__sent.map(b => b.messages[b.messages.length - 1].content);
  assistantSay("Let's review Identify stakeholders.");
  const waiting = document.getElementById("assistantInputText").value;
  localStorage.removeItem("sx-chat:ada:say-test");
  document.getElementById("out").textContent = JSON.stringify({
    opened, sentAfterFocus, first, count: window.__sent.length, waiting,
  });
})();
""" % script
        result = run_js(setup, "null")
        self.assertTrue(result["opened"])
        self.assertEqual(result["sentAfterFocus"], 0)
        self.assertEqual(result["first"], ["Let's start Define system requirements."])
        # while the first reply is on its way the second sentence waits
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["waiting"], "Let's review Identify stakeholders.")


# The greenhouse conversation in docs/examples/e2e-walkthrough.md.
# The scripted model replays the tool calls that conversation produces.
_E2E_DOC = Path(__file__).resolve().parents[1] / "docs" / "examples" / "e2e-walkthrough.md"
_E2E_ABOUT = (
    "GreenhouseBox keeps a small home greenhouse watered and warm, so "
    "gardeners can leave their plants for a few days."
)
_E2E_DESCRIPTION = {
    "description": "A box that keeps a small home greenhouse watered and "
                   "warm, so gardeners can leave their plants for a few days.",
}
_E2E_PEOPLE = (
    "The system is called GreenhouseBox. Gardener is a customer who uses it. "
    "Facilities looks after the building and never touches it. That list is complete."
)
_E2E_BOUNDARY = (
    "It keeps seedlings at a set temperature. Outside it: the Gardener sets the "
    "target temperature, a WeatherStation reports the outside temperature, and a "
    "PottingBench is the place the box sits. That list is complete."
)
_E2E_USE = (
    "One use is GrowSeedlings. The Gardener sets the temperature, then the "
    "GreenhouseBox holds the temperature. That is the whole use."
)
_E2E_NEEDS = (
    "Gardener needs the seedlings to stay at the temperature they set. "
    "Facilities needs the box to keep working overnight without a person present. "
    "Those needs are complete."
)
_E2E_BENCH = (
    "We compete with a GardenFrame, an unheated cold frame for seedlings. We take "
    "from it that it is cheap and simple; the box must beat it on cold nights. "
    "That list is complete."
)
_E2E_SHALL = (
    "When the gardener sets a temperature, the GreenhouseBox shall hold the air "
    "at that temperature. That covers the gardener's need. While the box is "
    "switched on, the GreenhouseBox shall keep controlling the air. That covers "
    "the overnight need. That list is complete."
)
_E2E_CHUNKS = (
    "Two chunks. Heater warms the air and covers REQ-1. Controller reads the "
    "temperature and switches the heater, and covers REQ-1 and REQ-2. "
    "Those chunks are complete."
)
_E2E_EXCHANGES = (
    "Controller sends the switching signal to Heater. The Gardener gives the target "
    "temperature to Controller, the WeatherStation gives the outside temperature to "
    "Controller, and Heater gives warm air to the PottingBench. "
    "Those interfaces are complete."
)
_E2E_MESSAGES = (
    _E2E_ABOUT, _E2E_PEOPLE, _E2E_BOUNDARY, _E2E_USE, _E2E_NEEDS, _E2E_SHALL,
    _E2E_CHUNKS, _E2E_EXCHANGES, _E2E_BENCH,
)
_E2E_STAKEHOLDERS = {
    "system": "GreenhouseBox",
    "stakeholders": [
        {
            "name": "Gardener",
            "category": "customer",
            "interacts": True,
            "description": "Sets the temperature and checks the seedlings.",
        },
        {
            "name": "Facilities",
            "category": "other",
            "interacts": False,
            "description": "Looks after the building overnight.",
        },
    ],
}
_E2E_CONTEXT = {
    "system": "GreenhouseBox",
    "purpose": "Keeps seedlings at a set temperature.",
    "entities": [
        {
            "name": "Gardener",
            "kind": "person",
            "interaction": "sets the target temperature",
            "direction": "in",
        },
        {
            "name": "WeatherStation",
            "kind": "system",
            "interaction": "reports the outside temperature",
            "direction": "in",
        },
        {
            "name": "PottingBench",
            "kind": "environment",
            "interaction": "is the place the box sits",
            "direction": "both",
        },
    ],
}
_E2E_SCENARIO = [
    {"op": "add-activity", "name": "GrowSeedlings", "actors": ["Gardener", "GreenhouseBox"]},
    {"op": "add-action", "owner": "GrowSeedlings", "name": "Set Temperature",
     "lane": "Gardener", "after": "start"},
    {"op": "add-action", "owner": "GrowSeedlings", "name": "Hold Temperature",
     "lane": "GreenhouseBox", "after": "Set Temperature", "splice": True},
]
_E2E_NEED_LIST = {
    "needs": [
        {
            "stakeholder": "Gardener",
            "id": "NEED-1",
            "name": "WarmSeedlings",
            "text": "The gardener needs the seedlings to stay at the temperature they set.",
        },
        {
            "stakeholder": "Facilities",
            "id": "NEED-2",
            "name": "UnattendedNight",
            "text": "The facilities team needs the box to keep working overnight without a person present.",
        },
    ],
}
_E2E_PRODUCTS = {
    "products": [
        {
            "name": "GardenFrame",
            "description": "An unheated cold frame for seedlings.",
            "lesson": "Cheap and simple; the box must beat it on cold nights.",
        },
    ],
}
_E2E_REQUIREMENTS = {
    "system": "GreenhouseBox",
    "requirements": [
        {
            "id": "REQ-1",
            "name": "HoldSetTemperature",
            "need": "NEED-1",
            "text": "When the gardener sets a temperature, the GreenhouseBox shall hold the air at that temperature.",
        },
        {
            "id": "REQ-2",
            "name": "KeepWorkingOvernight",
            "need": "NEED-2",
            "text": "While the box is switched on, the GreenhouseBox shall keep controlling the air.",
        },
    ],
}
_E2E_CHUNK_LIST = {
    "system": "GreenhouseBox",
    "subsystems": [
        {"name": "Heater", "description": "Warms the air.", "requirements": ["REQ-1"]},
        {"name": "Controller",
         "description": "Reads the temperature and switches the heater.",
         "requirements": ["REQ-1", "REQ-2"]},
    ],
}
_E2E_INTERFACES = {
    "interfaces": [
        {"from": "Controller", "to": "Heater", "item": "Switching signal", "kind": "signal"},
        {"from": "Gardener", "to": "Controller", "item": "Target temperature", "kind": "signal"},
        {"from": "WeatherStation", "to": "Controller", "item": "Outside temperature", "kind": "signal"},
        {"from": "Heater", "to": "PottingBench", "item": "Warm air", "kind": "energy"},
    ],
}


def _e2e_scripted(messages, bound, tools=None, timeout=90, urlopen=None):
    """Deterministic stand-in for the chat model. The tools of one turn, then a short reply."""
    if messages and messages[-1].get("role") == "tool":
        return {"content": "I updated the diagram.", "tool_calls": []}
    last_user = ""
    for item in messages:
        if item.get("role") == "user":
            last_user = item.get("content") or ""

    def call(identifier, name, arguments):
        return {"id": identifier, "name": name, "arguments": arguments}

    script = {
        _E2E_ABOUT: [call("dsc", "description_apply",
                          {**_E2E_DESCRIPTION, "complete": True})],
        _E2E_PEOPLE: [call("stk", "stakeholder_apply", _E2E_STAKEHOLDERS)],
        _E2E_BOUNDARY: [call("ctx", "context_apply", _E2E_CONTEXT)],
        _E2E_USE: [
            call(f"use{index}", "edit_activity", step)
            for index, step in enumerate(_E2E_SCENARIO)
        ] + [call("scn", "scenarios_apply", {"complete": True})],
        _E2E_NEEDS: [call("nds", "needs_apply", _E2E_NEED_LIST)],
        _E2E_BENCH: [call("bch", "benchmark_apply", _E2E_PRODUCTS)],
        _E2E_SHALL: [call("req", "system_requirements_apply", _E2E_REQUIREMENTS)],
        _E2E_CHUNKS: [call("chk", "decomposition_apply", _E2E_CHUNK_LIST)],
        _E2E_EXCHANGES: [call("ifc", "interfaces_apply", _E2E_INTERFACES)],
    }
    if last_user in script:
        return {"content": "", "tool_calls": script[last_user]}
    return {"content": "Say a bit more about the greenhouse box.", "tool_calls": []}


class EndToEndFlowTests(unittest.TestCase):
    """Empty project, then the eight guided activities in order."""

    def test_walkthrough_doc_lists_the_user_messages(self):
        text = _E2E_DOC.read_text(encoding="utf-8")
        for message in _E2E_MESSAGES:
            self.assertIn(message, text)
        self.assertIn("part def", text)
        for view in ("stakeholders", "context", "benchmark", "system-requirements",
                     "decomposition", "interconnections"):
            self.assertIn(f"views/{view}.json", text)
        self.assertNotIn("user need", text.lower())

    def test_open_activity_does_not_offer_the_next(self):
        from assistant.agent import run_turn
        from assistant.config import load_settings

        def fake(messages, tools):
            if not any(item.get("role") == "tool" for item in messages):
                return {
                    "content": "",
                    "tool_calls": [{
                        "id": "1",
                        "name": "context_apply",
                        "arguments": {
                            "system": "GreenhouseBox",
                            "purpose": "",
                            "entities": [{
                                "name": "Gardener",
                                "kind": "person",
                                "interaction": "sets the target temperature",
                                "direction": "in",
                            }],
                        },
                    }],
                }
            return {"content": "The purpose is still missing.", "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            settings = load_settings(
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_API_KEY": "sk-test-secret",
                    "ASSISTANT_MODEL": "test-model",
                    "MODEL_FOLDER": tmp,
                    "EXPLORER_URL": "http://127.0.0.1:9/",
                },
                files={},
            )
            updated, notes, view = run_turn(
                [{"role": "user", "content": "The box has no purpose line yet."}],
                settings,
                fake,
            )
            state = (Path(tmp) / "process" / "context_state.yaml").read_text(encoding="utf-8")
        self.assertIn("status: open", state)
        self.assertEqual(updated[-1]["content"], "The purpose is still missing.")
        self.assertNotIn("next is", updated[-1]["content"].lower())
        self.assertNotIn("operational scenarios", updated[-1]["content"].lower())
        self.assertEqual(view, "context")
        self.assertTrue(any("model" in note.lower() for note in notes))

    def test_empty_project_walks_the_eight_activities(self):
        from assistant.config import explorer_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            settings = explorer_settings(
                root, "http://127.0.0.1:9/", 9,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                    "ASSISTANT_API_KEY": "sk-test-secret",
                },
            )
            self.assertIsNotNone(settings)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(root, root / "layout.json", library=library,
                             assistant_settings=settings),
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            port = server.server_address[1]
            try:
                with patch("assistant.provider.complete", _e2e_scripted):
                    self._walk(port)
            finally:
                server.shutdown()
                server.server_close()

    def _walk(self, port):
        status, headers, body = _http(
            # the project's name is its system part def (spec 0063), the
            # one the scripted assistant names in every register
            port, "POST", "/api/projects", {"name": "Greenhouse Box"},
        )
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        cookie = _cookie_pair(headers["Set-Cookie"])
        folder = self._project_folder(port, cookie, created["id"])

        status, _, body = _http(port, "GET", "/api/session", cookie=cookie)
        self.assertEqual(status, 200, body)
        greeting = json.loads(body)["messages"][0]["content"]
        # spec 0083: the project first says what it is about
        self.assertIn("starts with a short description", greeting)
        self.assertNotIn("context diagram", greeting.lower())

        history = []

        def say(message):
            nonlocal history
            payload = self._chat(port, cookie, history, message)
            history = [
                item for item in payload["messages"]
                if item.get("role") in ("user", "assistant")
            ]
            return payload, payload["messages"][-1]["content"]

        about, reply = say(_E2E_ABOUT)
        self.assertIn("Next is Identify stakeholders", reply)
        self.assertEqual(about["suggestions"][0],
                         "The description is done for now, let's identify "
                         "the stakeholders")
        _, _, body = _http(port, "GET", "/api/overview", cookie=cookie)
        self.assertEqual(json.loads(body)["summary"],
                         _E2E_DESCRIPTION["description"])

        people, reply = say(_E2E_PEOPLE)
        self.assertEqual(people["view"], "stakeholders")
        self.assertIn("Next is Define the system context", reply)
        self.assertIn("check that it is correct", reply)
        # The turn that finished the list offers the step to the context.
        self.assertEqual(
            people["suggestions"][0],
            "Stakeholders are done for now, let's create the first context "
            "diagram draft")
        self.assertNotIn("Define stakeholder needs", reply)
        self._assert_stakeholders(port, cookie, folder)

        context, reply = say(_E2E_BOUNDARY)
        self.assertEqual(context["view"], "context")
        self.assertIn("Next is Define operational scenarios", reply)
        self._assert_context(port, cookie, folder)

        use, reply = say(_E2E_USE)
        self.assertIn("Next is Define stakeholder needs", reply)
        self._assert_scenario(port, cookie, folder)

        needs, reply = say(_E2E_NEEDS)
        self.assertEqual(needs["view"], "stakeholders")
        # the benchmark is an optional addition (spec 0059)
        self.assertIn("Next is Define system requirements", reply)
        self.assertNotIn("Benchmark", reply)
        self._assert_needs(port, cookie, folder)

        requirements, reply = say(_E2E_SHALL)
        self.assertEqual(requirements["view"], "system-requirements")
        self.assertIn("Next is Decompose the system", reply)
        self._assert_requirements(port, cookie, folder)

        chunks, reply = say(_E2E_CHUNKS)
        self.assertEqual(chunks["view"], "decomposition")
        self.assertIn("Next is Define the interfaces", reply)

        exchanges, reply = say(_E2E_EXCHANGES)
        self.assertEqual(exchanges["view"], "interconnections")
        self.assertIn("eight activities", reply.lower())
        self.assertIn("optional addition is still open: Benchmark competitive products",
                      reply)
        self.assertIn("Let's benchmark the competing products", exchanges["suggestions"])
        self._assert_architecture(port, cookie, folder)

        bench, reply = say(_E2E_BENCH)
        self.assertEqual(bench["view"], "benchmark")
        self.assertNotIn("Next is", reply)
        self.assertIn("review or change an activity", reply)
        self._assert_benchmark(port, cookie, folder)

        status, _, body = _http(port, "GET", "/api/session", cookie=cookie)
        self.assertEqual(status, 200, body)

        if EDGE:
            base = f"http://127.0.0.1:{port}/?project={created['id']}"
            context_dom = dump_dom(base + "&view=context")
            self.assertIn(">Greenhouse box</text>", context_dom)
            self.assertIn(">Gardener</text>", context_dom)
            self.assertIn(">Weather station</text>", context_dom)
            self.assertIn(">Potting bench</text>", context_dom)
            self.assertIn("sets the target temperature", context_dom)
            needs_dom = dump_dom(base + "&view=stakeholders")
            self.assertIn(">Gardener</text>", needs_dom)
            self.assertIn(">Facilities</text>", needs_dom)
            self.assertIn("WarmSeedlings", needs_dom)
            self.assertIn("UnattendedNight", needs_dom)
            req_dom = dump_dom(base + "&view=system-requirements")
            self.assertIn("HoldSetTemperature", req_dom)
            self.assertIn("KeepWorkingOvernight", req_dom)
            self.assertIn("WarmSeedlings", req_dom)
            parts_dom = dump_dom(base + "&view=interconnections")
            self.assertIn(">Heater</text>", parts_dom)
            self.assertIn(">Controller</text>", parts_dom)
            self.assertIn("Switching signal", parts_dom)

    def _project_folder(self, port, cookie, project_id):
        status, _, body = _http(port, "GET", "/api/projects", cookie=cookie)
        self.assertEqual(status, 200, body)
        # The library root is not on the payload. The model files are.
        status, _, body = _http(port, "GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200, body)
        model = json.loads(body)
        self.assertEqual(model["warnings"], [])
        # files live under the server's workspace. Recover the folder from
        # the project id by asking the model endpoint's sibling listing.
        # The test created the only workspace in a temp dir; the handler
        # bound it. Read the project path from the session's model folder.
        status, _, body = _http(port, "GET", "/api/session", cookie=cookie)
        shown = json.loads(body)["modelFolder"]
        folder = Path(shown)
        self.assertTrue(folder.is_dir(), shown)
        self.assertEqual(folder.name, project_id)
        return folder

    def _chat(self, port, cookie, history, user):
        status, _, body = _http(
            port, "POST", "/api/chat",
            {"messages": history + [{"role": "user", "content": user}]},
            cookie,
        )
        self.assertEqual(status, 200, body)
        payload = json.loads(body)
        self.assertFalse(payload.get("error"), payload)
        return payload

    def _model(self, port, cookie):
        status, _, body = _http(port, "GET", "/api/model", cookie=cookie)
        self.assertEqual(status, 200, body)
        model = json.loads(body)
        self.assertEqual(model["warnings"], [])
        return model

    def _view(self, port, cookie, view_id):
        status, _, body = _http(port, "GET", f"/api/views/{view_id}", cookie=cookie)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def _state(self, folder, name, activity):
        state = (folder / "process" / name).read_text(encoding="utf-8")
        self.assertIn("status: done", state)
        self.assertIn(f"activity: {activity}", state)

    def _assert_stakeholders(self, port, cookie, folder):
        self.assertTrue((folder / "stakeholders.sysml").is_file())
        self.assertTrue((folder / "process" / "stakeholders.yaml").is_file())
        self.assertFalse((folder / "stakeholder_needs.sysml").exists())
        self.assertFalse((folder / "context.sysml").exists())
        self._state(folder, "stakeholders_state.yaml", "identify-stakeholders")
        text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
        self.assertIn("part def Gardener", text)
        self.assertIn("part def Facilities", text)
        # the system is the project's own part def (spec 0063): the
        # stakeholders import it and do not define a second one
        self.assertNotIn("part def GreenhouseBox", text)
        self.assertIn("private import Project::*;", text)
        self.assertIn("part greenhouseBox : GreenhouseBox;", text)
        self.assertIn("part def GreenhouseBox",
                      (folder / "Project.sysml").read_text(encoding="utf-8"))
        view = self._view(port, cookie, "stakeholders")
        # The classification first, then the stakeholders (spec 0039).
        self.assertEqual(
            view["elements"],
            [
                "Stakeholders::Stakeholder",
                "Stakeholders::Customer",
                "Stakeholders::RegulatoryStakeholder",
                "Stakeholders::Gardener",
                "Stakeholders::Facilities",
            ],
        )
        self._model(port, cookie)

    def _assert_context(self, port, cookie, folder):
        self.assertTrue((folder / "context.sysml").is_file())
        self.assertTrue((folder / "process" / "context.yaml").is_file())
        self._state(folder, "context_state.yaml", "define-system-context")
        state = (folder / "process" / "context_state.yaml").read_text(encoding="utf-8")
        self.assertNotIn("hints", state)
        # The gardener comes from the stakeholder list, the system from
        # the project's own package (spec 0063).
        text = (folder / "context.sysml").read_text(encoding="utf-8")
        self.assertIn("private import Stakeholders::*;", text)
        self.assertIn("private import Project::*;", text)
        self.assertNotIn("part def Gardener", text)
        self.assertNotIn("part def GreenhouseBox", text)
        view = self._view(port, cookie, "context")
        for element in (
            "Project::GreenhouseBox",
            "Stakeholders::Gardener",
            "Context::WeatherStation",
            "Context::PottingBench",
        ):
            self.assertIn(element, view["elements"])
            self.assertIn(element, view["nodes"])
        self.assertNotIn("Stakeholders::Facilities", view["elements"])
        model = self._model(port, cookie)
        connectors = edges_of(model, "connector")
        pairs = {(e["from"], e["to"]) for e in connectors}
        self.assertIn(("Stakeholders::Gardener", "Project::GreenhouseBox"), pairs)
        self.assertTrue(any("sets the target temperature" in (e.get("label") or "")
                            for e in connectors))

    def _assert_scenario(self, port, cookie, folder):
        self._state(folder, "scenarios_state.yaml", "define-operational-scenarios")
        model = self._model(port, cookie)
        scenario = next(
            item for item in model["activities"] if item["name"] == "GrowSeedlings"
        )
        self.assertEqual(
            [action["name"] for action in scenario["actions"]],
            ["Set Temperature", "Hold Temperature"],
        )
        self.assertEqual(
            {lane["action"]: lane["type"] for lane in scenario["lanes"]},
            {"Set Temperature": "Gardener", "Hold Temperature": "GreenhouseBox"},
        )
        for name in ("stakeholders.sysml", "context.sysml"):
            self.assertNotIn(
                "use case def", (folder / name).read_text(encoding="utf-8"), name
            )

    def _assert_needs(self, port, cookie, folder):
        self.assertTrue((folder / "stakeholder_needs.sysml").is_file())
        self.assertFalse((folder / "user_needs.sysml").exists())
        self._state(folder, "needs_state.yaml", "define-stakeholder-needs")
        view = self._view(port, cookie, "stakeholders")
        for element in (
            "Stakeholders::Gardener",
            "Stakeholders::Facilities",
            "StakeholderNeeds::WarmSeedlings",
            "StakeholderNeeds::UnattendedNight",
        ):
            self.assertIn(element, view["elements"])
        model = self._model(port, cookie)
        stakes = edges_of(model, "stakeholder")
        pairs = {(e["from"], e["to"]) for e in stakes}
        self.assertIn(("StakeholderNeeds::WarmSeedlings", "Stakeholders::Gardener"), pairs)
        self.assertIn(("StakeholderNeeds::UnattendedNight", "Stakeholders::Facilities"), pairs)
        # The scenario is still there after the generated files were rewritten.
        self.assertIn("GrowSeedlings", [item["name"] for item in model["activities"]])

    def _assert_benchmark(self, port, cookie, folder):
        self.assertTrue((folder / "benchmark.sysml").is_file())
        self._state(folder, "benchmark_state.yaml", "benchmark-competitive-products")
        view = self._view(port, cookie, "benchmark")
        for element in (
            "CompetitiveBenchmarking::CompetingProduct",
            "CompetitiveBenchmarking::GardenFrame",
        ):
            self.assertIn(element, view["elements"])
        model = self._model(port, cookie)
        self.assertEqual(model["warnings"], [])
        frame = next(
            node for node in model["nodes"]
            if node["id"] == "CompetitiveBenchmarking::GardenFrame"
        )
        # no scores for now (spec 0093)
        self.assertFalse(frame.get("attributes"))

    def _assert_requirements(self, port, cookie, folder):
        self.assertTrue((folder / "system_requirements.sysml").is_file())
        self._state(folder, "system_requirements_state.yaml", "define-system-requirements")
        view = self._view(port, cookie, "system-requirements")
        for element in (
            "StakeholderNeeds::WarmSeedlings",
            "SystemRequirements::HoldSetTemperature",
            "StakeholderNeeds::UnattendedNight",
            "SystemRequirements::KeepWorkingOvernight",
        ):
            self.assertIn(element, view["elements"])
        stakeholder_view = self._view(port, cookie, "stakeholders")
        self.assertNotIn("SystemRequirements::HoldSetTemperature", stakeholder_view["elements"])
        model = self._model(port, cookie)
        derived = edges_of(model, "derive")
        pairs = {(e["from"], e["to"]) for e in derived}
        self.assertIn(
            ("SystemRequirements::HoldSetTemperature", "StakeholderNeeds::WarmSeedlings"),
            pairs,
        )
        self.assertIn(
            ("SystemRequirements::KeepWorkingOvernight", "StakeholderNeeds::UnattendedNight"),
            pairs,
        )

    def _assert_architecture(self, port, cookie, folder):
        self.assertTrue((folder / "architecture.sysml").is_file())
        self._state(folder, "decomposition_state.yaml", "decompose-the-system")
        self._state(folder, "interfaces_state.yaml", "define-the-interfaces")
        decomposition = self._view(port, cookie, "decomposition")
        self.assertEqual(decomposition["elements"], [
            "Architecture::GreenhouseBoxArchitecture",
            "Architecture::Heater",
            "Architecture::Controller",
        ])
        interconnections = self._view(port, cookie, "interconnections")
        self.assertEqual(
            interconnections["elements"],
            ["Architecture::Heater", "Architecture::Controller"],
        )
        model = self._model(port, cookie)
        parts = {
            (e["from"], e["to"]) for e in edges_of(model, "composition") if e["label"]
        }
        self.assertIn(
            ("Architecture::GreenhouseBoxArchitecture", "Architecture::Heater"), parts
        )
        wires = {
            (e["from"], e["to"], e["label"]) for e in edges_of(model, "connector")
        }
        self.assertIn(
            ("Architecture::Controller", "Architecture::Heater", "Switching signal (signal)."),
            wires,
        )
        text = (folder / "architecture.sysml").read_text(encoding="utf-8")
        self.assertIn("satisfy 'REQ-1';", text)
        self.assertNotIn("Covers:", text)
        self.assertNotIn("Outside the system", text)
        register =(folder / "process" / "architecture.yaml").read_text(encoding="utf-8")
        self.assertIn("PottingBench", register)

    def test_opening_is_loaded_again_when_the_project_has_no_transcript(self):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(encoding="utf-8")
        self.assertIn("function refreshOpening", js)
        self.assertIn("refreshOpening(next)", js)
        self.assertIn("refreshOpening(projectId)", js)


# ----------------------------------------------------------------------
# Request hardening (spec 0017)
# ----------------------------------------------------------------------


def _raw_request(port, method, path, body=None, headers=None):
    """One request with headers the caller controls, including Host."""
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    headers = dict(headers or {})
    headers.setdefault("Host", f"127.0.0.1:{port}")
    if body is not None and "Content-Length" not in headers:
        headers["Content-Length"] = str(len(body))
    for name, value in headers.items():
        conn.putheader(name, value)
    conn.endheaders(body)
    response = conn.getresponse()
    result = (response.status, response.read().decode("utf-8", "replace"))
    conn.close()
    return result


class RequestGuardTests(unittest.TestCase):
    """The header rules, without a server."""

    def test_loopback_hosts_pass_and_other_hosts_do_not(self):
        from system_explorer.request_guard import local_refusal
        for host in ("127.0.0.1:8199", "localhost:8199", "LOCALHOST", "[::1]:8199"):
            self.assertIsNone(local_refusal("GET", {"Host": host}, {}), host)
        self.assertIsNone(local_refusal("GET", {}, {}))
        for host in ("evil.example:8199", "127.0.0.1.evil.example", "10.0.0.5:8199"):
            self.assertIsNotNone(local_refusal("GET", {"Host": host}, {}), host)

    def test_a_write_from_another_origin_is_refused(self):
        from system_explorer.request_guard import local_refusal
        host = {"Host": "127.0.0.1:8199"}
        same = dict(host, Origin="http://127.0.0.1:8199")
        self.assertIsNone(local_refusal("POST", same, {}))
        self.assertIsNone(local_refusal("PUT", host, {}))  # a script, no Origin
        for origin in ("https://evil.example", "null", "http://127.0.0.1:9999",
                       "http://localhost:8199"):
            refused = local_refusal("POST", dict(host, Origin=origin), {})
            self.assertIsNotNone(refused, origin)
        # A read from another site cannot see the answer, and a link from
        # another page must still open the explorer.
        self.assertIsNone(
            local_refusal("GET", dict(host, Origin="https://evil.example"), {})
        )

    def test_a_forwarded_host_can_be_allowed(self):
        from system_explorer.request_guard import ALLOWED_HOSTS_ENV, local_refusal
        headers = {"Host": "box.example:8199", "Origin": "https://box.example:8199"}
        self.assertIsNotNone(local_refusal("POST", headers, {}))
        environ = {ALLOWED_HOSTS_ENV: "other.example, box.example"}
        self.assertIsNone(local_refusal("POST", headers, environ))

    def test_body_reader_refuses_bad_json_and_oversize(self):
        from system_explorer.request_guard import (
            MAX_BODY_BYTES, BadRequestBody, read_json_body,
        )

        def read(raw, length=None, **kw):
            headers = {"Content-Length": str(len(raw) if length is None else length)}
            return read_json_body(headers, io.BytesIO(raw), **kw)

        self.assertEqual(read(b'{"a": 1}'), {"a": 1})
        self.assertEqual(read(b"", empty={}), {})
        for raw in (b"{not json", b"\xff\xfe", b""):
            with self.assertRaises(BadRequestBody) as ctx:
                read(raw)
            self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(BadRequestBody) as ctx:
            read(b"[1, 2]", want_object=True)
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(BadRequestBody) as ctx:
            read(b"{}", length=MAX_BODY_BYTES + 1)
        self.assertEqual(ctx.exception.status, 413)
        with self.assertRaises(BadRequestBody):
            read_json_body({"Content-Length": "many"}, io.BytesIO(b"{}"))


class LocalServerHardeningTests(unittest.TestCase):
    def setUp(self):
        self.srv = ServerFixture()
        self.port = self.srv.server.server_address[1]
        self.addCleanup(self.srv.close)

    def test_another_host_name_is_refused(self):
        status, body = _raw_request(
            self.port, "GET", "/api/model",
            headers={"Host": f"rebound.example:{self.port}"})
        self.assertEqual(status, 403)
        self.assertNotIn("Motor", body)
        status, body = _raw_request(
            self.port, "GET", "/api/model",
            headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)
        self.assertIn("Motor", body)

    def test_a_page_from_another_site_cannot_write(self):
        payload = json.dumps({"name": "planted"}).encode()
        planted = self.srv.views_dir / "planted.json"
        status, _ = _raw_request(
            self.port, "PUT", "/api/views/planted", payload,
            headers={"Origin": "https://evil.example",
                     "Content-Type": "text/plain"})
        self.assertEqual(status, 403)
        self.assertFalse(planted.exists())
        status, _ = _raw_request(
            self.port, "DELETE", "/api/views/default",
            headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        self.assertTrue((self.srv.views_dir / "default.json").exists())
        # The explorer's own page sends its own origin and still saves.
        status, _ = _raw_request(
            self.port, "PUT", "/api/views/planted", payload,
            headers={"Origin": f"http://127.0.0.1:{self.port}",
                     "Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertTrue(planted.exists())

    def test_doc_route_is_not_a_file_reader(self):
        outside_dir = tempfile.TemporaryDirectory()
        self.addCleanup(outside_dir.cleanup)
        outside = Path(outside_dir.name) / "datasheet.txt"
        outside.write_text("outside the model folder", encoding="utf-8")
        relative = os.path.relpath(outside, self.srv.folder)
        for target in (str(outside), relative):
            status, body = _raw_request(
                self.port, "GET",
                "/api/doc?path=" + urllib.parse.quote(target))
            self.assertEqual(status, 404, target)
            self.assertNotIn("outside the model folder", body)
        # A documentation link in layout.json is what makes it readable.
        self.srv.post("/api/layout", {"docs": {"TestPkg::Motor": str(outside)}})
        status, body = _raw_request(
            self.port, "GET", "/api/doc?path=" + urllib.parse.quote(str(outside)))
        self.assertEqual((status, body), (200, "outside the model folder"))
        other = Path(outside_dir.name) / "unlinked.txt"
        other.write_text("never linked", encoding="utf-8")
        status, _ = _raw_request(
            self.port, "GET", "/api/doc?path=" + urllib.parse.quote(str(other)))
        self.assertEqual(status, 404)

    def test_bad_json_is_400_and_writes_nothing(self):
        before = (self.srv.views_dir / "default.json").read_text(encoding="utf-8")
        cases = (
            ("POST", "/api/layout", b"{not json"),
            ("POST", "/api/layout", b"[1, 2]"),
            ("POST", "/api/views", b"{not json"),
            ("POST", "/api/views", b'"a name"'),
            ("PUT", "/api/views/default", b"{not json"),
            ("PUT", "/api/views/default", b"[]"),
            ("POST", "/api/model/edit", b"{not json"),
            ("POST", "/api/activity", b"{not json"),
            ("POST", "/api/projects/open", b"{not json"),
        )
        for method, path, raw in cases:
            status, _ = _raw_request(
                self.port, method, path, raw,
                headers={"Content-Type": "application/json"})
            self.assertEqual(status, 400, (method, path, raw))
        self.assertFalse(self.srv.layout_path.exists())
        self.assertEqual(
            sorted(p.name for p in self.srv.views_dir.glob("*.json")),
            ["default.json"])
        self.assertEqual(
            (self.srv.views_dir / "default.json").read_text(encoding="utf-8"),
            before)
        # The listing still answers after those requests.
        self.assertEqual(json.loads(self.srv.get("/api/views"))[0]["id"], "default")

    def test_an_oversize_body_is_413_before_it_is_read(self):
        from system_explorer.request_guard import MAX_BODY_BYTES
        status, _ = _raw_request(
            self.port, "POST", "/api/layout", b"{}",
            headers={"Content-Length": str(MAX_BODY_BYTES + 1)})
        self.assertEqual(status, 413)
        self.assertFalse(self.srv.layout_path.exists())

    def test_a_refused_body_does_not_copy_the_example(self):
        """The first write to an example copies it. A bad body is not a write."""
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(Path(tmp), Path(tmp) / "layout.json", library=library))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                port = server.server_address[1]
                cookie = f"{projects_mod.PROJECT_COOKIE}={projects_mod.EXAMPLE_ID}"
                for method, path in (("POST", "/api/layout"),
                                     ("PUT", "/api/views/context")):
                    status, _ = _raw_request(
                        port, method, path, b"{not json",
                        headers={"Cookie": cookie})
                    self.assertEqual(status, 400, path)
                self.assertFalse((Path(tmp) / "projects").exists())
            finally:
                server.shutdown()
                server.server_close()


class AssistantHardeningTests(unittest.TestCase):
    def test_local_assistant_refuses_another_site(self):
        from assistant.config import load_settings
        from assistant.server import make_handler as assistant_handler

        calls = []

        def fake(messages, tools):
            calls.append(messages)
            return {"content": "ok", "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            settings = load_settings(environ={
                "ASSISTANT_BASE_URL": "https://example.test/v1",
                "ASSISTANT_MODEL": "test-model",
                "MODEL_FOLDER": tmp,
            }, files={})
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), assistant_handler(settings, fake))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                port = server.server_address[1]
                body = json.dumps({"messages": [
                    {"role": "user", "content": "hello"},
                ]}).encode()
                status, _ = _raw_request(
                    port, "POST", "/api/chat", body,
                    headers={"Origin": "https://evil.example",
                             "Content-Type": "text/plain"})
                self.assertEqual(status, 403)
                status, _ = _raw_request(
                    port, "GET", "/api/session",
                    headers={"Host": f"rebound.example:{port}"})
                self.assertEqual(status, 403)
                self.assertEqual(calls, [])
                status, _ = _raw_request(
                    port, "POST", "/api/chat", body,
                    headers={"Origin": f"http://127.0.0.1:{port}",
                             "Content-Type": "application/json"})
                self.assertEqual(status, 200)
                self.assertEqual(len(calls), 1)
                # The health check is what a hosting platform probes.
                status, _ = _raw_request(
                    port, "GET", "/healthz",
                    headers={"Host": "probe.internal"})
                self.assertEqual(status, 200)
            finally:
                server.shutdown()
                server.server_close()

    def test_chat_context_skips_an_excluded_folder(self):
        from assistant.tools import folder_context
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.md").write_text("root note", encoding="utf-8")
            other = root / "projects" / "p1"
            other.mkdir(parents=True)
            (other / "secret.md").write_text("other project note", encoding="utf-8")
            (other / "Other.sysml").write_text("package Other {}\n", encoding="utf-8")
            everything = folder_context(root)
            self.assertIn("other project note", everything)
            kept = folder_context(root, exclude=[root / "projects"])
            self.assertIn("root note", kept)
            self.assertNotIn("other project note", kept)
            self.assertNotIn("projects/p1", kept)

    def test_a_project_chat_does_not_read_another_project(self):
        from assistant.config import explorer_settings
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Spine.sysml").write_text(SPINE_SENTINEL, encoding="utf-8")
            library = projects_mod.ProjectLibrary(root)
            open_project = library.create_empty(name="Fixture")
            (open_project["dir"] / "notes.md").write_text(
                "fixture note", encoding="utf-8")
            other = library.create_empty(name="Other")
            (other["dir"] / "secret.md").write_text(
                "other project note", encoding="utf-8")
            settings = explorer_settings(
                root, "http://127.0.0.1:8199/", 8199,
                environ={
                    "ASSISTANT_BASE_URL": "https://example.test/v1",
                    "ASSISTANT_MODEL": "test-model",
                },
            )
            seen = []

            def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                seen.append(messages[0]["content"])
                return {"content": "ok", "tool_calls": []}

            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(root, root / "layout.json",
                             assistant_settings=settings, library=library))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                port = server.server_address[1]
                body = {"messages": [{"role": "user", "content": "hello"}]}
                with patch("assistant.provider.complete", fake):
                    status, _, text = _http(
                        port, "POST", "/api/chat", body,
                        cookie=(f"{projects_mod.PROJECT_COOKIE}="
                                f"{open_project['id']}"))
                self.assertEqual(status, 200, text)
                self.assertEqual(len(seen), 1)
                self.assertIn("fixture note", seen[0])
                self.assertNotIn("other project note", seen[0])
                self.assertNotIn(other["id"], seen[0])
            finally:
                server.shutdown()
                server.server_close()

    def test_chat_reply_source_escapes_quotes_and_limits_links(self):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        start = js.index("function renderMarkdown")
        body = js[start:js.index("function storageKey", start)]
        self.assertIn('.replace(/"/g, "&quot;")', body)
        self.assertIn("/^https?:\\/\\//i.test(target)", body)
        self.assertNotIn('href="$2"', body)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ChatReplyRenderingTests(unittest.TestCase):
    """A chat reply is untrusted text. It must not become an attribute."""

    def render(self, text):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        start = js.index("function renderMarkdown")
        setup = js[start:js.index("function storageKey", start)] + (
            "\nfunction probe(text) {\n"
            "  const box = document.createElement('div');\n"
            "  box.innerHTML = renderMarkdown(text);\n"
            "  const link = box.querySelector('a');\n"
            "  return {\n"
            "    handlers: box.querySelectorAll('[onmouseover],[onclick],[onfocus]').length,\n"
            "    links: box.querySelectorAll('a').length,\n"
            "    href: link ? link.getAttribute('href') : '',\n"
            "    rel: link ? link.getAttribute('rel') : '',\n"
            "    text: box.textContent,\n"
            "  };\n"
            "}\n"
        )
        return run_js(setup, f"probe({json.dumps(text)})")

    def test_a_link_target_cannot_add_an_attribute(self):
        got = self.render('[notes](https://a.example/" onmouseover="location=name)')
        self.assertEqual(got["handlers"], 0)
        self.assertEqual(got["links"], 1)
        self.assertIn('"', got["href"])  # the quote stayed inside the href
        got = self.render('[notes](x" onmouseover="location=name)')
        self.assertEqual((got["handlers"], got["links"]), (0, 0))

    def test_only_http_links_become_links(self):
        for target in ("javascript:alert(1)", "data:text/html,x", "/api/doc?path=x"):
            got = self.render(f"[open]({target})")
            self.assertEqual(got["links"], 0, target)
            self.assertIn("open", got["text"])
        got = self.render("See [the spec](https://example.com/a?b=1&c=2).")
        self.assertEqual(got["links"], 1)
        self.assertEqual(got["href"], "https://example.com/a?b=1&c=2")
        self.assertEqual(got["rel"], "noopener noreferrer")
        self.assertEqual(got["text"], "See the spec.")

    def test_plain_markdown_still_renders(self):
        got = self.render("It's **bold** and `code`, said \"twice\".")
        self.assertEqual(got["text"], "It's bold and code, said \"twice\".")

    def html(self, text):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        start = js.index("function renderMarkdown")
        setup = js[start:js.index("function storageKey", start)]
        return run_js(setup, f"renderMarkdown({json.dumps(text)})")

    def test_dash_lines_become_one_bullet_list(self):
        # The opening message lists the methods this way.
        self.assertEqual(
            self.html("Intro.\n\nTwo methods:\n- **A**: quick.\n- **B**: thorough.\n\nWhich one?"),
            "<p>Intro.</p><p>Two methods:</p>"
            "<ul><li><strong>A</strong>: quick.</li><li><strong>B</strong>: thorough.</li></ul>"
            "<p>Which one?</p>",
        )
        self.assertEqual(self.html("- a\n- b"), "<ul><li>a</li><li>b</li></ul>")
        # A code block keeps its dashes.
        self.assertNotIn("<li>", self.html("```\n- a\n- b\n```"))


# ----------------------------------------------------------------------
# One project at a time (spec 0022)
# ----------------------------------------------------------------------


def _write_state(folder, name, text):
    process = Path(folder) / "process"
    process.mkdir(parents=True, exist_ok=True)
    (process / name).write_text(text, encoding="utf-8")


GREENHOUSE_CONTEXT_DONE = (
    "activity: define-system-context\nstatus: done\nsystem: GreenhouseBox\n"
)
GREENHOUSE_STAKEHOLDERS_OPEN = (
    "activity: define-stakeholder-needs\nstatus: open\nsystem: GreenhouseBox\n"
    "stakeholders:\n"
    "  - name: Gardener\n    needs:\n      - NEED-1\n"
    "  - name: Neighbor\n    needs: []\n"
)
GREENHOUSE_STAKEHOLDERS_DONE = GREENHOUSE_STAKEHOLDERS_OPEN.replace(
    "status: open", "status: done")
GREENHOUSE_REQUIREMENTS_OPEN = (
    "activity: define-system-requirements\nstatus: open\nsystem: GreenhouseBox\n"
    "needs:\n"
    "  - id: NEED-1\n    name: WarmSeedlings\n    requirements:\n      - REQ-1\n"
    "  - id: NEED-2\n    name: QuietAtNight\n    requirements: []\n"
)


def _greenhouse_needs_open(folder):
    """Stakeholders, context, and scenarios are done. The needs are open."""
    _write_state(folder, "stakeholders_state.yaml", GREENHOUSE_STAKEHOLDERS_DONE)
    _write_state(folder, "context_state.yaml", GREENHOUSE_CONTEXT_DONE)
    _write_state(folder, "scenarios_state.yaml", "status: done\n")
    _write_state(folder, "needs_state.yaml", GREENHOUSE_STAKEHOLDERS_OPEN)


class OneProjectAssistantTests(unittest.TestCase):
    """The assistant reasons about the one project that is open."""

    def _settings(self, root):
        from assistant.config import explorer_settings
        return explorer_settings(
            root, "http://127.0.0.1:8199/", 8199,
            environ={
                "ASSISTANT_BASE_URL": "https://example.test/v1",
                "ASSISTANT_MODEL": "test-model",
            },
        )

    def _workspace(self, root, settings=True):
        library = projects_mod.ProjectLibrary(root)
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(
                root, root / "layout.json", library=library,
                assistant_settings=self._settings(root) if settings else None,
            ),
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return library, server.server_address[1]

    def test_suggestions_follow_the_activity_and_use_this_projects_names(self):
        from assistant.agent import suggestions
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(suggestions(folder), [
                "What makes a good project description?",
                "Draft a description from what I tell you",
            ])
            _describe(folder)
            first = suggestions(folder)
            self.assertEqual(first, [
                "The description is done for now, let's identify the stakeholders",
                "What is a stakeholder? Give me an example",
                "Give me the 20 most common stakeholders",
            ])
            _write_state(folder, "stakeholders_state.yaml", GREENHOUSE_STAKEHOLDERS_DONE)
            self.assertEqual(suggestions(folder), [
                "Stakeholders are done for now, let's create the first "
                "context diagram draft",
                "Who or what is outside the system?",
                "What crosses the boundary?",
            ])
            _greenhouse_needs_open(folder)
            self.assertEqual(suggestions(folder), [
                "What does Neighbor need?",
                "Which exit rules are still open?",
                "Why does each stakeholder care?",
            ])
            _write_state(folder, "needs_state.yaml", GREENHOUSE_STAKEHOLDERS_DONE)
            # the benchmark is optional (spec 0059): the requirements follow
            self.assertIn(
                "The needs are done for now, let's write the first system requirements",
                suggestions(folder))
            _write_state(folder, "system_requirements_state.yaml",
                         GREENHOUSE_REQUIREMENTS_OPEN)
            self.assertEqual(
                suggestions(folder)[0], "Write a system requirement for NEED-2")
            _write_state(
                folder, "system_requirements_state.yaml",
                GREENHOUSE_REQUIREMENTS_OPEN.replace("status: open", "status: done"))
            self.assertEqual(suggestions(folder)[:2], [
                "The requirements are done for now, let's draft the first "
                "decomposition",
                "Which elements does the system need?",
            ])
            _write_state(folder, "decomposition_state.yaml", "status: done\n")
            self.assertEqual(suggestions(folder)[:2], [
                "The decomposition is done for now, let's define the "
                "interfaces between the subsystems",
                "Which subsystems work together?",
            ])
            _write_state(folder, "interfaces_state.yaml", "status: done\n")
            self.assertEqual(suggestions(folder)[:2], [
                "Let's benchmark the competing products",
                "Review the requirements of GreenhouseBox"])
            _write_state(folder, "benchmark_state.yaml", "status: done\n")
            self.assertEqual(
                suggestions(folder)[0], "Review the requirements of GreenhouseBox")
            for state in ("x: [", "- just\n- a list\n"):
                _write_state(folder, "needs_state.yaml", state)
                self.assertLessEqual(len(suggestions(folder)), 3)

    def test_suggestions_name_nothing_from_another_project(self):
        from assistant.agent import suggestions
        with tempfile.TemporaryDirectory() as tmp:
            greenhouse = Path(tmp) / "greenhouse"
            pump = Path(tmp) / "pump"
            pump.mkdir()
            _greenhouse_needs_open(greenhouse)
            text = " ".join(suggestions(pump))
            for foreign in ("Neighbor", "Gardener", "GreenhouseBox", "NEED-"):
                self.assertNotIn(foreign, text)
        # The packaged example reads its own state too.
        text = " ".join(suggestions(SRC.parent / "methodology" / "example"))
        self.assertIn("InfusionPump", text)
        for foreign in ("Gardener", "GreenhouseBox", "nurse"):
            self.assertNotIn(foreign, text)

    def test_panel_has_no_suggestions_from_a_particular_project(self):
        js = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        for foreign in ("nurse", "gardener", "seedlings", "temperature-controlled",
                        "procedure"):
            self.assertNotIn(foreign, js.lower(), foreign)
        self.assertIn("takeSuggestions(data)", js)
        self.assertIn("NEUTRAL_SUGGESTIONS", js)
        self.assertIn("project: projectId", js)

    def test_prompt_names_the_open_project_and_forbids_borrowing(self):
        from assistant.agent import system_message
        with tempfile.TemporaryDirectory() as tmp:
            settings = self._settings(Path(tmp))
            plain = system_message(settings)["content"]
            self.assertIn("You work on this one project only.", plain)
            self.assertIn("Do not bring in a system, a stakeholder", plain)
            self.assertNotIn("The open project is", plain)
            settings.project_name = "Greenhouse box"
            named = system_message(settings)["content"]
            self.assertIn('The open project is "Greenhouse box".', named)
            # Before the methodology and the rules, so it frames them.
            self.assertLess(named.index("this one project only"),
                            named.index("Methodology file:"))

    def test_no_project_open_means_no_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Spine.sysml").write_text(SPINE_SENTINEL, encoding="utf-8")
            (root / "notes.md").write_text("root note", encoding="utf-8")
            _library, port = self._workspace(root)
            status, _, body = _http(port, "GET", "/api/session")
            self.assertEqual(status, 200, body)
            payload = json.loads(body)
            self.assertFalse(payload["configured"])
            self.assertEqual(
                payload["configMessage"], "Open a project to use the assistant.")
            self.assertEqual(payload["messages"], [])
            self.assertEqual(payload["suggestions"], [])
            self.assertEqual(payload["modelFolder"], "")
            self.assertNotIn("root note", body)
            status, _, _ = _http(port, "POST", "/api/chat", {
                "messages": [{"role": "user", "content": "hello"}],
            })
            self.assertEqual(status, 409)
            self.assertFalse((root / "projects").exists())

    def test_session_and_chat_are_about_the_open_project(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library, port = self._workspace(root)
            greenhouse = library.create_empty(name="Greenhouse box")
            pump = library.create_empty(name="Ward pump")
            _greenhouse_needs_open(greenhouse["dir"])
            from system_explorer import system_element
            system_element.write_doc(  # Describe the project (spec 0083)
                greenhouse["dir"], greenhouse["system"], "A greenhouse controller.")
            (greenhouse["dir"] / "notes.md").write_text(
                "greenhouse note", encoding="utf-8")
            (pump["dir"] / "notes.md").write_text("pump note", encoding="utf-8")
            in_greenhouse = f"{projects_mod.PROJECT_COOKIE}={greenhouse['id']}"
            in_pump = f"{projects_mod.PROJECT_COOKIE}={pump['id']}"

            _, _, body = _http(port, "GET", "/api/session", cookie=in_greenhouse)
            self.assertEqual(
                json.loads(body)["suggestions"][0], "What does Neighbor need?")
            _, _, body = _http(port, "GET", "/api/session", cookie=in_pump)
            offered = " ".join(json.loads(body)["suggestions"])
            self.assertNotIn("Neighbor", offered)
            self.assertNotIn("Greenhouse", offered)

            seen = []

            def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                seen.append(messages[0]["content"])
                return {"content": "ok", "tool_calls": []}

            turn = {"messages": [{"role": "user", "content": "hello"}]}
            with patch("assistant.provider.complete", fake):
                # The tab still shows the greenhouse; the pump is open now.
                status, _, body = _http(
                    port, "POST", "/api/chat",
                    dict(turn, project=greenhouse["id"]), cookie=in_pump)
                self.assertEqual(status, 409, body)
                refused = json.loads(body)
                self.assertTrue(refused["projectChanged"])
                self.assertIn("Reload the page", refused["error"])
                self.assertEqual(seen, [])
                status, _, body = _http(
                    port, "POST", "/api/chat",
                    dict(turn, project=pump["id"]), cookie=in_pump)
                self.assertEqual(status, 200, body)
            self.assertEqual(len(seen), 1)
            self.assertIn('The open project is "Ward pump".', seen[0])
            self.assertIn("pump note", seen[0])
            self.assertNotIn("greenhouse note", seen[0])
            self.assertNotIn("Neighbor", seen[0])
            self.assertNotIn("Greenhouse box", seen[0])

    def test_chat_on_an_example_still_copies_it(self):
        """The panel names the example; the check runs before the copy."""
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _library, port = self._workspace(root)

            def fake(messages, bound, tools=None, timeout=90, urlopen=None):
                return {"content": "ok", "tool_calls": []}

            with patch("assistant.provider.complete", fake):
                status, _, body = _http(
                    port, "POST", "/api/chat",
                    {"messages": [{"role": "user", "content": "hello"}],
                     "project": projects_mod.EXAMPLE_ID},
                    cookie=f"{projects_mod.PROJECT_COOKIE}={projects_mod.EXAMPLE_ID}")
            self.assertEqual(status, 200, body)
            self.assertTrue(json.loads(body).get("switchedProject"))
            self.assertEqual(len(list((root / "projects").iterdir())), 1)


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ProjectPickerDomTests(unittest.TestCase):
    """With no project open the page offers the list and draws no model."""

    def _serve(self, root, default=None):
        library = projects_mod.ProjectLibrary(root)
        library.default_id = default
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(root, root / "layout.json", library=library),
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def test_picker_lists_projects_when_none_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Spine.sysml").write_text(SPINE_SENTINEL, encoding="utf-8")
            library = projects_mod.ProjectLibrary(root)
            info = library.create_empty(name="Greenhouse box")
            dom = dump_dom(self._serve(root))
            self.assertIn('<div id="projectPicker">', dom)
            self.assertRegex(dom, r'<body[^>]*class="[^"]*noproject')
            self.assertIn(f'data-project="{info["id"]}"', dom)
            self.assertIn("Greenhouse box", dom)
            self.assertNotIn('data-project="repository"', dom)
            self.assertIn('data-example="example"', dom)
            self.assertIn("One project is open at a time.", dom)
            # The root model is listed, not drawn.
            self.assertNotIn("DoNotTouch", dom)
            # Opening the page created nothing.
            self.assertEqual(
                [p.name for p in (root / "projects").iterdir()], [info["id"]])

    def test_picker_offers_new_project_in_an_empty_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dom = dump_dom(self._serve(root))
            self.assertIn('<div id="projectPicker">', dom)
            self.assertIn("There is no project yet. Start one to begin.", dom)
            self.assertRegex(dom, r'<button type="button" id="pickerNew">')
            self.assertEqual(os.listdir(tmp), [])

    def test_no_picker_when_a_project_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = projects_mod.ProjectLibrary(root)
            info = library.create_empty(name="Greenhouse box")
            dom = dump_dom(self._serve(root, default=info["id"]))
            self.assertIn('<div id="projectPicker" hidden="">', dom)
            self.assertNotRegex(dom, r'<body[^>]*class="[^"]*noproject')


# ----------------------------------------------------------------------
# Choosing and changing a method (spec 0027)
# ----------------------------------------------------------------------

FIVE_STEP_GROUPS = {
    "NEED-1": ("Controls the temperature", 5),
    "NEED-2": ("Controls the temperature", 5),
    "NEED-5": ("Keeps the patient safe", 5),
    "NEED-6": ("Keeps the patient safe", 4),
    "NEED-3": ("Shows the evidence", 3),
    "NEED-4": ("Shows the evidence", 4),
    "NEED-7": ("Easy to service", 2),
}


class ActivityMethodTests(unittest.TestCase):
    """An activity's method is a choice, recorded, and can be changed."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_stakeholder_tool()
        cls.root = Path(__file__).resolve().parents[1]
        cls.example = cls.root / "methodology" / "example"
        cls.methodology = cls.root / "methodology" / "product-development.yaml"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "model"
        shutil.copytree(self.example, self.folder)

    def run_tool(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.tool.main(list(args))
        return code, buf.getvalue()

    def state(self, name):
        return self.tool.load_yaml_file(self.folder / "process" / name)

    def snapshot(self):
        return {
            path.relative_to(self.folder).as_posix(): path.read_bytes()
            for path in self.folder.rglob("*") if path.is_file()
        }

    def test_methodology_declares_two_choices(self):
        data = self.tool.load_yaml_file(self.methodology)
        by_id = {item["id"]: item for item in data["activities"]}
        for activity_id, ids in (
            ("identify-stakeholders", ["guiding-questions", "classify-and-rank"]),
            ("define-stakeholder-needs", ["need-per-stakeholder", "five-step"]),
        ):
            methods = by_id[activity_id]["methods"]
            self.assertEqual([m["id"] for m in methods], ids)
            self.assertEqual(methods[1]["extends"], ids[0])
            for method in methods:
                self.assertTrue(method["choose"])
                self.assertNotIn("optional", method)
        five = by_id["define-stakeholder-needs"]["methods"][1]
        self.assertIn("Ulrich and Eppinger", five["source"])
        self.assertIn("pp. 75-88", five["source"])
        self.assertEqual([item["value"] for item in five["importance"]], [1, 2, 3, 4, 5])
        self.assertEqual(
            [rule["id"] for rule in five["exit"]],
            ["each-need-has-primary", "each-need-has-importance"],
        )

    def test_extending_method_inherits_steps_and_exit_rules(self):
        _mid, activity = self.tool.load_methodology(self.methodology)
        method = self.tool.merged_method(activity, self.methodology, "classify-and-rank")
        self.assertEqual(method["chosen"], "classify-and-rank")
        self.assertEqual(
            [m["id"] for m in method["chain"]],
            ["guiding-questions", "classify-and-rank"],
        )
        self.assertEqual(
            [rule["id"] for rule in method["exit"]],
            ["has-stakeholder", "each-has-relation"],
        )
        self.assertEqual(
            [step["id"] for step in method["steps"]][:2], ["list", "who-is-missing"]
        )
        # The vocabulary is shared whichever method is in use.
        default = self.tool.merged_method(activity, self.methodology)
        self.assertEqual(default["chosen"], "guiding-questions")
        self.assertEqual(default["categories"], method["categories"])
        self.assertEqual(default["relations"], method["relations"])

    def test_bad_methodology_is_refused(self):
        activity = {"id": "x", "methods": [
            {"id": "a", "steps": [], "exit": []},
            {"id": "b", "extends": "c", "steps": [], "exit": []},
        ]}
        with self.assertRaises(self.tool.MethodologyError):
            self.tool.merged_method(activity, "file")
        activity = {"id": "x", "methods": [
            {"id": "a", "exit": []}, {"id": "a", "exit": []},
        ]}
        with self.assertRaises(self.tool.MethodologyError):
            self.tool.merged_method(activity, "file")
        activity = {"id": "x", "outputs": {"state": "s.yaml"}, "methods": [
            {"id": "a", "exit": [{"id": "has-stakeholder", "text": "t"}]},
            {"id": "b", "extends": "a", "exit": [{"id": "made-up", "text": "t"}]},
        ]}
        with self.assertRaises(self.tool.MethodologyError) as ctx:
            self.tool.choose_method(
                activity, "file", self.folder, None, ("has-stakeholder",))
        self.assertIn("made-up", str(ctx.exception))

    def test_unknown_method_is_refused_and_writes_nothing(self):
        before = self.snapshot()
        code, report = self.run_tool("apply", str(self.folder), "--method", "nope")
        self.assertEqual(code, 1)
        self.assertIn("has no method 'nope'", report)
        self.assertIn("guiding-questions, classify-and-rank", report)
        self.assertEqual(self.snapshot(), before)

    def test_check_with_a_method_previews_and_writes_nothing(self):
        before = self.snapshot()
        code, report = self.run_tool(
            "check", str(self.folder), "--activity", "needs", "--method", "five-step")
        self.assertEqual(code, 2)
        self.assertIn("With method Five steps of Ulrich and Eppinger", report)
        self.assertIn("nothing was written", report)
        self.assertIn("NEED-1 is not grouped under a primary need.", report)
        self.assertEqual(self.snapshot(), before)

    def test_apply_records_the_method_and_keeps_it(self):
        code, report = self.run_tool(
            "apply", str(self.folder), "--method", "classify-and-rank")
        self.assertEqual(code, 0, report)
        self.assertIn(
            "Method changed from Stakeholder list from guiding questions to "
            "Classify and rank the stakeholders. The register is kept.", report)
        self.assertIn(
            "Adds the exit rule: Every stakeholder is tagged with its relation", report)
        self.assertEqual(self.state("stakeholders_state.yaml")["method"], "classify-and-rank")
        code, report = self.run_tool("apply", str(self.folder))
        self.assertEqual(self.state("stakeholders_state.yaml")["method"], "classify-and-rank")
        self.assertNotIn("Method changed", report)
        # The needs activity keeps its own method.
        self.assertEqual(self.state("needs_state.yaml")["method"], "need-per-stakeholder")

    def test_classify_and_rank_needs_a_relation_for_everyone(self):
        register_path = self.folder / "process" / "stakeholders.yaml"
        register = self.tool.load_yaml_file(register_path)
        register["stakeholders"][0].pop("relation", None)
        register_path.write_text(self.tool.dump_yaml(register), encoding="utf-8")
        code, report = self.run_tool("apply", str(self.folder))
        self.assertEqual(code, 0, "the default method does not ask for a relation")
        code, report = self.run_tool(
            "apply", str(self.folder), "--method", "classify-and-rank")
        self.assertEqual(code, 2)
        self.assertIn("Surgeon has no relation.", report)
        self.assertEqual(self.state("stakeholders_state.yaml")["status"], "open")

    def test_five_step_transforms_the_needs_and_back(self):
        code, report = self.run_tool(
            "apply", str(self.folder), "--activity", "needs", "--method", "five-step")
        self.assertEqual(code, 2)
        self.assertEqual(self.state("needs_state.yaml")["status"], "open")
        register_path = self.folder / "process" / "stakeholders.yaml"
        register = self.tool.load_yaml_file(register_path)
        for person in register["stakeholders"]:
            for need in person.get("needs") or []:
                need["primary"], need["importance"] = FIVE_STEP_GROUPS[need["id"]]
        register["stakeholders"][0]["needs"][0]["statement"] = "I can't look away"
        register_path.write_text(self.tool.dump_yaml(register), encoding="utf-8")
        code, report = self.run_tool("apply", str(self.folder), "--activity", "needs")
        self.assertEqual(code, 0, report)
        state = self.state("needs_state.yaml")
        self.assertEqual((state["method"], state["status"]), ("five-step", "done"))
        self.assertEqual(
            [group["name"] for group in state["primaryNeeds"]],
            ["Controls the temperature", "Keeps the patient safe",
             "Shows the evidence", "Easy to service"],
        )
        self.assertIn("NEED-1 SetTargetTemperature — Surgeon — primary: "
                      "Controls the temperature — importance 5", report)
        model, _paths = app_mod.load_folder(self.folder)
        self.assertEqual(model["warnings"], [])
        refines = {
            (e["from"].split("::")[-1], e["to"].split("::")[-1])
            for e in model["edges"] if e["kind"] == "refine"
        }
        self.assertIn(("SetTargetTemperature", "ControlsTheTemperature"), refines)
        self.assertIn(("ReachWearParts", "EasyToService"), refines)
        need = node(model, "SetTargetTemperature")
        # The refine edge says which primary need it is (spec 0071).
        self.assertNotIn("Primary need:", need["doc"])
        self.assertEqual(
            node(model, "ControlsTheTemperature")["doc"],
            "Primary need: Controls the temperature.",
        )
        self.assertIn("Importance: 5 of 5.", need["doc"])
        self.assertIn("In their words: I can't look away.", need["doc"])
        view = json.loads((self.folder / "views" / "stakeholders.json").read_text("utf-8"))
        self.assertIn("StakeholderNeeds::ControlsTheTemperature", view["elements"])
        code, report = self.run_tool(
            "apply", str(self.folder), "--activity", "needs",
            "--method", "need-per-stakeholder")
        self.assertEqual(code, 0)
        self.assertIn("Drops the exit rule: Every stakeholder need has an importance", report)
        text = (self.folder / "stakeholder_needs.sysml").read_text(encoding="utf-8")
        self.assertIn("#refinement dependency from SetTargetTemperature to "
                      "ControlsTheTemperature;", text)

    def test_five_step_fields_are_checked(self):
        register_path = self.folder / "process" / "stakeholders.yaml"
        register = self.tool.load_yaml_file(register_path)
        needs = register["stakeholders"][0]["needs"]
        needs[0]["importance"] = 7
        needs[1]["primary"] = "Surgeon"  # the name of a stakeholder
        register_path.write_text(self.tool.dump_yaml(register), encoding="utf-8")
        before = self.snapshot()
        code, report = self.run_tool("apply", str(self.folder), "--activity", "needs")
        self.assertEqual(code, 1)
        self.assertIn("importance must be a whole number from 1 to 5", report)
        self.assertIn("would be named Surgeon", report)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.tool.primary_name("easy to carry!"), "EasyToCarry")


class ActivityMethodAssistantTests(unittest.TestCase):
    """The assistant offers the methods, records the choice, and keeps data."""

    def setUp(self):
        from assistant.config import load_settings
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "methodology" / "example",
            self.folder, dirs_exist_ok=True)
        self.settings = load_settings(environ={
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(self.folder),
        }, files={})
        self.sa = _load_stakeholder_tool()

    def register(self):
        return self.sa.load_yaml_file(self.folder / "process" / "stakeholders.yaml")

    def test_tools_offer_method_only_where_there_is_a_choice(self):
        from assistant.agent import TOOLS
        by_name = {tool["function"]["name"]: tool["function"] for tool in TOOLS}
        for name, ids in (
            ("stakeholder_apply", ["guiding-questions", "classify-and-rank"]),
            ("stakeholder_check", ["guiding-questions", "classify-and-rank"]),
            ("needs_apply", ["need-per-stakeholder", "five-step"]),
            # Spec 0076: the scenarios have a second method.
            ("scenarios_check", ["process-flow", "life-cycle-concepts"]),
            # Specs 0077 and 0078: the requirements have three.
            ("system_requirements_apply", ["ears", "specified", "agreed"]),
            ("scenarios_apply", ["process-flow", "life-cycle-concepts"]),
        ):
            self.assertEqual(
                by_name[name]["parameters"]["properties"]["method"]["enum"], ids)
        for name in ("context_apply", "interfaces_apply"):
            self.assertNotIn("method", by_name[name]["parameters"]["properties"])
        needs = by_name["needs_apply"]["parameters"]["properties"]["needs"]["items"]
        self.assertEqual(
            needs["properties"]["importance"], dict(needs["properties"]["importance"],
                                                     minimum=1, maximum=5))
        self.assertIn("primary", needs["properties"])

    def test_apply_with_only_a_method_switches_without_writing_the_register(self):
        from assistant.tools import run_tool
        register_path = self.folder / "process" / "stakeholders.yaml"
        before = register_path.read_bytes()
        output = run_tool("needs_apply", {"method": "five-step"}, self.settings)
        self.assertIn("Method changed from One need or more", output)
        self.assertIn("Status: open", output)
        self.assertEqual(register_path.read_bytes(), before)
        output = run_tool("needs_check", {"method": "need-per-stakeholder"}, self.settings)
        self.assertIn("Status: done", output)
        state = self.sa.load_yaml_file(self.folder / "process" / "needs_state.yaml")
        self.assertEqual(state["method"], "five-step")

    def test_unknown_method_is_refused_before_the_register_is_written(self):
        from assistant.tools import run_tool
        register_path = self.folder / "process" / "stakeholders.yaml"
        before = register_path.read_bytes()
        output = run_tool("stakeholder_apply", {
            "method": "ranked",
            "stakeholders": [{"name": "Surgeon"}],
        }, self.settings)
        self.assertIn("has no method 'ranked'", output)
        self.assertEqual(register_path.read_bytes(), before)

    def test_resending_the_list_keeps_what_was_confirmed(self):
        from assistant.tools import run_tool
        people = [
            {"name": person["name"]} for person in self.register()["stakeholders"]
        ] + [{"name": "Anaesthetist", "relation": "affected"}]
        output = run_tool("stakeholder_apply", {"stakeholders": people}, self.settings)
        self.assertIn("Status: done", output)
        by_name = {p["name"]: p for p in self.register()["stakeholders"]}
        self.assertEqual(by_name["Surgeon"]["relation"], "affected")
        self.assertEqual(by_name["Surgeon"]["category"], "customer")
        self.assertTrue(by_name["Surgeon"]["interacts"])
        self.assertTrue(by_name["Surgeon"]["needs"])
        self.assertEqual(by_name["Anaesthetist"]["relation"], "affected")

    def test_needs_sent_again_keep_their_five_step_fields(self):
        from assistant.tools import run_tool
        needs = []
        for person in self.register()["stakeholders"]:
            for need in person["needs"]:
                primary, importance = FIVE_STEP_GROUPS[need["id"]]
                needs.append({
                    "stakeholder": person["name"], "id": need["id"],
                    "name": need["name"], "text": need["text"],
                    "primary": primary, "importance": importance,
                })
        output = run_tool(
            "needs_apply", {"method": "five-step", "needs": needs}, self.settings)
        self.assertIn("Status: done", output)
        plain = [
            {key: need[key] for key in ("stakeholder", "id", "name", "text")}
            for need in needs
        ]
        output = run_tool("needs_apply", {"needs": plain}, self.settings)
        self.assertIn("Status: done", output)
        first = self.register()["stakeholders"][0]["needs"][0]
        self.assertEqual(first["primary"], "Controls the temperature")
        self.assertEqual(first["importance"], 5)

    def test_prompt_and_offers_name_the_methods(self):
        from assistant.agent import ACTIVITIES, _handoff_for, system_message
        content = system_message(self.settings)["content"]
        self.assertIn("Choosing a method.", content)
        self.assertIn("Changing a method.", content)
        self.assertIn("Do not invent the data a method", content)
        self.assertIn("five-step (Ulrich and", content)
        from assistant.agent import _offer
        needs = [a for a in ACTIVITIES if a.id == "define-stakeholder-needs"][0]
        offer = _offer(needs, self.settings.methodology)
        self.assertIn("There are two methods:", offer)
        self.assertIn("- **Five steps of Ulrich and Eppinger**:", offer)
        # The handoff asks for a review first. The methods come when the
        # team moves on.
        scenarios = [a for a in ACTIVITIES if a.id == "define-operational-scenarios"][0]
        sentence = _handoff_for(scenarios, self.settings.methodology)[1]
        self.assertNotIn("methods", sentence)
        self.assertIn("Next is Define stakeholder needs.", sentence)

    def test_a_finished_activity_asks_for_a_review_before_moving_on(self):
        from assistant.agent import (
            ACTIVITIES, REVIEW_RESULT, _handoff_for, _with_offer, move_on_line,
            system_message,
        )
        first = ACTIVITIES[1]  # Identify stakeholders, after the description
        marker, sentence, nxt = _handoff_for(first, self.settings.methodology)
        assert nxt is not None
        self.assertEqual(nxt.id, "define-system-context")
        self.assertIn(REVIEW_RESULT, sentence)
        self.assertIn("drag the elements to rearrange them", sentence)
        self.assertIn("Next is Define the system context.", sentence)
        self.assertEqual(
            move_on_line(nxt),
            "Stakeholders are done for now, let's create the first context "
            "diagram draft")
        # The review line is added once, even when the model wrote it too.
        reply = _with_offer("The list is written.", (marker, sentence))
        self.assertTrue(reply.endswith(sentence), reply)
        self.assertEqual(_with_offer(reply, (marker, sentence)), reply)
        # The team is in the explorer already: no address in the prompt.
        content = system_message(self.settings)["content"]
        self.assertNotIn("The explorer is at", content)
        self.assertIn("Do not give the explorer's", content)
        self.assertIn("only after the team confirms", content)

    def test_open_activity_names_its_method(self):
        from assistant.agent import opening_text
        from assistant.tools import run_tool
        run_tool("needs_apply", {"method": "five-step"}, self.settings)
        text = opening_text(self.folder, self.settings.methodology)
        self.assertIn("still open, with the method Five steps of Ulrich and Eppinger", text)
        self.assertIn("NEED-1 is not grouped under a primary need.", text)


# ----------------------------------------------------------------------
# Findings of the live run with the vaccine carrier (spec 0028)
# ----------------------------------------------------------------------


class LiveRunFindingTests(unittest.TestCase):
    """docs/examples/vaccine-carrier-test-example.md, Findings."""

    def setUp(self):
        from assistant.config import load_settings
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "methodology" / "example",
            self.folder, dirs_exist_ok=True)
        self.settings = load_settings(environ={
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(self.folder),
        }, files={})

    def scripted(self, replies):
        """A provider that answers from `replies` in order, and records requests."""
        self.requests = []

        def fake(messages, tools):
            self.requests.append([dict(item) for item in messages])
            return replies.pop(0) if replies else {"content": "", "tool_calls": []}
        return fake

    def test_a_claim_without_a_write_is_corrected_by_a_tool_call(self):
        from assistant.agent import run_turn
        fake = self.scripted([
            {"content": "The system requirements are recorded.\n"
                        "(Updated the model: Define system requirements.)",
             "tool_calls": []},
            {"content": "", "tool_calls": [
                {"id": "1", "name": "system_requirements_apply", "arguments": {}}]},
            {"content": "Now they are recorded.", "tool_calls": []},
        ])
        updated, notes, view = run_turn(
            [{"role": "user", "content": "Record them"}], self.settings, fake)
        self.assertEqual(updated[-1]["content"], "Now they are recorded.")
        self.assertEqual(notes, ["Updated the model: Define system requirements."])
        self.assertEqual(view, "system-requirements")
        correction = self.requests[1][-1]
        self.assertEqual(correction["role"], "user")
        self.assertIn("no tool wrote anything to the model in this turn", correction["content"])
        # The forged note line was not kept in what the model is shown.
        self.assertNotIn("(Updated the model", self.requests[1][-2]["content"])

    def test_a_repeated_claim_without_a_write_gets_the_explorer_note(self):
        from assistant.agent import NOTHING_WRITTEN, run_turn
        fake = self.scripted([
            {"content": "The list is recorded.", "tool_calls": []},
            {"content": "Yes, the list is recorded.\n(Checked: Identify stakeholders.)",
             "tool_calls": []},
        ])
        updated, notes, _view = run_turn(
            [{"role": "user", "content": "Record it"}], self.settings, fake)
        reply = updated[-1]["content"]
        self.assertTrue(reply.startswith("Yes, the list is recorded."))
        self.assertTrue(reply.endswith(NOTHING_WRITTEN))
        self.assertNotIn("(Checked:", reply)
        self.assertEqual(notes, [])

    def test_a_question_or_a_real_write_is_not_corrected(self):
        from assistant.agent import run_turn
        fake = self.scripted([{"content": "Who else has a stake?", "tool_calls": []}])
        updated, _notes, _view = run_turn(
            [{"role": "user", "content": "Hi"}], self.settings, fake)
        self.assertEqual(updated[-1]["content"], "Who else has a stake?")
        self.assertEqual(len(self.requests), 1)
        fake = self.scripted([
            {"content": "", "tool_calls": [
                {"id": "1", "name": "stakeholder_apply", "arguments": {}}]},
            {"content": "The list is recorded.", "tool_calls": []},
        ])
        updated, _notes, _view = run_turn(
            [{"role": "user", "content": "Record it"}], self.settings, fake)
        self.assertEqual(len(self.requests), 2)
        self.assertTrue(updated[-1]["content"].startswith("The list is recorded."))

    def test_out_of_rounds_ends_with_a_summary_from_the_model(self):
        from assistant import agent
        calls = [
            {"content": "", "tool_calls": [
                {"id": str(n), "name": "scenarios_check", "arguments": {}}]}
            for n in range(agent.MAX_TOOL_ROUNDS)
        ]
        fake = self.scripted(calls + [
            {"content": "I checked the scenario; nothing is left open.",
             "tool_calls": [{"id": "x", "name": "scenarios_apply", "arguments": {}}]},
        ])
        updated, notes, _view = agent.run_turn(
            [{"role": "user", "content": "Check it"}], self.settings, fake)
        self.assertGreaterEqual(agent.MAX_TOOL_ROUNDS, 8)
        self.assertEqual(
            updated[-1]["content"], "I checked the scenario; nothing is left open.")
        closing = self.requests[-1][-1]
        self.assertIn("No more tool calls are possible", closing["content"])
        # The tool the closing answer asked for was not run.
        self.assertEqual(len(notes), agent.MAX_TOOL_ROUNDS)

    def test_out_of_rounds_without_a_summary_lists_the_changes(self):
        from assistant import agent
        calls = [
            {"content": "", "tool_calls": [
                {"id": str(n), "name": "scenarios_apply", "arguments": {}}]}
            for n in range(agent.MAX_TOOL_ROUNDS)
        ]
        fake = self.scripted(calls + [{"content": "", "tool_calls": []}])
        updated, _notes, _view = agent.run_turn(
            [{"role": "user", "content": "Go"}], self.settings, fake)
        self.assertEqual(
            updated[-1]["content"].split("\n\n")[0],
            "I made these changes: Updated the model: Define operational "
            "scenarios. Tell me how you want to continue.",
        )

    def test_scenarios_apply_opens_the_activity_view_it_wrote(self):
        from assistant.agent import _focus_and_handoff
        from assistant.tools import run_tool
        (self.folder / "views" / "activity-deliverinfusion.json").unlink(missing_ok=True)
        output = run_tool("scenarios_apply", {}, self.settings)
        self.assertIn("views/activity-deliverinfusion.json", output)
        view, _offer = _focus_and_handoff("scenarios_apply", output, self.settings)
        self.assertEqual(view, "activity-deliverinfusion")
        output = run_tool("scenarios_apply", {}, self.settings)
        self.assertEqual(_focus_and_handoff("scenarios_apply", output, self.settings)[0], "")

    def test_prompt_forbids_claims_and_asks_for_the_whole_list(self):
        from assistant.agent import system_message
        content = system_message(self.settings)["content"]
        self.assertIn("An apply replaces the whole list it is given.", content)
        self.assertIn("only when a tool\n  in this turn did it", content)
        self.assertIn("writes the activity view of each use case", content)

    def test_prompt_tells_the_assistant_to_challenge_an_open_answer(self):
        # Spec 0060: an answer that leaves something open is questioned
        # before it is recorded, once, and the team may keep it as it is.
        from assistant.agent import system_message
        content = system_message(self.settings)["content"]
        general = content.split("Rules for all activities:")[1]
        self.assertIn("Challenge before you record.", general)
        self.assertIn("a word two people could read differently", general)
        self.assertIn("Do not fill the gap with a value of your own.", general)
        self.assertIn("lets the team keep the answer as it is", general)
        self.assertIn("Push once on each point.", general)
        self.assertIn("do not hold back an\n  apply because of it", general)
        self.assertIn("reports a hint or a wording note, tell the team", general)
        # the general rule stands before the rule that asks for confirmation
        self.assertLess(
            general.index("Challenge before you record."),
            general.index("only after the team has confirmed what it writes"),
        )
        # how strict: a requirement must be testable, a need may stay loose
        self.assertIn("agree on pass or fail", general)
        self.assertIn("A requirement the team keeps open is still written", general)
        self.assertIn("Do not ask for numbers or test\n  conditions here", general)

    def test_unset_category_is_not_written_as_null(self):
        from assistant.tools import _clean_stakeholders
        people = _clean_stakeholders([{"name": "Gardener"}, {"name": "Seller", "category": "other"}])
        self.assertNotIn("category", people[0])
        self.assertEqual(people[1]["category"], "other")

    def test_edge_probe_needs_a_rendered_page(self):
        self.assertFalse(edge_renders(None))
        self.assertFalse(edge_renders(str(Path(self.tmp.name) / "no-such-browser.exe")))


class ActivityCompletionTests(unittest.TestCase):
    """Spec 0097: the closing line waits until the team says the list is done."""

    def settings(self, folder):
        from assistant.config import load_settings
        return load_settings(environ={
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(folder),
        }, files={})

    def _reply(self, user, arguments, reply):
        from assistant.server import chat_payload

        def fake(messages, tools):
            if not any(item["role"] == "tool" for item in messages):
                return {"content": "", "tool_calls": [{
                    "id": "1", "name": "stakeholder_apply",
                    "arguments": arguments,
                }]}
            return {"content": reply, "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            _describe(tmp)
            payload = chat_payload(
                {"messages": [{"role": "user", "content": user}]},
                self.settings(Path(tmp)), fake)
        self.assertEqual(payload["error"], "", payload)
        return payload["messages"][-1]["content"]

    def test_closing_line_only_when_the_team_confirms(self):
        # One stakeholder already meets the exit rules. That is not the end
        # of the list, and a question mark that is not the last character
        # is not the assistant still asking.
        people = {"system": "GreenhouseBox", "stakeholders": [
            {"name": "Gardener", "category": "customer"}]}
        quiet = self._reply(
            "The gardener uses it.", people,
            "Gardener is on the diagram. Tell me who else has a stake.")
        self.assertNotIn("is complete", quiet)
        mid = self._reply(
            "The gardener uses it.", people,
            "Is there anyone else? Tell me.")
        self.assertNotIn("is complete", mid)
        finished = self._reply(
            "The gardener uses it.", {**people, "complete": True},
            "Gardener is on the diagram. That is the whole list.")
        self.assertIn("Identify stakeholders is complete", finished)
        self.assertIn("Next is Define the system context", finished)
        said = self._reply(
            "That list is complete.", people,
            "Gardener is on the diagram.")
        self.assertIn("Identify stakeholders is complete", said)

    def test_prompt_and_every_apply_name_complete(self):
        from assistant.agent import system_message, tools_for
        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(Path(tmp))
            content = system_message(settings)["content"]
            tools = tools_for(settings.methodology)
        self.assertIn("complete set to true", content)
        self.assertIn("Pass complete as true only when the team", content)
        applies = [
            tool for tool in tools if tool["function"]["name"].endswith("_apply")
        ]
        self.assertGreaterEqual(len(applies), 8)
        for tool in applies:
            name = tool["function"]["name"]
            prop = tool["function"]["parameters"]["properties"]["complete"]
            self.assertEqual(prop["type"], "boolean", name)
        interfaces = next(
            tool for tool in applies
            if tool["function"]["name"] == "interfaces_apply")
        self.assertEqual(
            interfaces["function"]["parameters"]["properties"]["context"]["enum"],
            ["none"])

    def test_context_none_through_the_apply_tool(self):
        from assistant.tools import run_tool
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            settings = self.settings(folder)
            run_tool("decomposition_apply", {"subsystems": [
                {"name": "Heater", "description": "Warms the air."},
                {"name": "Controller", "description": "Switches the heater."},
            ]}, settings)
            open_report = run_tool("interfaces_apply", {"interfaces": [
                {"from": "Controller", "to": "Heater", "item": "Switching signal"},
            ]}, settings)
            self.assertIn("Status: open", open_report)
            self.assertIn("no external entities", open_report)
            done = run_tool("interfaces_apply", {
                "interfaces": [
                    {"from": "Controller", "to": "Heater", "item": "Switching signal"},
                ],
                "context": "none",
                "complete": True,
            }, settings)
            self.assertIn("Status: done", done)
            self.assertNotIn("Rejected", done)
            saved = (folder / "process" / "architecture.yaml").read_text(
                encoding="utf-8")
            self.assertIn("context: none", saved)
            self.assertNotIn("complete:", saved)
            run_tool("decomposition_apply", {"subsystems": [
                {"name": "Heater", "description": "Warms the air."},
                {"name": "Controller", "description": "Switches the heater."},
            ]}, settings)
            kept = (folder / "process" / "architecture.yaml").read_text(
                encoding="utf-8")
            self.assertIn("context: none", kept)


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class WriteAsYouGoTests(unittest.TestCase):
    """Spec 0094: each entry is written as soon as the team confirms it."""

    def settings(self, folder):
        from assistant.config import load_settings
        return load_settings(environ={
            "ASSISTANT_BASE_URL": "https://example.test/v1",
            "ASSISTANT_MODEL": "test-model",
            "MODEL_FOLDER": str(folder),
        }, files={})

    def test_prompt_asks_to_write_each_confirmed_entry(self):
        from assistant.agent import system_message, tools_for
        with tempfile.TemporaryDirectory() as tmp:
            settings = self.settings(Path(tmp))
            content = system_message(settings)["content"]
            tools = tools_for(settings.methodology)
        general = content.split("Rules for all activities:")[1]
        self.assertIn("Write as you go.", general)
        self.assertIn("in that same turn\n  with every entry confirmed so far", general)
        self.assertIn("Do not\n  wait for the whole list", general)
        self.assertIn("When the team says the list is complete", general)
        # spec 0100: names a person can read, and no link from a frame to every part
        self.assertIn("MotorCutOffAt25KilometresPerHour", content)
        self.assertIn("not KmH, not Hmi", content)
        self.assertIn("every part it holds", content)
        self.assertIn("mechanical", content)
        # Challenge first, then write: the order of the general rules.
        self.assertLess(general.index("Challenge before you record."),
                        general.index("Write as you go."))
        # Every list activity says it; none waits for the whole list.
        self.assertNotIn("only after the team has confirmed the list", content)
        for line in (
            "Call stakeholder_apply as soon as the team confirms a stakeholder",
            "Call context_apply as soon as the team confirms",
            "Call needs_apply as soon as the team confirms a need",
            "Call system_requirements_apply as soon as the team confirms",
            "Call decomposition_apply as soon as the team confirms a subsystem",
            "Call interfaces_apply as soon as the team confirms an interface",
            "Call benchmark_apply as soon as the team confirms a product",
            "Call scenarios_apply right after add-activity",
        ):
            self.assertIn(line, content.replace("\n  ", " "))
        applies = {
            tool["function"]["name"]: tool["function"]["description"]
            for tool in tools if tool["function"]["name"].endswith("_apply")
        }
        for name in ("stakeholder_apply", "context_apply", "needs_apply",
                     "system_requirements_apply", "decomposition_apply",
                     "interfaces_apply", "benchmark_apply"):
            self.assertIn("as soon as the team", applies[name], name)
            self.assertIn("confirmed so far", applies[name], name)
            self.assertNotIn("only after", applies[name], name)

    def test_no_closing_line_while_the_reply_asks_for_more(self):
        # One stakeholder meets the exit rules. The assistant asks for the
        # next one: the explorer does not say the activity is complete.
        from assistant.server import chat_payload

        def fake(messages, tools):
            if not any(item["role"] == "tool" for item in messages):
                return {"content": "", "tool_calls": [{
                    "id": "1", "name": "stakeholder_apply",
                    "arguments": {"system": "GreenhouseBox", "stakeholders": [
                        {"name": "Gardener", "category": "customer"}]},
                }]}
            return {"content": "Gardener is on the diagram. Who else has a "
                               "stake in the product?\n"
                               "[[replies: The seller | That is everyone]]",
                    "tool_calls": []}

        with tempfile.TemporaryDirectory() as tmp:
            _describe(tmp)
            payload = chat_payload(
                {"messages": [{"role": "user", "content": "The gardener uses it."}]},
                self.settings(Path(tmp)), fake)
            written = (Path(tmp) / "process" / "stakeholders.yaml").is_file()
        self.assertEqual(payload["error"], "", payload)
        self.assertTrue(written)
        self.assertEqual(payload["view"], "stakeholders")
        reply = payload["messages"][-1]["content"]
        self.assertTrue(reply.endswith("stake in the product?"), reply)
        self.assertNotIn("is complete", reply)
        # The team can still move on with one click.
        self.assertEqual(payload["suggestions"][1:], ["The seller", "That is everyone"])
        self.assertIn("let's create the first context", payload["suggestions"][0])

    def test_closing_line_when_the_reply_asks_nothing(self):
        from assistant.agent import asks_something, _with_offer
        handoff = ("please read the diagram", "Done. Please read the diagram.")
        self.assertEqual(
            _with_offer("The list is written.", handoff),
            "The list is written.\n\nDone. Please read the diagram.")
        self.assertEqual(
            _with_offer("Written. Who else uses it?", handoff),
            "Written. Who else uses it?")
        self.assertTrue(asks_something("Written.\n\n**Who else uses it?**"))
        self.assertFalse(asks_something("Is it right? I wrote it anyway."))
        self.assertFalse(asks_something(""))

    def test_a_partial_list_is_written(self):
        # A list with one entry so far is accepted and leaves the activity open.
        from assistant.tools import run_tool
        from system_explorer.activity_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            _describe(folder)
            settings = self.settings(folder)
            out = run_tool("stakeholder_apply", {"system": "GreenhouseBox", "stakeholders": [
                {"name": "Gardener", "category": "customer"},
                {"name": "Seller", "category": "customer"}]}, settings)
            self.assertNotIn("Rejected", out)
            out = run_tool("needs_apply", {"needs": [
                {"stakeholder": "Gardener", "id": "NEED-1",
                 "name": "PlantsStayAlive", "text": "Plants survive a weekend away."}]},
                settings)
            self.assertNotIn("Rejected", out)
            self.assertIn("Status: open", out)
            self.assertIn("PlantsStayAlive",
                          (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8"))
            # A use case with no steps yet gets its view right away.
            apply_edit(folder, {"op": "add-activity", "name": "WaterPlants",
                                "actors": ["Gardener"]})
            out = run_tool("scenarios_apply", {}, settings)
            self.assertNotIn("Rejected", out)
            views = [json.loads(path.read_text(encoding="utf-8"))
                     for path in (folder / "views").glob("*.json")]
            self.assertTrue(any(
                view.get("kind") == "activity"
                and view.get("activityOwner", "").endswith("::WaterPlants")
                for view in views), views)


class LiveRunHostedViewTests(unittest.TestCase):
    """A scenario's activity view is committed with the chat's other writes."""

    def test_activity_view_is_committed_and_a_team_view_is_not(self):
        from assistant.config import explorer_settings
        from unittest.mock import patch
        fx = CloudFixture()
        self.addCleanup(fx.close)
        views = fx.folder / "views"
        (views / "activity-x.json").write_text(
            json.dumps({"name": "Activity — X", "kind": "activity",
                        "activityOwner": "P::X"}), encoding="utf-8")
        (views / "default.json").write_text(
            json.dumps({"name": "Default", "elements": ["changed"]}), encoding="utf-8")
        settings = explorer_settings(
            fx.folder, "", 0,
            environ={"ASSISTANT_BASE_URL": "https://example.test/v1",
                     "ASSISTANT_MODEL": "test-model"})
        fx.server.RequestHandlerClass = make_handler(
            fx.folder, fx.folder / "layout.json",
            cloud_mod.CloudContext(fx.sync, fx.auth, fx.work), settings)

        def fake(messages, bound, tools=None, timeout=90, urlopen=None):
            if not any(m.get("role") == "tool" for m in messages):
                return {"content": "", "tool_calls": [
                    {"id": "1", "name": "scenarios_check", "arguments": {}}]}
            return {"content": "Checked.", "tool_calls": []}

        with patch("assistant.provider.complete", fake):
            status, _, body = fx.request(
                "POST", "/api/chat",
                {"messages": [{"role": "user", "content": "check"}]},
                cookie=fx.session())
        self.assertEqual(status, 200, body)
        committed = _git(fx.work, "show", "--name-only", "--pretty=format:", "HEAD")
        self.assertIn("model/views/activity-x.json", committed.split())
        self.assertNotIn("model/views/default.json", committed.split())


class ContextEditTests(unittest.TestCase):
    """spec 0038: the Context view adds an external entity to the register."""

    EXAMPLE = Path(__file__).resolve().parents[1] / "methodology" / "example"

    def copy_example(self, tmp):
        folder = Path(tmp) / "model"
        shutil.copytree(self.EXAMPLE, folder)
        return folder

    def texts(self, folder):
        return {
            p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(folder.rglob("*")) if p.is_file()
        }

    def test_add_entity_goes_through_the_register(self):
        from system_explorer.context_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.copy_example(tmp)
            warnings_before = app_mod.load_folder(folder)[0].get("warnings") or []
            result = apply_edit(folder, {
                "action": "add_entity", "name": "water supply", "kind": "system",
                "interaction": "supplies cooling water", "direction": "in",
            })
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["addedIds"], ["Context::WaterSupply"])
            self.assertIn("process/context.yaml", result["changed"])
            self.assertIn("context.sysml", result["changed"])
            register = (folder / "process" / "context.yaml").read_text(encoding="utf-8")
            self.assertIn("name: WaterSupply", register)
            self.assertIn("kind: system", register)
            sysml = (folder / "context.sysml").read_text(encoding="utf-8")
            self.assertIn("part def WaterSupply :> ExternalSystem", sysml)
            self.assertIn("part waterSupply : WaterSupply;", sysml)
            self.assertIn("connect waterSupply to system", sysml)
            # every written file has a before text, so undo can restore it
            by_name = {f["name"]: f for f in result["files"]}
            self.assertNotIn("WaterSupply", by_name["context.sysml"]["before"])
            model, _paths = app_mod.load_folder(folder)
            # no warning the model did not already have
            self.assertEqual(model.get("warnings") or [], warnings_before)
            self.assertIn("Context::WaterSupply", [n["id"] for n in model["nodes"]])

    def test_refused_entity_writes_nothing(self):
        from system_explorer.context_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.copy_example(tmp)
            before = self.texts(folder)
            for body, words in (
                ({"action": "add_entity", "name": "power supply"}, "already on the context"),
                ({"action": "add_entity", "name": "InfusionPump"}, "system of interest"),
                ({"action": "add_entity", "name": "Cat", "kind": "animal"}, "Pick a kind"),
                ({"action": "add_entity", "name": "Cat", "direction": "up"}, "in, out, or both"),
                ({"action": "add_entity", "name": "Cat", "interaction": "a */ b"}, "comment delimiter"),
                ({"action": "add_entity", "name": "  "}, "Use a name"),
                ({"action": "rename"}, "Unknown edit"),
            ):
                result = apply_edit(folder, body)
                self.assertFalse(result["ok"], body)
                self.assertIn(words, result["error"])
            self.assertEqual(self.texts(folder), before)

    def test_hand_written_context_is_not_edited(self):
        from system_explorer.context_edit import apply_edit, options
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "context.sysml").write_text(
                "package Context {\n    part def Grid;\n}\n", encoding="utf-8")
            self.assertFalse(options(folder)["editable"])
            result = apply_edit(folder, {"action": "add_entity", "name": "Sun"})
            self.assertFalse(result["ok"])
            self.assertIn("written by hand", result["error"])
            self.assertFalse((folder / "process").exists())

    def test_new_register_takes_the_system_from_the_stakeholders(self):
        from system_explorer.context_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.copy_example(tmp)
            (folder / "process" / "context.yaml").unlink()
            (folder / "context.sysml").unlink()
            result = apply_edit(folder, {"action": "add_entity", "name": "Grid", "kind": "system"})
            self.assertTrue(result["ok"], result)
            register = (folder / "process" / "context.yaml").read_text(encoding="utf-8")
            self.assertIn("system: InfusionPump", register)

    def test_http_options_add_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.copy_example(tmp)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(folder, folder / "layout.json"))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_address[1]}"
            try:
                with urllib.request.urlopen(url + "/api/context") as res:
                    opts = json.loads(res.read())
                self.assertTrue(opts["editable"], opts)
                self.assertEqual([k["id"] for k in opts["kinds"]],
                                 ["person", "system", "environment"])
                self.assertIn("PowerSupply", opts["entities"])
                original = (folder / "context.sysml").read_text(encoding="utf-8")

                def post(path, body):
                    req = urllib.request.Request(
                        url + path, data=json.dumps(body).encode("utf-8"),
                        headers={"Content-Type": "application/json"}, method="POST")
                    try:
                        with urllib.request.urlopen(req) as res:
                            return res.status, json.loads(res.read())
                    except urllib.error.HTTPError as exc:
                        return exc.code, json.loads(exc.read())

                status, added = post("/api/context", {
                    "action": "add_entity", "name": "Grid", "kind": "system"})
                self.assertEqual(status, 200, added)
                self.assertIn("part def Grid", (folder / "context.sysml").read_text(encoding="utf-8"))
                status, refused = post("/api/context", {"action": "add_entity", "name": "Grid"})
                self.assertEqual(status, 400)
                self.assertFalse(refused["ok"])
                # Undo puts the register, the SysML, and the state back.
                files = [{"name": f["name"], "text": f["before"]} for f in added["files"]]
                status, undone = post("/api/model/edit", {"action": "restore_files", "files": files})
                self.assertEqual(status, 200, undone)
                self.assertEqual((folder / "context.sysml").read_text(encoding="utf-8"), original)
                self.assertNotIn("Grid", (folder / "process" / "context.yaml").read_text(encoding="utf-8"))
            finally:
                server.shutdown()
                server.server_close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class ContextEditDomTests(unittest.TestCase):
    """spec 0038: the Add external entity bar shows on a context view;
    spec 0044: in Standard mode, which is how every page opens (spec
    0047). Nothing gates the bar on Expert mode — see
    ExpertModeRenderingTests.test_edit_bars_show_in_standard_mode."""

    def render(self, view_name):
        views = {"v": {"name": view_name, "elements": ["TestPkg::Motor"], "nodes": {},
                       "hiddenEdges": [], "view": None, "options": {}}}
        srv = ServerFixture(views=views)
        try:
            srv.layout_path.write_text(json.dumps(
                {"activeView": "v"}), encoding="utf-8")
            return dump_dom(srv.url)
        finally:
            srv.close()

    def bar(self, dom):
        m = re.search(r'<div id="contextBar"(?: class="([^"]*)")?', dom)
        self.assertIsNotNone(m, "contextBar not found")
        return (m.group(1) or "").split()

    def test_context_view_in_standard_mode_shows_the_bar(self):
        self.assertNotIn("hidden", self.bar(self.render("Context")))

    def test_other_view_hides_the_bar(self):
        self.assertIn("hidden", self.bar(self.render("Logical Architecture")))


class EditBarTests(unittest.TestCase):
    """Spec 0057: every diagram's edit bar is the same toolbar."""

    def test_every_edit_bar_is_the_same_toolbar(self):
        page = VIEWER_HTML.read_text(encoding="utf-8")
        bars = {
            "activityBar": ("Edit activity", ["addLaneBtn", "addActivityBtn"],
                            ["actConnectBtn", "actDecisionBtn", "actForkBtn",
                             "actRenameBtn", "actDeleteBtn"], "activityHint"),
            "stakeholderBar": ("Edit stakeholders", ["shAddBtn", "shNeedBtn"],
                               ["shConnectBtn", "shDisconnectBtn"], "stakeholderHint"),
            "contextBar": ("Edit context", ["addEntityBtn"], [], "contextHint"),
        }
        for bar_id, (label, adds, selects, hint) in bars.items():
            m = re.search(r'<div id="%s"([^>]*)>(.*?)</div>' % bar_id, page, re.S)
            self.assertIsNotNone(m, bar_id)
            attrs, inner = m.group(1), m.group(2)
            self.assertIn('class="editbar hidden"', attrs, bar_id)
            self.assertIn('role="toolbar"', attrs, bar_id)
            self.assertIn('aria-label="%s"' % label, attrs, bar_id)
            ids = re.findall(r'id="([^"]+)"', inner)
            # add buttons, then (when there are any) a divider and the
            # selection buttons, then the hint last
            self.assertEqual(ids, adds + selects + [hint], bar_id)
            if selects:
                sep = inner.index("editbar-sep")
                self.assertLess(inner.index(adds[-1]), sep, bar_id)
                self.assertLess(sep, inner.index(selects[0]), bar_id)
            for sel in selects:
                self.assertRegex(inner, r'id="%s" disabled' % sel)
            self.assertRegex(inner, r'<span id="%s" class="editbar-hint" '
                             r'role="status">' % hint)
        css = page.split("/* One edit bar for every diagram (spec 0057)")[1]
        css = css.split(".editbar.hidden")[0]
        self.assertIn("top: calc(var(--bar) + 10px)", css)
        self.assertIn("left: 50%", css)
        self.assertIn("translateX(-50%)", css)
        self.assertIn(".editbar-hint.bad { color:", page)
        self.assertIn("body.connecting .editbar-hint {", page)
        # no bar keeps its own styling or its own error class
        self.assertNotIn("#contextBar button", page)
        self.assertNotIn('classList.toggle("err"', page)

    @unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
    def test_fit_leaves_room_below_a_shown_edit_bar(self):
        js = viewer_js("function canvasTop()", "const TREE_WIDTH")
        setup = "\n".join([
            "function chromeTop() { return 49; }",
            'document.body.insertAdjacentHTML("beforeend",'
            ' \'<div id="a" class="editbar"></div><div id="b" class="editbar hidden"></div>\');',
            "const a = document.getElementById('a');",
            "a.getClientRects = () => [1];",
            "a.getBoundingClientRect = () => ({ bottom: 101 });",
            js,
            "const shown = canvasTop();",
            "a.classList.add('hidden');",
            "const none = canvasTop();",
        ])
        got = run_js(setup, "({ shown, none })")
        self.assertEqual(got, {"shown": 109, "none": 49})


# ----------------------------------------------------------------------
# Spec 0063: the project is its system part def
# ----------------------------------------------------------------------

from system_explorer import system_element as system_mod  # noqa: E402


class ProjectSystemTests(unittest.TestCase):
    """The project's name is a part def, the description is its doc."""

    def _project(self, root, name="Vaccum Cleaner"):
        library = projects_mod.ProjectLibrary(root)
        info = library.create_empty(name=name)
        return library, info, info["dir"]

    def test_the_name_becomes_a_sysml_name(self):
        self.assertEqual(system_mod.identifier("Vaccum Cleaner"), "VaccumCleaner")
        self.assertEqual(system_mod.identifier("day-care vacuum"), "DayCareVacuum")
        self.assertEqual(system_mod.identifier("3d printer"), "System3dPrinter")
        self.assertEqual(system_mod.identifier("  !! "), "SystemOfInterest")
        # a package or a name the activities write is not taken over
        self.assertEqual(system_mod.identifier("New project"), "NewProjectSystem")
        self.assertEqual(system_mod.identifier("Project"), "ProjectSystem")
        self.assertEqual(system_mod.identifier("context"), "ContextSystem")
        self.assertEqual(system_mod.identifier("Robot", taken={"robot"}), "RobotSystem")

    def test_the_description_is_the_doc_in_the_project_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            _library, _info, folder = self._project(Path(tmp))
            path = system_mod.write_doc(folder, "VaccumCleaner",
                                        "  A robot that {cleans}\n day care rooms. ")
            self.assertEqual(path.name, "Project.sysml")
            model, _ = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            self.assertEqual(system_mod.read_doc(model, "VaccumCleaner"),
                             "A robot that {cleans} day care rooms.")
            # a second edit replaces the doc, and keeps what else is there
            text = path.read_text(encoding="utf-8").replace(
                "    }\n}", "        attribute mass : Real;\n    }\n}")
            path.write_text(text, encoding="utf-8")
            system_mod.write_doc(folder, "VaccumCleaner", "Second.")
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("doc /*"), 1)
            self.assertIn("doc /* Second. */", text)
            self.assertIn("attribute mass : Real;", text)
            # an empty description takes the doc away
            system_mod.write_doc(folder, "VaccumCleaner", "")
            self.assertNotIn("doc /*", path.read_text(encoding="utf-8"))
            with self.assertRaises(system_mod.SystemError_):
                system_mod.write_doc(folder, "VaccumCleaner", "a */ b")
            with self.assertRaises(system_mod.SystemError_):
                system_mod.write_doc(folder, "VaccumCleaner", "x" * 401)
            # a def an activity writes is not edited by hand
            (folder / "stakeholders.sysml").write_text(
                "// Generated from process/stakeholders.yaml\n"
                "package Stakeholders {\n    part def Teacher {\n    }\n}\n",
                encoding="utf-8")
            with self.assertRaises(system_mod.SystemError_):
                system_mod.write_doc(folder, "Teacher", "x")

    def test_rename_changes_identifiers_and_ids_not_prose(self):
        with tempfile.TemporaryDirectory() as tmp:
            library, info, folder = self._project(Path(tmp))
            (folder / "stakeholders.sysml").write_text(
                "// Generated for VaccumCleaner\n"
                "package Stakeholders {\n"
                "    private import Project::*;\n"
                "    part def OperationalContext {\n"
                "        doc /* VaccumCleaner and the people around it. */\n"
                "        part vaccumCleaner : VaccumCleaner;\n"
                "    }\n}\n", encoding="utf-8")
            (folder / "process").mkdir()
            (folder / "process" / "stakeholders.yaml").write_text(
                "system: VaccumCleaner\nstakeholders:\n  - name: Teacher\n"
                "    description: Uses the VaccumCleaner daily\n", encoding="utf-8")
            (folder / "views").mkdir()
            (folder / "views" / "stakeholders.json").write_text(json.dumps({
                "elements": ["Project::VaccumCleaner"],
                "nodes": {"Stakeholders::OperationalContext::vaccumCleaner": {"x": 1}},
            }), encoding="utf-8")
            renamed = library.rename(info["id"], "Robo Vac")
            self.assertEqual(renamed["name"], "Robo Vac")
            self.assertEqual(
                sorted(p.name for p in renamed["files"]),
                ["Project.sysml", "project.json", "stakeholders.json",
                 "stakeholders.sysml", "stakeholders.yaml"])
            text = (folder / "stakeholders.sysml").read_text(encoding="utf-8")
            self.assertIn("part roboVac : RoboVac;", text)
            self.assertIn("doc /* VaccumCleaner and the people around it. */", text)
            self.assertIn("// Generated for VaccumCleaner", text)
            register = (folder / "process" / "stakeholders.yaml").read_text(encoding="utf-8")
            self.assertIn("system: RoboVac\n", register)
            self.assertIn("Uses the VaccumCleaner daily", register)
            view = json.loads((folder / "views" / "stakeholders.json").read_text(encoding="utf-8"))
            self.assertEqual(view["elements"], ["Project::RoboVac"])
            self.assertIn("Stakeholders::OperationalContext::roboVac", view["nodes"])
            model, _ = app_mod.load_folder(folder)
            self.assertEqual(model["warnings"], [])
            self.assertEqual(system_mod.name_of(folder), "RoboVac")
            # a name the model already uses is refused, and nothing changes
            with self.assertRaises(system_mod.SystemError_):
                system_mod.rename(folder, "RoboVac", "OperationalContext")
            self.assertIn("part def RoboVac",
                          (folder / "Project.sysml").read_text(encoding="utf-8"))
            self.assertIn("package Project {",
                          (folder / "Project.sysml").read_text(encoding="utf-8"))
            # the project's name follows to one the model has not taken
            again = library.rename(info["id"], "Operational Context")
            self.assertEqual(again["system"], "OperationalContextSystem")

    def test_a_copied_example_keeps_its_model_on_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = projects_mod.ProjectLibrary(Path(tmp))
            info = library.copy_example()
            self.assertIsNone(system_mod.name_of(info["dir"]))
            renamed = library.rename(info["id"], "Clinic Pump")
            self.assertEqual([p.name for p in renamed["files"]], ["project.json"])

    def test_the_overview_reads_and_writes_the_system_doc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library, info, folder = self._project(root)
            library.default_id = info["id"]
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(root, root / "layout.json", library=library))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = server.server_address[1]
            status, headers, body = _http(port, "GET", "/api/overview")
            self.assertEqual(status, 200, body)
            cookie = _cookie_pair(headers["Set-Cookie"])
            data = json.loads(body)
            self.assertEqual(data["system"],
                             {"name": "VaccumCleaner", "doc": "", "editable": True})
            self.assertEqual(data["summary"], "")
            status, _, body = _http(port, "POST", "/api/overview",
                                    {"op": "describe", "summary": "Cleans day care rooms."},
                                    cookie)
            self.assertEqual(status, 200, body)
            self.assertEqual(json.loads(body)["summary"], "Cleans day care rooms.")
            self.assertIn("doc /* Cleans day care rooms. */",
                          (folder / "Project.sysml").read_text(encoding="utf-8"))
            self.assertFalse((folder / "overview.json").exists())
            status, _, body = _http(port, "POST", "/api/overview",
                                    {"op": "describe", "summary": "bad */ text"}, cookie)
            self.assertEqual(status, 400, body)
            status, _, body = _http(port, "POST", "/api/projects/rename",
                                    {"name": "Robo Vac"}, cookie)
            self.assertEqual(status, 200, body)
            self.assertEqual(json.loads(body)["system"], "RoboVac")
            self.assertTrue(json.loads(body)["modelChanged"])
            status, _, body = _http(port, "GET", "/api/overview", cookie=cookie)
            self.assertEqual(json.loads(body)["system"]["name"], "RoboVac")
            self.assertEqual(json.loads(body)["summary"], "Cleans day care rooms.")

    def test_a_write_that_makes_a_warning_tells_the_assistant(self):
        """Spec 0067 (REQ-ACTV-027): the explorer's new warnings follow the
        tool's result, so the assistant can fix a clash in the same turn."""
        from assistant.tools import run_tool
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "Needs.sysml").write_text(
                "package Needs {\n    requirement def StakeholderNeed;\n"
                "    requirement <'NEED-1'> Pump : StakeholderNeed;\n}\n",
                encoding="utf-8")
            settings = SimpleNamespace(model_folder=folder)
            out = run_tool("add_model_element", {"element_type": "part", "name": "Valve"},
                           settings)
            self.assertNotIn("warns", out)
            out = run_tool("add_model_element", {"element_type": "part", "name": "Pump"},
                           settings)
            self.assertIn("The explorer now warns about the model:", out)
            self.assertIn("ambiguous name 'Pump'", out)
            # a warning that was there before is not repeated
            out = run_tool("add_model_element", {"element_type": "part", "name": "Hose"},
                           settings)
            self.assertNotIn("warns", out)

    def test_the_chat_edits_the_system_and_keeps_to_it(self):
        from assistant.agent import _one_project_rule, TOOLS
        from assistant.tools import run_tool
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            _library, _info, folder = self._project(Path(tmp))
            settings = SimpleNamespace(model_folder=folder, project_name="Vaccum Cleaner")
            self.assertIn("edit_system", {t["function"]["name"] for t in TOOLS})
            self.assertIn("the part def VaccumCleaner", _one_project_rule(settings))
            # a register that names another system is refused
            out = run_tool("context_apply", {"system": "Hoover"}, settings)
            self.assertTrue(out.startswith("Rejected"), out)
            self.assertIn("edit_system", out)
            out = run_tool("edit_system", {"name": "RoboVac",
                                           "description": "Cleans rooms."}, settings)
            self.assertIn("Renamed the system VaccumCleaner to RoboVac", out)
            meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
            self.assertEqual((meta["name"], meta["system"]), ("Robo Vac", "RoboVac"))
            text = (folder / "Project.sysml").read_text(encoding="utf-8")
            self.assertIn("package Project {", text)
            self.assertIn("part def RoboVac {", text)
            self.assertIn("doc /* Cleans rooms. */", text)
            out = run_tool("edit_system", {"name": "not a name"}, settings)
            self.assertTrue(out.startswith("Not written"), out)


def _example_project(folder):
    """A copy of the whole worked example: registers, state, SysML, views."""
    example = Path(__file__).resolve().parents[1] / "methodology" / "example"
    dest = Path(folder) / "project"
    shutil.copytree(example, dest)
    return dest


def _model_nodes(folder):
    model, _paths = app_mod.load_folder(Path(folder))
    return model["nodes"]


def _folder_texts(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
            for p in folder.rglob("*") if p.is_file() and p.suffix in (".sysml", ".yaml", ".json")}


HAND_WRITTEN = """
package Shop {
    part def Pump {
        doc /* Moves the fluid. */
        part valve : Valve;
    }
    part def Valve;
    // part def Valve is mentioned in this comment
}
"""


class ElementEditTests(unittest.TestCase):
    """Spec 0072: the detail sheet edits an element's name and description."""

    @classmethod
    def setUpClass(cls):
        cls.tool = _load_stakeholder_tool()

    def _first_need(self, folder):
        register = self.tool.load_yaml_file(Path(folder) / "process" / "stakeholders.yaml")
        for person in register["stakeholders"]:
            for need in person.get("needs") or []:
                return person, need
        self.fail("the example has no need")

    def _node(self, folder, name, kind=None):
        for n in _model_nodes(folder):
            if n["name"] == name and (kind is None or n["kind"] == kind):
                return n
        self.fail(f"no node {name}")

    def test_need_text_edit_writes_the_register_and_regenerates(self):
        from system_explorer.element_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = _example_project(tmp)
            _person, need = self._first_need(folder)
            node = self._node(folder, need["name"])
            result = apply_edit(folder, {"id": node["id"], "doc": "The pump shall be quiet."})
            self.assertTrue(result["ok"], result)
            self.assertIn("process/stakeholders.yaml", result["changed"])
            self.assertIn("stakeholder_needs.sysml", result["changed"])
            _person, again = self._first_need(folder)
            self.assertEqual(again["text"], "The pump shall be quiet.")
            self.assertIn("The pump shall be quiet.",
                          (folder / "stakeholder_needs.sysml").read_text(encoding="utf-8"))
            # the register keeps its comment header
            self.assertTrue((folder / "process" / "stakeholders.yaml").read_text(
                encoding="utf-8").startswith("# Input for two activities"))
            self.assertEqual(result["id"], node["id"])

    def test_rename_in_register_renames_references_and_view_ids(self):
        from system_explorer.element_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = _example_project(tmp)
            person, _need = self._first_need(folder)
            old = person["name"]
            node = self._node(folder, old, "part def")
            view_before = (folder / "views" / "stakeholders.json").read_text(encoding="utf-8")
            self.assertIn(node["id"], view_before)
            result = apply_edit(folder, {"id": node["id"], "name": "LeadSurgeon"})
            self.assertTrue(result["ok"], result)
            new_id = result["id"]
            self.assertTrue(new_id.endswith("::LeadSurgeon"), new_id)
            self.assertEqual(result["renamed"][node["id"]], new_id)
            names = [p["name"] for p in self.tool.load_yaml_file(
                folder / "process" / "stakeholders.yaml")["stakeholders"]]
            self.assertIn("LeadSurgeon", names)
            self.assertNotIn(old, names)
            # no register and no SysML names the old element any more
            for rel, text in _folder_texts(folder).items():
                register = rel.startswith("process/") and "state" not in rel
                if not (register or rel.endswith(".sysml")):
                    continue
                code = "\n".join(line for line in text.splitlines()
                                 if not line.lstrip().startswith(("#", "//")))
                code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
                self.assertIsNone(re.search(rf"\b{old}\b", code), rel)
            view = json.loads((folder / "views" / "stakeholders.json").read_text(encoding="utf-8"))
            self.assertIn(new_id, view["elements"])
            self.assertNotIn(node["id"], view["elements"])
            model, _ = app_mod.load_folder(folder)
            self.assertEqual(model.get("warnings") or [], [])

    def test_hand_written_element_doc_and_rename(self):
        from system_explorer.element_edit import apply_edit, info
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "shop.sysml").write_text(HAND_WRITTEN, encoding="utf-8")
            (folder / "views").mkdir()
            (folder / "views" / "main.json").write_text(json.dumps({
                "name": "Main", "elements": ["Shop::Pump", "Shop::Valve"],
                "nodes": {"Shop::Valve": {"x": 5, "y": 6}},
                "hiddenEdges": ["typing|Shop::Pump::valve|Shop::Valve|"]}), encoding="utf-8")
            (folder / "layout.json").write_text(json.dumps(
                {"docs": {"Shop::Valve": "valve.pdf"}}), encoding="utf-8")
            got = info(folder, "Shop::Pump")
            self.assertTrue(got["editable"], got)
            self.assertEqual(got["doc"], "Moves the fluid.")
            self.assertEqual(got["source"], "shop.sysml")
            result = apply_edit(folder, {"id": "Shop::Pump", "doc": "Moves saline."})
            self.assertTrue(result["ok"], result)
            text = (folder / "shop.sysml").read_text(encoding="utf-8")
            self.assertIn("doc /* Moves saline. */", text)
            self.assertNotIn("Moves the fluid", text)
            # a def with no body gets one
            result = apply_edit(folder, {"id": "Shop::Valve", "name": "CheckValve",
                                         "doc": "Lets fluid one way."})
            self.assertTrue(result["ok"], result)
            text = (folder / "shop.sysml").read_text(encoding="utf-8")
            self.assertIn("part def CheckValve {", text)
            self.assertIn("doc /* Lets fluid one way. */", text)
            self.assertIn("part valve : CheckValve;", text)
            self.assertIn("// part def Valve is mentioned in this comment", text)
            self.assertEqual(result["renamed"], {"Shop::Valve": "Shop::CheckValve"})
            view = json.loads((folder / "views" / "main.json").read_text(encoding="utf-8"))
            self.assertEqual(view["elements"], ["Shop::Pump", "Shop::CheckValve"])
            self.assertEqual(view["nodes"], {"Shop::CheckValve": {"x": 5, "y": 6}})
            self.assertEqual(view["hiddenEdges"], ["typing|Shop::Pump::valve|Shop::CheckValve|"])
            layout = json.loads((folder / "layout.json").read_text(encoding="utf-8"))
            self.assertEqual(layout["docs"], {"Shop::CheckValve": "valve.pdf"})
            names = {f["name"] for f in result["files"]}
            self.assertEqual(names, {"shop.sysml", "views/main.json", "layout.json"})

    def test_refusals_write_nothing(self):
        from system_explorer.element_edit import apply_edit
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "shop.sysml").write_text(HAND_WRITTEN, encoding="utf-8")
            before = _folder_texts(folder)
            for body, words in (
                ({"id": "Shop::Pump", "name": "bad name"}, "not a SysML name"),
                ({"id": "Shop::Pump", "name": "Valve"}, "already has an element"),
                ({"id": "Shop::Pump", "doc": "a */ b"}, "/*"),
                ({"id": "Shop::Pump", "doc": "x" * 2001}, "longer"),
                ({"id": "Shop::Nope", "doc": "x"}, "no element"),
                ({"id": "Shop::Pump", "doc": "Moves the fluid."}, "No change"),
            ):
                result = apply_edit(folder, body)
                self.assertFalse(result["ok"], body)
                self.assertIn(words, result["error"])
            self.assertEqual(_folder_texts(folder), before)

    def test_info_reads_the_register_value(self):
        from system_explorer.element_edit import info
        with tempfile.TemporaryDirectory() as tmp:
            folder = _example_project(tmp)
            _person, need = self._first_need(folder)
            node = self._node(folder, need["name"])
            got = info(folder, node["id"])
            self.assertTrue(got["editable"], got)
            self.assertEqual(got["source"], "process/stakeholders.yaml")
            self.assertEqual(got["doc"], " ".join(need["text"].split()))
            self.assertEqual(got["name"], need["name"])

    def test_restore_files_accepts_views_and_layout(self):
        from system_explorer.model_edit import restore_files
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            result = restore_files(folder, [
                {"name": "views/main.json", "text": "{}"},
                {"name": "layout.json", "text": "{}"},
            ])
            self.assertTrue(result["ok"], result)
            self.assertTrue((folder / "views" / "main.json").is_file())
            for bad in ("views/../x.json", "views/Main.json", "other.json"):
                self.assertFalse(restore_files(folder, [{"name": bad, "text": "{}"}])["ok"], bad)

    def test_element_info_and_edit_over_http(self):
        with ServerFixture() as srv:
            got = json.loads(srv.get("/api/element?id=" + urllib.request.quote("TestPkg::Reqs::Fast")))
            self.assertTrue(got["editable"], got)
            self.assertEqual(got["doc"], "Robot shall be fast.")
            out = json.loads(srv.post("/api/model/edit", {
                "action": "edit_element", "id": "TestPkg::Reqs::Fast",
                "doc": "Robot shall be very fast."}))
            self.assertTrue(out["ok"], out)
            self.assertEqual(out["changed"], ["model.sysml"])
            self.assertIn("Robot shall be very fast.",
                          srv.model_path.read_text(encoding="utf-8"))
            model = json.loads(srv.get("/api/model"))
            fast = next(n for n in model["nodes"] if n["id"] == "TestPkg::Reqs::Fast")
            self.assertEqual(fast["doc"], "Robot shall be very fast.")
            missing = json.loads(srv.get("/api/element?id=Nope"))
            self.assertFalse(missing["editable"])


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class DetailSheetEditTests(unittest.TestCase):
    """Spec 0072: the sheet's Edit button and the page's id move."""

    SHEET_DOM = (
        '<aside id="sheet"><button id="editSheet" hidden></button>'
        '<h2 id="sheetName"></h2><p id="sheetKind"></p><p id="sheetDoc"></p>'
        '<a id="docLink"></a></aside>'
    )

    def _run(self, editable, expr):
        js = viewer_js(
            "// ------------------------------------------------------- detail sheet",
            "// ------------------------------------------------------- detail sheet end")
        setup = "\n".join([
            'document.body.insertAdjacentHTML("beforeend", '
            + json.dumps(self.SHEET_DOM) + ");",
            "let model = " + json.dumps({
                "nodes": [{"id": "P::Motor", "name": "Motor", "kind": "part def",
                           "doc": "Spins."}], "edges": []}) + ";",
            "let layout = { docs: {} };",
            "let nodes = {};",
            "function selectNode() {}",
            "function centerOn() {}",
            f"function overviewEditable() {{ return {json.dumps(editable)}; }}",
            js,
            "showSheet('P::Motor');",
        ])
        return run_js(setup, expr)

    def test_sheet_has_an_edit_button(self):
        got = self._run(True, "({ hidden: document.getElementById('editSheet').hidden,"
                              " id: sheetId })")
        self.assertFalse(got["hidden"])
        self.assertEqual(got["id"], "P::Motor")
        got = self._run(False, "({ hidden: document.getElementById('editSheet').hidden })")
        self.assertTrue(got["hidden"])

    def test_remap_moves_ids_keys_and_hidden_edges(self):
        got = self._run(True, "remapIds({ elements: ['P::A', 'P::B'], nodes: { 'P::A': 1 },"
                              " hiddenEdges: ['typing|P::A|P::B|'] }, { 'P::A': 'P::C' })")
        self.assertEqual(got, {"elements": ["P::C", "P::B"], "nodes": {"P::C": 1},
                               "hiddenEdges": ["typing|P::C|P::B|"]})


@unittest.skipUnless(shutil.which("git"), "git not found; skipping cloud tests")
class EditLeaseTests(unittest.TestCase):
    """One editor at a time on a hosted project (spec 0101)."""

    def setUp(self):
        app_mod.edit_leases.clear()
        app_mod.edit_leases.now = time.monotonic
        self._lease_env = {
            name: os.environ.get(name)
            for name in ("LEASE_TTL_SECONDS", "LEASE_IDLE_SECONDS")
        }
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.bare = root / "remote.git"
        _git(root, "init", "-q", "--bare", "-b", "main", str(self.bare))
        seed = root / "seed"
        _git(root, "clone", "-q", str(self.bare), str(seed))
        (seed / "CoolSpineSystemContext.sysml").write_text(
            "package CoolSpine {}", encoding="utf-8")
        _git(seed, "add", "-A")
        _git(seed, "commit", "-q", "-m", "seed")
        _git(seed, "push", "-q", "origin", "HEAD:main")
        self.work = root / "work"
        self.sync = cloud_mod.GitSync(
            str(self.bare), self.work, "main", pull_interval=0, async_push=False)
        self.sync.clone_or_update()
        self.library = projects_mod.ProjectLibrary(self.work)
        self.auth = _stub_auth()
        ctx = cloud_mod.CloudContext(self.sync, self.auth, self.work)
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.work, self.work / "layout.json", ctx, library=self.library),
        )
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        app_mod.edit_leases.now = time.monotonic
        app_mod.edit_leases.clear()
        for name, value in self._lease_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, body=None, cookie=None):
        return _http(self.port, method, path, body, cookie)

    def sign_in(self, code="alice"):
        held = f"{cloud_mod.STATE_COOKIE}=abc"
        status, headers, body = self.request(
            "GET", f"/auth/callback?code={code}&state=abc", cookie=held)
        self.assertEqual(status, 302, body)
        jar = {}
        for raw in headers.get_all("Set-Cookie"):
            name, _, value = _cookie_pair(raw).partition("=")
            if value:
                jar[name] = value
            else:
                jar.pop(name, None)
        return "; ".join(f"{name}={value}" for name, value in jar.items())

    def open_project(self, code="alice", name="Ward"):
        session = self.sign_in(code)
        status, headers, body = self.request(
            "POST", "/api/projects", {"name": name}, session)
        self.assertEqual(status, 200, body)
        created = json.loads(body)
        project = _cookie_pair([
            c for c in headers.get_all("Set-Cookie")
            if c.startswith(projects_mod.PROJECT_COOKIE + "=")
        ][0])
        return session + "; " + project, created["id"]

    def as_user(self, code, holder_cookie):
        return self.sign_in(code) + "; " + self._project_part(holder_cookie)

    def _project_part(self, cookie):
        for part in cookie.split("; "):
            if part.startswith(projects_mod.PROJECT_COOKIE + "="):
                return part
        self.fail("no project cookie in " + cookie)

    def folder(self, project_id):
        return self.work / "projects" / project_id

    def lease(self, cookie, action, project=None):
        body = {"action": action}
        if project:
            body["project"] = project
        status, _, raw = self.request("POST", "/api/projects/lease", body, cookie)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def post_layout(self, cookie, marker, revision="omit"):
        body = {"docs": {"marker": marker}, "treeOpen": True}
        if revision != "omit":
            body["modelRevision"] = revision
        return self.request("POST", "/api/layout", body, cookie)

    def test_the_first_person_acquires_and_a_second_is_told_who(self):
        alice, _project_id = self.open_project()
        got = self.lease(alice, "acquire")
        self.assertTrue(got["enforced"])
        self.assertTrue(got["editing"])
        self.assertEqual(got["holder"], "alice")
        self.assertEqual(got["holderName"], "Alice")
        self.assertFalse(got["available"])
        again = self.lease(alice, "acquire")
        self.assertTrue(again["editing"])
        other_tab = self.as_user("alice", alice)
        self.assertTrue(self.lease(other_tab, "acquire")["editing"])
        bob = self.as_user("bob", alice)
        watched = self.lease(bob, "acquire")
        self.assertFalse(watched["editing"])
        self.assertFalse(watched["available"])
        self.assertEqual(watched["holderName"], "Alice")
        self.assertEqual(watched["holder"], "alice")

    def test_heartbeat_keeps_the_lease_and_silence_expires_it(self):
        os.environ["LEASE_TTL_SECONDS"] = "30"
        os.environ["LEASE_IDLE_SECONDS"] = "900"
        clock = {"t": 1000.0}
        app_mod.edit_leases.now = lambda: clock["t"]
        alice, _project_id = self.open_project()
        bob = self.as_user("bob", alice)
        got = self.lease(alice, "acquire")
        self.assertTrue(got["editing"])
        clock["t"] = 1020
        kept = self.lease(alice, "heartbeat")
        self.assertTrue(kept["editing"])
        self.assertFalse(kept["lost"])
        clock["t"] = 1040
        reader = self.lease(bob, "heartbeat")
        self.assertFalse(reader["editing"])
        self.assertEqual(reader["holderName"], "Alice")
        clock["t"] = 1051
        lost = self.lease(alice, "heartbeat")
        self.assertTrue(lost["lost"])
        self.assertFalse(lost["editing"])
        self.assertTrue(lost["available"])
        self.assertIn("away", lost["notice"].lower())
        self.assertFalse(self.lease(alice, "heartbeat")["lost"])
        taken = self.lease(bob, "acquire")
        self.assertTrue(taken["editing"])
        self.assertEqual(taken["holderName"], "Bob")

    def test_an_idle_editor_loses_the_lease_while_the_page_is_open(self):
        os.environ["LEASE_TTL_SECONDS"] = "1000"
        os.environ["LEASE_IDLE_SECONDS"] = "100"
        clock = {"t": 0.0}
        app_mod.edit_leases.now = lambda: clock["t"]
        alice, _project_id = self.open_project()
        self.assertTrue(self.lease(alice, "acquire")["editing"])
        clock["t"] = 90
        self.assertTrue(self.lease(alice, "heartbeat")["editing"])
        clock["t"] = 110
        lost = self.lease(alice, "heartbeat")
        self.assertTrue(lost["lost"])
        self.assertFalse(lost["editing"])
        self.assertTrue(lost["available"])
        self.assertIn("stopped editing", lost["notice"])

    def test_leaving_releases_the_lease_and_a_reader_does_not(self):
        alice, project_id = self.open_project()
        bob = self.as_user("bob", alice)
        self.assertTrue(self.lease(alice, "acquire")["editing"])
        released = self.lease(bob, "release", project_id)
        self.assertFalse(released["editing"])
        self.assertEqual(self.lease(alice, "heartbeat")["holderName"], "Alice")
        self.assertTrue(self.lease(alice, "heartbeat")["editing"])
        gone = self.lease(alice, "release", project_id)
        self.assertFalse(gone["editing"])
        self.assertTrue(gone["available"])
        watching = self.lease(bob, "heartbeat")
        self.assertFalse(watching["editing"])
        self.assertTrue(watching["available"])
        self.assertFalse(watching["lost"])
        self.assertTrue(self.lease(bob, "acquire")["editing"])

    def test_takeover_moves_the_lease_and_the_editor_hears_on_heartbeat(self):
        alice, project_id = self.open_project()
        bob = self.as_user("bob", alice)
        self.assertTrue(self.lease(alice, "acquire")["editing"])
        taken = self.lease(bob, "takeover")
        self.assertTrue(taken["editing"])
        self.assertEqual(taken["holderName"], "Bob")
        heard = self.lease(alice, "heartbeat")
        self.assertTrue(heard["lost"])
        self.assertFalse(heard["editing"])
        self.assertIn("Bob", heard["notice"])
        self.assertIn("took over", heard["notice"])
        self.assertFalse(self.lease(alice, "heartbeat")["lost"])
        status, _, body = self.post_layout(alice, "from-alice")
        self.assertEqual(status, 409, body)
        self.assertIn("Bob is editing", body)
        self.assertTrue(json.loads(body)["lease"])
        layout = self.folder(project_id) / "layout.json"
        before = layout.read_text(encoding="utf-8") if layout.exists() else ""
        status, _, body = self.post_layout(bob, "from-bob")
        self.assertEqual(status, 200, body)
        self.assertIn("from-bob", layout.read_text(encoding="utf-8"))
        status, _, body = self.post_layout(alice, "again")
        self.assertEqual(status, 409, body)
        self.assertIn("from-bob", layout.read_text(encoding="utf-8"))
        self.assertNotEqual(before, layout.read_text(encoding="utf-8"))

    def test_a_write_without_the_lease_is_refused(self):
        alice, project_id = self.open_project()
        bob = self.as_user("bob", alice)
        self.assertTrue(self.lease(alice, "acquire")["editing"])
        status, _, body = self.post_layout(alice, "kept")
        self.assertEqual(status, 200, body)
        layout = self.folder(project_id) / "layout.json"
        kept = layout.read_bytes()
        status, _, body = self.post_layout(bob, "stolen")
        self.assertEqual(status, 409, body)
        refused = json.loads(body)
        self.assertIn("Alice is editing", refused["error"])
        self.assertIn("view it", refused["error"])
        self.assertTrue(refused["lease"])
        self.assertEqual(layout.read_bytes(), kept)
        status, _, body = self.request(
            "POST", "/api/projects/rename", {"name": "Other Name"}, bob)
        self.assertEqual(status, 409, body)
        self.assertIn("is editing", body)
        status, _, listed = self.request("GET", "/api/projects", cookie=alice)
        self.assertEqual(json.loads(listed)["current"]["name"], "Ward")
        status, _, body = self.request(
            "POST", "/api/overview",
            {"op": "baseline", "name": "Review"}, bob)
        self.assertEqual(status, 409, body)
        baselines = self.folder(project_id) / "baselines"
        self.assertFalse(baselines.exists())
        status, _, body = self.request(
            "POST", "/api/chat",
            {"messages": [{"role": "user", "content": "Add a part"}],
             "project": project_id},
            bob)
        self.assertEqual(status, 409, body)
        chat = json.loads(body)
        self.assertIn("Alice is editing", chat["error"])
        self.assertEqual(chat["messages"], [])
        self.assertEqual(layout.read_bytes(), kept)

    def test_a_stale_model_revision_cannot_overwrite(self):
        alice, project_id = self.open_project()
        self.assertTrue(self.lease(alice, "acquire")["editing"])
        status, _, body = self.request("GET", "/api/model", cookie=alice)
        self.assertEqual(status, 200, body)
        opened = json.loads(body)["modelRevision"]
        self.assertEqual(opened, app_mod.model_revision(self.folder(project_id)))
        status, _, body = self.request(
            "POST", "/api/projects/presence", {"name": "Pat"}, alice)
        self.assertEqual(status, 200, body)
        status, _, body = self.request("GET", "/api/model", cookie=alice)
        self.assertEqual(json.loads(body)["modelRevision"], opened)
        status, _, body = self.post_layout(alice, "first")
        self.assertEqual(status, 200, body)
        current = json.loads(body)["modelRevision"]
        self.assertNotEqual(current, opened)
        layout = self.folder(project_id) / "layout.json"
        status, _, body = self.post_layout(alice, "stale", opened)
        self.assertEqual(status, 409, body)
        stale = json.loads(body)
        self.assertTrue(stale["stale"])
        self.assertIn("older copy", stale["error"])
        self.assertEqual(stale["modelRevision"], current)
        self.assertIn("first", layout.read_text(encoding="utf-8"))
        self.assertNotIn("stale", layout.read_text(encoding="utf-8"))
        status, _, body = self.post_layout(alice, "second", current)
        self.assertEqual(status, 200, body)
        self.assertIn("second", layout.read_text(encoding="utf-8"))
        status, _, body = self.post_layout(alice, "third")
        self.assertEqual(status, 200, body)
        self.assertIn("third", layout.read_text(encoding="utf-8"))

    def test_a_password_is_checked_before_the_lease(self):
        alice, project_id = self.open_project(name="Locked Ward")
        env = "PROJECT_PASSWORD_" + project_id.upper().replace("-", "_")
        os.environ[env] = "dummy-secret"
        try:
            status, headers, body = self.request(
                "POST", "/api/projects/open", {"id": project_id},
                self.sign_in("alice"))
            self.assertEqual(status, 200, body)
            self.assertTrue(json.loads(body)["locked"])
            project = _cookie_pair([
                c for c in headers.get_all("Set-Cookie")
                if c.startswith(projects_mod.PROJECT_COOKIE + "=")
            ][0])
            locked = self.sign_in("alice") + "; " + project
            status, _, body = self.request(
                "POST", "/api/projects/lease", {"action": "acquire"}, locked)
            self.assertEqual(status, 403, body)
            self.assertTrue(json.loads(body)["locked"])
            self.assertNotIn(project_id, app_mod.edit_leases._rows)
            status, good_headers, body = self.request(
                "POST", "/api/projects/unlock",
                {"password": "dummy-secret"}, locked)
            self.assertEqual(status, 200, body)
            new_session = _cookie_pair([
                c for c in good_headers.get_all("Set-Cookie")
                if c.startswith(cloud_mod.SESSION_COOKIE + "=")
            ][0])
            unlocked = new_session + "; " + project
            got = self.lease(unlocked, "acquire")
            self.assertTrue(got["editing"])
            self.assertEqual(got["holderName"], "Alice")
            bob_locked = self.sign_in("bob") + "; " + project
            status, _, body = self.request(
                "POST", "/api/projects/lease", {"action": "acquire"}, bob_locked)
            self.assertEqual(status, 403, body)
            status, bob_headers, body = self.request(
                "POST", "/api/projects/unlock",
                {"password": "dummy-secret"}, bob_locked)
            self.assertEqual(status, 200, body)
            bob_session = _cookie_pair([
                c for c in bob_headers.get_all("Set-Cookie")
                if c.startswith(cloud_mod.SESSION_COOKIE + "=")
            ][0])
            bob = bob_session + "; " + project
            watched = self.lease(bob, "acquire")
            self.assertFalse(watched["editing"])
            self.assertEqual(watched["holderName"], "Alice")
            status, _, body = self.post_layout(bob, "nope")
            self.assertEqual(status, 409, body)
            self.assertIn("Alice is editing", body)
        finally:
            os.environ.pop(env, None)

    def test_a_guest_name_is_the_name_on_the_lease(self):
        _alice, _project_id = self.open_project()
        project = self._project_part(_alice)
        guest = (
            f"{cloud_mod.SESSION_COOKIE}={self.auth.make_guest_session('Anna')}"
            f"; {project}"
        )
        got = self.lease(guest, "acquire")
        self.assertTrue(got["editing"])
        self.assertEqual(got["holderName"], "Anna")
        self.assertEqual(got["holder"], "guest:anna")


class EditLeasePageTests(unittest.TestCase):
    """The banner markup, the blueprint, and local mode. No git remote."""

    def test_blank_or_invalid_lease_times_use_the_defaults(self):
        saved = {
            name: os.environ.get(name)
            for name in ("LEASE_TTL_SECONDS", "LEASE_IDLE_SECONDS")
        }
        try:
            os.environ["LEASE_TTL_SECONDS"] = "nope"
            os.environ["LEASE_IDLE_SECONDS"] = "0"
            self.assertEqual(app_mod.edit_leases._ttl(), 60)
            self.assertEqual(app_mod.edit_leases._idle(), 900)
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_the_page_ships_the_editing_banner(self):
        page = VIEWER_HTML.read_text(encoding="utf-8")
        self.assertIn('id="leaseBanner"', page)
        self.assertIn("is editing — view only", page)
        self.assertIn(">Start editing<", page)
        self.assertIn(">Take over<", page)
        panel = (SRC / "system_explorer" / "assistant_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("assistantSetViewOnly", panel)
        self.assertIn("View only — the chat cannot change the model", panel)

    def test_render_blueprint_sets_the_lease_times(self):
        text = Path(__file__).resolve().parents[1].joinpath(
            "render.yaml").read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]

        def value_of(key):
            idx = lines.index(f"- key: {key}")
            return lines[idx + 1]

        self.assertEqual(value_of("LEASE_TTL_SECONDS"), 'value: "60"')
        self.assertEqual(value_of("LEASE_IDLE_SECONDS"), 'value: "900"')

    def test_a_local_server_does_not_enforce_a_lease(self):
        srv = ServerFixture()
        try:
            port = srv.server.server_address[1]
            status, _, body = _http(
                port, "POST", "/api/projects/lease", {"action": "acquire"})
            self.assertEqual(status, 200, body)
            payload = json.loads(body)
            self.assertFalse(payload["enforced"])
            self.assertTrue(payload["editing"])
            model = json.loads(srv.get("/api/model"))
            base = model["modelRevision"]
            self.assertTrue(base)
            status, _, body = _http(
                port, "POST", "/api/layout",
                {"docs": {"marker": "first"}, "modelRevision": base})
            self.assertEqual(status, 200, body)
            saved = json.loads(body)
            self.assertNotEqual(saved["modelRevision"], base)
            status, _, body = _http(
                port, "POST", "/api/layout",
                {"docs": {"marker": "stale"}, "modelRevision": base})
            self.assertEqual(status, 409, body)
            refused = json.loads(body)
            self.assertTrue(refused["stale"])
            self.assertIn("older copy", refused["error"])
            on_disk = json.loads(srv.layout_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["docs"]["marker"], "first")
            page = srv.get("/")
            self.assertIn('id="leaseBanner"', page)
        finally:
            srv.close()


@unittest.skipUnless(EDGE, "Microsoft Edge not found; skipping rendering tests")
class EditLeaseBannerTests(unittest.TestCase):
    def test_the_banner_names_the_editor_and_offers_take_over(self):
        js = viewer_js("// LEASE BANNER", "// LEASE BANNER END")
        setup = js + """
let leaseState = {enforced: false, editing: true};
document.body.insertAdjacentHTML('afterbegin',
  '<div id="leaseBanner" class="hidden"><span id="leaseText"></span>'
  + '<button id="leaseStart" hidden>Start editing</button>'
  + '<button id="leaseTake" hidden>Take over</button></div>');
"""
        got = run_js(setup, """(() => {
  leaseState = {enforced: true, editing: false};
  renderLeaseBanner({enforced: true, editing: false, available: false, holderName: "Alice"});
  const held = {
    text: document.getElementById("leaseText").textContent,
    hidden: document.getElementById("leaseBanner").classList.contains("hidden"),
    start: document.getElementById("leaseStart").hidden,
    take: document.getElementById("leaseTake").hidden,
    viewOnly: viewOnly()
  };
  renderLeaseBanner({enforced: true, editing: false, available: true, holderName: ""});
  const free = {
    text: document.getElementById("leaseText").textContent,
    start: document.getElementById("leaseStart").hidden,
    take: document.getElementById("leaseTake").hidden
  };
  leaseState = {enforced: true, editing: true};
  renderLeaseBanner({enforced: true, editing: true, holderName: "Alice"});
  const mine = {
    hidden: document.getElementById("leaseBanner").classList.contains("hidden"),
    viewOnly: viewOnly()
  };
  leaseState = {enforced: false, editing: true};
  renderLeaseBanner({enforced: false, editing: true});
  const local = {
    hidden: document.getElementById("leaseBanner").classList.contains("hidden"),
    viewOnly: viewOnly()
  };
  return {held: held, free: free, mine: mine, local: local};
})()""")
        self.assertEqual(got["held"]["text"], "Alice is editing — view only")
        self.assertFalse(got["held"]["hidden"])
        self.assertTrue(got["held"]["start"])
        self.assertFalse(got["held"]["take"])
        self.assertTrue(got["held"]["viewOnly"])
        self.assertEqual(got["free"]["text"], "No one is editing this project.")
        self.assertFalse(got["free"]["start"])
        self.assertTrue(got["free"]["take"])
        self.assertTrue(got["mine"]["hidden"])
        self.assertFalse(got["mine"]["viewOnly"])
        self.assertTrue(got["local"]["hidden"])
        self.assertFalse(got["local"]["viewOnly"])


if __name__ == "__main__":
    unittest.main()
