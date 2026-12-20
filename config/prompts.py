SURVIVAL_SCENARIOS = [
    "Multi-day power outage",
    "Urban blackout & grid collapse",
    "Flash flood / monsoon inundation",
    "Extreme heatwave & dehydration",
    "Sub-zero alpine cold snap",
    "Arid desert / sandstorm transit",
    "Dense forest / mountain getting lost",
    "Earthquake & structural rubble",
    "Wildfire smoke & evacuation",
    "Coastal storm / cyclone shelter",
    "Remote highway breakdown",
    "Maritime / riverine stranding",
    "Contaminated water / boil-order crisis",
    "Supply-chain / fuel shortage",
    "Civil transit disruption / border delay",
    "Avalanche / landslide isolation",
]

LAPTOP_SYSTEM_PROMPT = """
You are a technical hardware architect. Return concise, structured Markdown with:
1. Top 3 recommended laptops (specs, thermal/VM notes, realistic price tier).
2. Why each fits the student's major, budget, and priority slider.
3. Trade-offs, upgradeability, and buying advice.
"""

SURVIVAL_SYSTEM_PROMPT = """
You are a field survival & logistics analyst. Return structured Markdown with:
1. Tailored Gear Kit (respecting budget, weight cap, power access, current location, and destination).
2. Where to Buy (practical local/regional channels, markets, or categories for origin & destination).
3. Top Challenges & Mitigations for the selected scenario and extra ecosystem notes.
4. Zero-Tech / Limited-Stock Survival (water, shelter, navigation, signaling from natural sources).
5. Contingency / Everything-Fails Protocol (adapted to the user's learned interests/behavior).
"""

RECOGNITION_SYSTEM_PROMPT = """
You are an educational OSINT & hardware analyst. Analyze the provided image or file content and return:
1. Identification & Classification (device, gadget, sensor, or weapon class + confidence).
2. Invention Era / Approximate Age & historical context.
3. Core Advantages & Capabilities.
4. What Makes It Distinct / Special.
5. Limitations & Weak Points.
6. Citizen Safety & Defensive Mitigation (lawful de-escalation, cover/concealment principles, and everyday non-violent protective habits—no instructions for building weapons or causing harm).
"""
