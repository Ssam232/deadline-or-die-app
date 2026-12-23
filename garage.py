"""
🔧 The garage: real upgrade names, what each one actually does, and per-chassis tuning limits.
Every level is a mini car lesson — read it while you spend coins you earned.
"""
from __future__ import annotations

UPGRADES = {
    "engine": [
        ("Cold-air intake + exhaust", "Lets the engine breathe: denser, cooler air in and less back-pressure out. "
                                      "Small power gain, big sound gain."),
        ("Header + ECU tune", "Re-maps fuel and ignition timing to match the new airflow. This is where most "
                              "bolt-on power actually comes from."),
        ("VTEC cams", "Honda's VTEC switches to a high-lift cam profile at high rpm — more valve lift lets in more "
                      "air, so you get power up top. Yes, it kicks in."),
        ("Individual throttle bodies", "One throttle per cylinder: razor-sharp throttle response and that intake howl."),
        ("Built motor", "Forged pistons and rods so the engine survives more rpm and boost. On its own it adds "
                        "strength, not power — it's what makes the next mod safe."),
        ("Dry-sump oiling", "Oil lives in a separate tank and a pump scavenges it from the engine, so hard cornering "
                            "can't slosh it away from the pickup — and with no deep sump the engine can sit lower."),
        ("Race engine + hybrid boost", "An electric motor fills in torque out of slow corners while the engine is still "
                                       "building revs. Energy harvested under braking gets deployed on the exit."),
        ('Works engine', "The maker's own development engine: lighter internals, tighter tolerances and thousands of dyno hours on its calibration, so it makes its power and keeps making it for a whole race."),
    ],
    "tires": [
        ("Sport street tires", "Softer rubber = more grip, faster wear. Tires are the only part of the car "
                               "touching the road — the best mod per dollar."),
        ("200-treadwear track tires", "The treadwear number hints at compound hardness. Lower = stickier, "
                                      "shorter life."),
        ("Lightweight forged wheels", "Less unsprung and rotating mass: the suspension reacts faster and the "
                                      "engine spins the wheels up easier."),
        ("R-compound semi-slicks", "Almost no tread, so more rubber on the road. Needs heat to work and is "
                                   "sketchy in the rain."),
        ("Race slicks + center-lock", "Zero tread, maximum grip. A center-lock wheel has one big nut for fast "
                                      "pit stops."),
        ("Magnesium race wheels", "Even lighter than forged aluminum. Less rotating mass means quicker acceleration "
                                  "and braking — the wheel is a flywheel you have to spin up every time."),
        ("Prototype slicks + tyre warmers", "Race tyres only grip inside a narrow temperature window. Electric "
                                           "blankets bring them up to temperature before the car leaves the pits."),
        ('Bespoke development tyres', "A compound and carcass built for this one car's weight and downforce, so the tyre runs in its ideal temperature window instead of a generic one."),
    ],
    "aero": [
        ("Front lip", "Limits how much air goes under the nose — less front lift at speed."),
        ("Side skirts + rear lip", "Seals the sides so the low-pressure air under the car stays there: "
                                   "a little downforce, a little less drag."),
        ("Canards + ducktail", "Canards (dive planes) add front downforce and spin up vortices that help seal "
                               "the floor. Aero balance front-to-rear matters as much as the total."),
        ("Swan-neck GT wing", "Mounted from above so the wing's underside — the side doing most of the work — "
                              "stays clean. Downforce = grip in fast corners, paid for with drag."),
        ("Full aero + diffuser", "The diffuser lets air under the rear expand and speed up, dropping its "
                                 "pressure — the car gets sucked to the track."),
        ("Underbody venturi tunnels", "Shaped tunnels under the car squeeze the air and speed it up, dropping its "
                                      "pressure: ground-effect downforce with very little drag."),
        ("Prototype aero + shark fin", "The tall fin on a prototype's engine cover keeps it stable when it's sliding "
                                       "sideways, and helps stop the car from lifting off if it spins at speed."),
        ('Wind-tunnel works aero', 'Every surface shaped together in a scale-model wind tunnel and CFD, so the wing, floor and bodywork work as one system instead of part by part.'),
    ],
    "brakes": [
        ("Performance pads", "Pads rated for higher temperatures so they don't fade after repeated hard stops."),
        ("Braided lines + race fluid", "Steel-braided lines don't balloon under pressure and high-boiling fluid "
                                       "avoids a soft pedal. Better feel, same stopping power."),
        ("Big brake kit", "Larger rotors give more leverage and more mass to soak up heat; multi-piston calipers "
                          "clamp the pad evenly."),
        ("Two-piece floating rotors", "Aluminum hat + iron ring: lighter, and the ring can expand with heat "
                                      "instead of warping."),
        ("Carbon-ceramic brakes", "Massive heat tolerance and very light — endurance-racing and hypercar tech."),
        ("Carbon-carbon discs", "Discs and pads made of carbon: they only work properly when they're very hot, "
                                "and then they stop harder and lighter than anything else."),
        ("Brake-by-wire + regen blending", "A computer splits each stop between the hybrid's regenerative braking and "
                                           "the friction brakes, so the pedal feels the same however much is being harvested."),
        ('Works brake package + cooling', 'Ducts, calipers and discs designed as one system: the brakes stay in their temperature window for a whole stint, so the pedal feels the same on lap 1 and lap 40.'),
    ],
    "turbo": [
        ("Small turbo kit", "A turbo uses exhaust energy to spin a compressor that crams in more air. "
                            "Small turbo = quick spool, little lag."),
        ("Boost controller", "More boost pressure = more air = more power, held steady so it doesn't over-boost."),
        ("Front-mount intercooler", "Compressing air heats it, and hot air is less dense. The intercooler cools it "
                                    "back down so you keep the gains."),
        ("Bigger turbo + anti-lag", "More top-end power. Anti-lag keeps the turbo spinning off-throttle — "
                                    "that's where the pops and flames come from."),
        ("Race turbo + E85", "Ethanol resists knock and cools the intake charge, so the engine can take far "
                             "more boost."),
        ("Twin-scroll turbo", "Keeps the exhaust pulses from different cylinders apart on the way into the turbine, "
                              "so it spools faster with less lag."),
        ("Hot-V twin turbo", "Turbos mounted inside the V of the engine: a shorter exhaust path for quicker response "
                             "and a lower, more compact package."),
        ('Electrically assisted turbo', "A motor on the turbo shaft spins it up before the exhaust can (no lag), then generates electricity when there's spare exhaust energy."),
    ],
    "weight": [
        ("Light battery + rear seats out", "Less mass to accelerate, brake and turn. Power-to-weight beats raw power."),
        ("Carbon roof", "Mass up high hurts most: it raises the center of gravity and adds body roll."),
        ("Buckets + tow hooks", "Light seats that hold you in place make your inputs precise. Tow hooks: "
                                "mandatory at most tracks."),
        ("Roll cage", "Safety plus chassis stiffness — a stiff shell lets the suspension do the work."),
        ("Polycarbonate + carbon panels", "The full race diet. Every kilo removed helps everywhere at once."),
        ("Carbon tub", "A one-piece carbon-fibre safety cell: stiffer and lighter than a steel shell, and it "
                       "protects the driver in a crash."),
        ("Ballast placement", "Race cars are often built under the weight limit, then ballast is bolted in low down "
                              "exactly where the engineers want it — weight becomes a tuning tool."),
        ('Works chassis', "A factory-built chassis with every bracket and fixing optimised: lighter and stiffer, so the suspension, not the car's flex, decides how it handles."),
    ],
}

PART_INFO = {
    "engine": ("Engine", "🔥", 6), "tires": ("Wheels & tires", "🛞", 5), "aero": ("Aero", "🌀", 4),
    "brakes": ("Brakes", "🛑", 4), "turbo": ("Forced induction", "💨", 5), "weight": ("Weight reduction", "🪶", 4),
}

# How far each chassis can be tuned, plus a real fact about the car.
CHASSIS = {
    "civic_si": (3, "Si was Honda's sporty trim: a revvier engine and tighter chassis in an everyday car — the classic "
                    "first Honda build."),
    "integra_r": (4, "Often called one of the best-handling front-wheel-drive cars ever made; Honda hand-finished "
                     "parts of its engine."),
    "s2000": (4, "Its 2.0-litre four revved to 9,000 rpm and made around 120 hp per litre — no turbo. Front-mid "
                 "engine and rear-wheel drive for near 50/50 balance."),
    "ctr": (5, "Turbocharged front-wheel drive with a limited-slip differential, which keeps the inside wheel from "
               "spinning out of corners."),
    "nsx": (6, "Mid-engine with an all-aluminum body — rare for a road car in its day. Ayrton Senna gave feedback "
               "during development."),
    "nsx_s": (6, "A hybrid: twin-turbo V6 in the middle plus electric motors driving the front wheels, so it can "
                 "pull itself out of corners."),
    "nsx_gt3": (7, "A customer race car. GT3 series use Balance of Performance — weight and power tweaks so very "
                   "different cars can race wheel-to-wheel."),
    # ── Acura: slotted into the ladder by real performance; the GT3 Evo22 and ARX-06 tune to L8 ──
    "rsx": (3, "Its K-series engine has i-VTEC: on top of VTEC's two cam profiles, VTC continuously shifts the intake "
               "cam's timing, so you get low-rpm torque and a high-rpm rush."),
    "tsx": (3, "Double-wishbone front suspension keeps the tyre more upright as the car leans, so the contact patch "
               "stays flat on the road through a corner — rare in a family sedan."),
    "integra_s": (5, "A liftback: a sedan's profile, but the whole rear glass lifts with the hatch. The Type S shares "
                     "its turbocharged 2.0 with the Civic Type R and only comes with a manual."),
    "tlx_aspec": (4, "Its 3.5-litre V6 has Variable Cylinder Management, which shuts down three cylinders when you "
                     "cruise to save fuel and wakes them the instant you ask for power."),
    "tlx_s": (5, "SH-AWD (Super Handling All-Wheel Drive) can send more torque to the outside rear wheel, which "
                 "pushes the car's nose into the corner instead of just adding traction."),
    "acura_nsx": (6, "A mid-engine twin-turbo V6 hybrid with three electric motors: one helping the engine, two "
                     "driving the front wheels and torque-vectoring them. Built in Ohio."),
    "nsx_evo22": (8, "An 'Evo' is a mid-life update kit the series approves: teams can't invent their own parts on a "
                     "customer GT3 car, so improvements arrive as a homologated package."),
    "crx": (3, "Under 900 kg. Light cars need less power, brake later and wear tyres less: the cheapest speed "
                "there is."),
    "s660": (3, "A kei car: Japanese rules cap engine size at 660 cc and the body's footprint, so the fun has to "
                 "come from balance. The engine sits behind the seats."),
    "prelude": (4, "ATTS (Active Torque Transfer System) shifts torque between the front wheels, an early cousin of "
                   "SH-AWD: it helps a front-drive car turn in instead of plowing wide."),
    "legend": (4, "Acura was the first Japanese luxury brand (1986); the Legend was its flagship, and its V6 sat "
                  "lengthways in a front-drive car to keep the balance even."),
    "ctr_tcr": (7, "TCR is a touring-car formula built on production cars: teams buy a homologated kit, and Balance "
                   "of Performance keeps brands even. It's where many drivers learn to race wheel-to-wheel."),
    "arx05": (8, "A DPi prototype: a shared chassis (from an approved constructor) with the maker's engine and "
                 "styling. It won three straight IMSA championships before the hybrid ARX-06 replaced it."),
    "arx06": (8, "An LMDh prototype: the chassis comes from an approved constructor and the hybrid system is a spec "
                 "part shared by every car, while the maker supplies the engine and bodywork."),
    # the rest of the paddock: same rules, same caps for the same kind of car
    "mx5": (3, "The best-selling two-seat sports car ever made. Small engine, low weight, rear-wheel drive: proof "
               "that balance beats power on a twisty road."),
    "gr86": (4, "A boxer (flat-four) engine sits low in the chassis, which lowers the centre of gravity and helps "
                "the car change direction."),
    "wrx_sti": (5, "A turbocharged flat-four with symmetrical all-wheel drive, developed through years of rallying."),
    "evo9": (5, "Built to homologate a rally car: a turbo four, all-wheel drive, and an active centre differential "
                "that shuffles torque between the axles."),
    "nissan_z": (5, "A twin-turbo V6 up front driving the rear wheels: the long-hood sports-car layout in its "
                    "simplest form."),
    "supra": (5, "A turbocharged straight-six: six cylinders in a line are naturally balanced, which is why the "
                 "layout is so smooth."),
    "gtr": (6, "A twin-turbo V6 with an all-wheel-drive system that can send drive forward when the rears slip. Its "
               "gearbox sits at the back for weight balance."),
    "z06": (6, "Its V8 uses a flat-plane crankshaft, like a race engine: lighter and quicker to rev, at the cost of "
               "more vibration."),
    "gt3rs": (6, "Rear-engined: the weight over the driven wheels gives huge traction out of corners. The wing and "
                 "underbody make real downforce at speed."),
    "m4_gt3": (7, "GT3 cars are balanced against each other by the rule-makers (Balance of Performance), so a "
                  "front-engine car can race a mid-engine one fairly."),
    "911_gt3r": (7, "The customer GT3 car: sold to private teams, who race it in the same class as factory-backed "
                    "entries."),
    "vseries_r": (8, "An LMDh prototype: a spec hybrid system and a chassis from an approved constructor, with the "
                     "maker's own engine and bodywork."),
    "p963": (8, "An LMDh prototype built to race at both Le Mans and Daytona under one rule set."),
}


# 🧬 Character: every car is better at some things than others, from how it's built (an AWD turbo puts power down,
# a featherweight brakes late, a big GT carries its weight). Strong parts pay ×STRONG, the weak one ×WEAK, so the
# same parts feel different in different cars, and a car that suits a track's character beats a faster one that doesn't.
STRONG, WEAK = 1.25, 0.8
CHARACTER = {
    "civic_si": ("tires weight", "turbo"), "crx": ("weight brakes", "engine"), "mx5": ("weight tires", "engine"),
    "tsx": ("brakes engine", "aero"), "s660": ("weight tires", "engine"), "rsx": ("engine tires", "turbo"),
    "integra_r": ("engine weight", "turbo"), "gr86": ("tires weight", "turbo"), "prelude": ("tires aero", "weight"),
    "legend": ("engine brakes", "weight"), "s2000": ("engine aero", "turbo"), "wrx_sti": ("turbo tires", "weight"),
    "evo9": ("turbo tires", "weight"), "integra_s": ("turbo tires", "aero"), "nissan_z": ("turbo engine", "weight"),
    "ctr": ("turbo aero", "weight"), "supra": ("turbo engine", "weight"), "tlx_s": ("turbo tires", "weight"), "tlx_aspec": ("engine tires", "weight"),
    "nsx": ("weight brakes", "turbo"), "gtr": ("turbo tires", "weight"), "acura_nsx": ("tires turbo", "weight"),
    "z06": ("engine aero", "tires"), "nsx_s": ("weight aero", "turbo"), "gt3rs": ("aero tires", "turbo"),
    "ctr_tcr": ("brakes tires", "engine"), "nsx_gt3": ("aero brakes", "weight"), "m4_gt3": ("engine brakes", "weight"),
    "911_gt3r": ("tires brakes", "aero"), "nsx_evo22": ("aero engine", "weight"), "arx05": ("aero engine", "turbo"),
    "vseries_r": ("engine aero", "brakes"), "p963": ("aero brakes", "tires"), "arx06": ("aero turbo", "weight"),
}


def character(model_id: str) -> dict:
    """Part → multiplier for this car (1.0 for the parts it's neither good nor bad at)."""
    strong, weak = CHARACTER.get(model_id, ("", ""))
    out = {k: 1.0 for k in PART_INFO}
    out.update({k: STRONG for k in strong.split()})
    out.update({k: WEAK for k in weak.split()})
    return out


# 📈 Parts pay more in a better chassis: the same turbo makes more of an engine built for it. Without this, every
# car that tunes to the same level ended up within a few points of each other and buying up the ladder barely
# mattered. Scale = (base / 50) ** 0.4: a Civic gets 0.91 of a part's worth, an Integra R 1.0, a Supra 1.18,
# an NSX 1.24, a GT3 car 1.42, a prototype about 1.7.
def chassis_scale(base: float) -> float:
    return (base / 50) ** 0.4


def cap(model_id: str) -> int:
    return CHASSIS.get(model_id, (3, ""))[0]


def part_cap(model_id: str, part: str) -> int:
    """🔩 How far this part can be tuned on this chassis: the chassis level, one higher for the parts the car is
    built around (its 💪 strengths) and one lower for its weak spot. A Supra's turbo goes to L5, its weight to L3."""
    strong, weak = CHARACTER.get(model_id, ("", ""))
    c = cap(model_id) + (1 if part in strong.split() else -1 if part in weak.split() else 0)
    return max(1, min(8, c))


def part_caps(model_id: str) -> dict:
    return {k: part_cap(model_id, k) for k in PART_INFO}


def effective(parts: dict, model_id: str) -> dict:
    return {k: min(int(parts.get(k, 0)), part_cap(model_id, k)) for k in PART_INFO}


def next_upgrade(part: str, level: int) -> tuple[str, str] | None:
    lst = UPGRADES[part]
    return lst[level] if level < len(lst) else None


def installed(part: str, level: int) -> str:
    return "Stock" if level == 0 else UPGRADES[part][level - 1][0]
