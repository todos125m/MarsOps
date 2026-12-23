import math
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from lxml import etree

from .exceptions import ScenarioError


@dataclass(frozen=True)
class Scenario:
    xml: bytes
    hours: float

    @property
    def digest(self):
        return sha256(self.xml).hexdigest()


def load_scenario(path: str | Path) -> Scenario:
    return parse_scenario(Path(path).read_bytes())


def parse_scenario(xml: bytes) -> Scenario:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(xml, parser)
        if root.getroottree().docinfo.doctype:
            raise ScenarioError("DTD not allowed")
        if etree.QName(root).localname != "biosim":
            raise ScenarioError("Expected biosim root")
        nodes = root.findall("{*}Globals")
        if len(nodes) != 1 or root.find("{*}SimBioModules") is None:
            raise ScenarioError("Expected one Globals and a SimBioModules element")
        g = nodes[0]
        hours = float(g.get("tickLength", "1"))
        if not math.isfinite(hours) or hours <= 0:
            raise ScenarioError("tickLength must be positive and finite")
        g.set("startPaused", "true")
        return Scenario(
            etree.tostring(root, encoding="UTF-8", xml_declaration=True), hours
        )
    except (etree.XMLSyntaxError, ValueError) as exc:
        raise ScenarioError(str(exc)) from exc


def with_schedule(
    scenario: Scenario, person: str, activities: list[tuple[str, int, int]]
) -> Scenario:
    """Replace one person's regular activities in a new scenario, preserving the original."""
    root = etree.fromstring(parse_scenario(scenario.xml).xml)
    matches = [p for p in root.iter("{*}crewPerson") if p.get("name") == person]
    if len(matches) != 1 or not activities:
        raise ScenarioError("Expected one matching person and at least one activity")
    schedule = matches[0].find("{*}schedule")
    if schedule is None:
        raise ScenarioError("No existing schedule")
    ns = etree.QName(schedule).namespace
    schedule.clear()
    for name, hours, intensity in activities:
        if (
            not isinstance(name, str)
            or not name.strip()
            or name.upper() == "EVA"
            or type(hours) is not int
            or hours < 1
            or type(intensity) is not int
            or intensity < 0
        ):
            raise ScenarioError(
                "Expected regular activity, positive whole hours, nonnegative intensity"
            )
        etree.SubElement(
            schedule,
            etree.QName(ns, "activity"),
            name=name,
            length=str(hours),
            intensity=str(intensity),
        )
    return parse_scenario(etree.tostring(root))
