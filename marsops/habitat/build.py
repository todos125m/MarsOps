"""Generate an original 6-person configuration from scenario parameters."""

import json
from pathlib import Path

from lxml import etree as ET


def read_profile(path="scenarios/mars6.json"):
    return json.loads(Path(path).read_text())


def build(c):
    if len(c["crew"]) != 6 or len({p[0] for p in c["crew"]}) != 6:
        raise ValueError("Six unique crew required")
    if sum(row[1] for row in c["schedule"]) != 24 or any(
        h <= 0 or i < 0 for _, h, i in c["schedule"]
    ):
        raise ValueError("Expected 24 model hours")
    if (
        sum(c["zones_m3"].values()) != c["volume_m3"]
        or min(c["zones_m3"].values()) <= 0
    ):
        raise ValueError("Zone volumes inconsistent")
    ns = "http://www.traclabs.com/biosim"
    root = ET.Element(
        f"{{{ns}}}biosim",
        nsmap={None: ns, "xsi": "http://www.w3.org/2001/XMLSchema-instance"},
    )

    def add(parent, tag, **attrs):
        return ET.SubElement(
            parent, f"{{{ns}}}{tag}", **{k: str(v) for k, v in attrs.items()}
        )

    def mod(parent, tag, name, **attrs):
        return add(parent, tag, moduleName=name, **attrs)

    def store(parent, tag, name, cap, level=0):
        if not 0 <= level <= cap:
            raise ValueError(name)
        return mod(parent, tag, name, capacity=cap, level=level)

    def port(node, tag, target, amount, limit=None):
        attr = "inputs" if tag.endswith("Consumer") else "outputs"
        add(
            node,
            tag,
            **{attr: target},
            desiredFlowRates=amount,
            maxFlowRates=limit if limit is not None else amount,
        )

    def power(node, w, cap=None):
        port(node, "powerConsumer", "Bus", w, cap)

    add(
        root,
        "Globals",
        driverStutterLength=0,
        crewsToWatch="Crew",
        runTillCrewDeath="false",
        tickLength=1,
        startPaused="true",
    )
    sim = add(root, "SimBioModules")
    env = mod(
        add(sim, "environment"),
        "SimEnvironment",
        "Cabin",
        initialVolume=1000 * c["volume_m3"],
        dayLength=24,
    )
    add(
        env,
        "percentageInitialization",
        totalPressure=101.325,
        o2Percentage=0.207,
        co2Percentage=0.0005,
        nitrogenPercentage=0.7795,
        waterPercentage=0.013,
        otherPercentage=0,
    )
    air = add(sim, "air")
    store(air, "CO2Store", "Carbon", 20000)
    store(air, "H2Store", "Hydrogen", 40000)
    oxygen = c["oxygen_mol"]
    for key in ["working", "reserve"]:
        store(air, "O2Store", key, oxygen["capacity"], oxygen[key])
    scrub = mod(air, "VCCR", "Scrubber", implementation="LINEAR")
    power(scrub, 1350)
    port(scrub, "airConsumer", "Cabin", 8500)
    port(scrub, "airProducer", "Cabin", 8500)
    port(scrub, "CO2Producer", "Carbon", 200)
    for name in ["OGS_A", "OGS_B"]:
        gen = mod(air, "OGS", name)
        power(gen, 215, 900)
        port(gen, "potableWaterConsumer", "Potable", 2)
        port(gen, "O2Producer", "working", 25)
        port(gen, "H2Producer", "Hydrogen", 50)
    fw = add(sim, "framework")
    for key in ["working", "reserve"]:
        injector = mod(fw, "Injector", "Feed_" + key)
        port(injector, "O2Consumer", key, 6.6 if key == "working" else 0, 24)
        port(injector, "O2Producer", "Cabin", 24)
    water = add(sim, "water")
    store(water, "PotableWaterStore", "Potable", c["water_L"] * 1.25, c["water_L"])
    for kind in ["Dirty", "Grey"]:
        store(water, kind + "WaterStore", kind, 2000, 12)
    rs = mod(water, "WaterRS", "Recycler", implementation="LINEAR")
    power(rs, 1200)
    port(rs, "dirtyWaterConsumer", "Dirty", 10)
    port(rs, "greyWaterConsumer", "Grey", 10)
    port(rs, "potableWaterProducer", "Potable", 10)
    grid = add(sim, "power")
    store(grid, "PowerStore", "Bus", c["bus_buffer"], c["bus_buffer"] * 0.75)
    source = mod(
        grid,
        "PowerPS",
        "Source",
        generationType="NUCLEAR",
        upperPowerGeneration=c["source_W"],
    )
    port(source, "powerProducer", "Bus", c["source_W"])
    food = add(sim, "food")
    store(food, "FoodStore", "Food", c["food_kg"], c["food_kg"])
    store(food, "BiomassStore", "Biomass", 200)
    plants = mod(food, "BiomassPS", "Soy", autoHarvestAndReplant="true")
    add(plants, "shelf", cropArea=c["crop_area_m2"], cropType="SOYBEAN")
    power(plants, 1520)
    for tag, target, rate in [
        ("potableWaterConsumer", "Potable", 2),
        ("greyWaterConsumer", "Grey", 2),
        ("airConsumer", "Cabin", 0),
        ("dirtyWaterProducer", "Dirty", 10),
        ("biomassProducer", "Biomass", 10),
        ("airProducer", "Cabin", 0),
    ]:
        port(plants, tag, target, rate)
    store(add(sim, "waste"), "DryWasteStore", "Waste", 1000)
    group = mod(add(sim, "crew"), "CrewGroup", "Crew")
    for tag, target, rate in [
        ("potableWaterConsumer", "Potable", 20),
        ("airConsumer", "Cabin", 0),
        ("foodConsumer", "Food", 10),
        ("dirtyWaterProducer", "Dirty", 20),
        ("greyWaterProducer", "Grey", 20),
        ("airProducer", "Cabin", 0),
        ("dryWasteProducer", "Waste", 10),
    ]:
        port(group, tag, target, rate)
    for name, role, age, sex, weight in c["crew"]:
        person = add(group, "crewPerson", name=name, age=age, sex=sex, weight=weight)
        schedule = add(person, "schedule")
        for task, hours, intensity in c["schedule"]:
            add(schedule, "activity", name=task, length=hours, intensity=intensity)
    return ET.tostring(root, pretty_print=True, encoding="UTF-8", xml_declaration=True)


if __name__ == "__main__":
    Path("scenarios/mars6.biosim").write_bytes(build(read_profile()))
