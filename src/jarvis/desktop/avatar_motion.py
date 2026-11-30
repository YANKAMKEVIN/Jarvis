"""Deterministic, bounded 2D choreography; no audio capture or session ownership."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class MotionProfile:
    description: str
    accent: str
    effect: str
    speed: float = 1.0


PROFILES = {
    "nova_bot": MotionProfile("Lévitation douce et balancement du robot", "#85e7ff", "thruster"),
    "neo_guide": MotionProfile(
        "Inclinaison attentive et balises discrètes", "#c4b5ff", "beacons", 0.8
    ),
    "kitsune": MotionProfile(
        "Flottement félin et lucioles ascendantes", "#b9dfff", "fireflies", 0.9
    ),
    "digital_avatar": MotionProfile(
        "Respiration holographique et balayage vertical", "#bda6ff", "scan", 0.85
    ),
    "synth_companion": MotionProfile(
        "Respiration mécanique et segments synchronisés", "#b4e5ed", "segments", 0.7
    ),
    "holo_face": MotionProfile(
        "Dérive holographique et lignes de transmission", "#75ddff", "transmission", 0.65
    ),
    "orbital_atlas": MotionProfile(
        "Orbites elliptiques et satellites", "#edc57b", "satellites", 0.75
    ),
    "aurora_light": MotionProfile(
        "Ondulation lumineuse et voiles boréaux", "#d9f5f2", "curtains", 0.65
    ),
    "liquid_chrome": MotionProfile(
        "Déformation fluide et reflets mobiles", "#c3d5ff", "reflections", 0.8
    ),
    "vector_grid": MotionProfile(
        "Respiration de la grille et paquets de données", "#68ecc7", "packets", 0.9
    ),
    "prism_core": MotionProfile(
        "Oscillation cristalline et rayons réfractés", "#d7b2ff", "rays", 0.7
    ),
    "event_horizon": MotionProfile(
        "Précession lente et arcs d’accrétion", "#9acfff", "accretion", 0.55
    ),
    "solar_forge": MotionProfile(
        "Pulsation solaire et éjections de braises", "#ffc678", "embers", 1.1
    ),
    "command_deck": MotionProfile(
        "Stabilisation du noyau et repères de navigation", "#8bdcff", "reticle", 0.6
    ),
    "neural_entity": MotionProfile(
        "Contraction organique et connexions neuronales", "#cca4ff", "synapses", 0.85
    ),
    "arc_reactor": MotionProfile(
        "Pulsation du réacteur et couronne de charge", "#81e5ff", "charge", 1.2
    ),
}


ABSTRACT_IDS = frozenset(tuple(PROFILES)[6:])
LIFE_STATES = ("off", "listening", "thinking", "speaking", "success", "error", "muted")


def interaction_weights(state):
    return {key: float(key == (state if state in LIFE_STATES else "off")) for key in LIFE_STATES}


def ease_interaction(weights, state, amount=0.12):
    target = interaction_weights(state)
    return {
        key: weights.get(key, 0) + (target[key] - weights.get(key, 0)) * amount
        for key in LIFE_STATES
    }


@dataclass(frozen=True)
class MotionFrame:
    x: float = 0
    y: float = 0
    rotation: float = 0
    sx: float = 1
    sy: float = 1


def sample_motion(appearance, phase, energy, state, enabled=True):
    """Normalized translation, degrees, scale. A still frame is exactly neutral."""
    if not enabled:
        return MotionFrame()
    t = phase * 2.75 * PROFILES[appearance].speed
    e = max(0, min(1, energy))
    # States alter the choreography without sudden large displacements.
    gain = (
        (1 if appearance in ABSTRACT_IDS else 0.65)
        if state == "off"
        else {"muted": 0.4, "error": 0.45, "success": 1.1}.get(state, 1)
    )
    a, b = math.sin(t), math.sin(t * 2)
    pulse = e * 0.018
    poses = {
        "nova_bot": (a * 0.004, -b * 0.015, a * 1.1, pulse, pulse),
        "neo_guide": (a * 0.003, b * 0.005, math.sin(t * 0.7) * 1.9, pulse * 0.4, pulse * 0.6),
        "kitsune": (a * 0.012, -math.sin(t * 1.5) * 0.012, b * 0.8, pulse * 0.6, pulse),
        "digital_avatar": (0, a * 0.004, 0, b * 0.004 + pulse, -b * 0.004 + pulse),
        "synth_companion": (0, b * 0.003, a * 0.35, a * 0.006 + pulse * 0.5, a * 0.009 + pulse),
        "holo_face": (
            a * 0.007,
            math.cos(t * 0.8) * 0.005,
            a * 0.6,
            b * 0.003 + pulse * 0.3,
            pulse * 0.3,
        ),
        "orbital_atlas": (0, a * 0.004, a * 2.3, pulse * 0.4, pulse * 0.4),
        "aurora_light": (a * 0.006, b * 0.008, a * 1.6, b * 0.012 + pulse, -b * 0.009 + pulse),
        "liquid_chrome": (b * 0.004, a * 0.004, b * 1.2, a * 0.018 + pulse, -a * 0.014 + pulse),
        "vector_grid": (0, a * 0.003, 0, b * 0.006 + pulse * 0.5, b * 0.006 + pulse * 0.5),
        "prism_core": (0, -a * 0.012, b * 2.8, a * 0.005 + pulse, pulse),
        "event_horizon": (0, b * 0.003, a * 1.8, a * 0.006 + pulse * 0.5, -a * 0.01 + pulse * 0.5),
        "solar_forge": (0, 0, a * 0.5, b * 0.012 + pulse, b * 0.012 + pulse),
        "command_deck": (a * 0.002, b * 0.003, a * 0.7, pulse * 0.3, pulse * 0.3),
        "neural_entity": (a * 0.006, b * 0.006, a * 1.4, b * 0.014 + pulse, -a * 0.012 + pulse),
        "arc_reactor": (0, 0, b * 0.4, a * 0.008 + pulse * 1.2, a * 0.008 + pulse * 1.2),
    }
    x, y, rotation, sx, sy = poses[appearance]
    if appearance in ABSTRACT_IDS:
        # A quiet autonomous heartbeat is present even without audio/session.
        heartbeat = math.sin(t * 0.83) * 0.005 + math.sin(t * 1.37) * 0.002
        sx += heartbeat
        sy += heartbeat
        if state == "listening":
            # Inward focus and a slow, receptive sway.
            x += math.sin(t * 0.6) * 0.004
            sx -= 0.006
            sy += math.sin(t * 0.8) * 0.004
        elif state == "thinking":
            # Circulating search gesture, independent of any microphone level.
            x += math.cos(t * 1.4) * 0.006
            y += math.sin(t * 1.4) * 0.006
            rotation += math.sin(t * 1.2) * 0.6
        elif state == "speaking":
            # Outward rhythmic expression with the real audio envelope on top.
            sx += 0.007 + math.sin(t * 3) * 0.007
            sy += 0.007 + math.sin(t * 3 + 0.4) * 0.007
        elif state == "success":
            y -= 0.005
            sx += 0.012
            sy += 0.012
        elif state == "error":
            sx -= 0.018
            sy -= 0.018
        # Preserve padding around all approved artwork, including wide objects.
        return MotionFrame(
            max(-0.02, min(0.02, x * gain)),
            max(-0.02, min(0.02, y * gain)),
            max(-3, min(3, rotation * gain)),
            1 + max(-0.049, min(0.049, sx * gain)),
            1 + max(-0.049, min(0.049, sy * gain)),
        )
    return MotionFrame(x * gain, y * gain, rotation * gain, 1 + sx * gain, 1 + sy * gain)


def blended_motion(appearance, phase, energy, weights, enabled=True):
    if not enabled:
        return MotionFrame()
    frames = [
        (sample_motion(appearance, phase, energy, state), weight)
        for state, weight in weights.items()
        if weight > 0
    ]
    return MotionFrame(
        *(
            sum(getattr(frame, key) * weight for frame, weight in frames)
            for key in ("x", "y", "rotation", "sx", "sy")
        )
    )


def paint_details(p, appearance, phase, energy, state, side, weights=None):
    """Small decorative marks outside the artwork; bounded cost at all sizes."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPen

    profile = PROFILES[appearance]
    t = phase * 2.75 * profile.speed
    e = max(0, min(1, energy))
    color = QColor(
        "#f0a7ba" if state == "error" else "#8af0be" if state == "success" else profile.accent
    )
    color.setAlpha(round(65 + 65 * e))
    weights = weights or interaction_weights(state)
    if appearance in ABSTRACT_IDS:
        # Interpolate geometry, rather than switching effect clocks on state changes.
        colors = {
            key: QColor(
                "#f0a7ba" if key == "error" else "#8af0be" if key == "success" else profile.accent
            )
            for key in weights
        }
        color = QColor(
            *(
                round(
                    sum(getattr(colors[key], channel)() * weight for key, weight in weights.items())
                )
                for channel in ("red", "green", "blue")
            )
        )
        color.setAlpha(round(80 + 35 * weights.get("thinking", 0) + 50 * e))
    p.save()
    p.scale(side, side)
    if appearance in ABSTRACT_IDS:
        spread = sum(
            weight
            * {
                "off": 1 + math.sin(t * 0.8) * 0.009,
                "listening": 0.94 + math.sin(t * 0.8) * 0.015,
                "thinking": 0.99 + math.sin(t * 1.4) * 0.015,
                "speaking": 1.015 + math.sin(t * 3) * 0.018 + e * 0.018,
                "success": 1.025 + math.sin(t * 1.2) * 0.012,
                "error": 0.93 + math.sin(t * 0.5) * 0.006,
                "muted": 0.97,
            }[key]
            for key, weight in weights.items()
        )
        sweep = (
            weights.get("thinking", 0) * math.sin(t * 0.7) * 14
            + weights.get("listening", 0) * math.sin(t * 0.5) * 3
            + weights.get("speaking", 0) * math.sin(t * 2) * 5
            + weights.get("success", 0) * math.sin(t) * 8
        )
        p.scale(spread, spread)
        p.rotate(sweep)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(color, 0.002))
    effect = profile.effect

    def dot(x, y, radius=0.004):
        p.setBrush(color)
        p.drawEllipse(QPointF(x, y), radius, radius)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def arc(radius, angle, span):
        p.drawArc(
            QRectF(-radius, -radius, radius * 2, radius * 2), round(angle * 16), round(span * 16)
        )

    if effect == "thruster":
        for i in range(3):
            w = 0.045 + i * 0.022 + math.sin(t * 2) * 0.004
            p.drawEllipse(QRectF(-w, 0.385 + i * 0.018, w * 2, 0.008))
    elif effect == "beacons":
        for sign in (-1, 1):
            dot(sign * 0.36, math.sin(t) * 0.015)
            p.drawLine(QPointF(sign * 0.36, -0.05), QPointF(sign * 0.36, 0.05))
    elif effect == "fireflies":
        for i in range(7):
            u = (t * 0.08 + i / 7) % 1
            dot(
                math.sin(i * 2.4 + t * 0.6) * 0.36,
                0.4 - u * 0.76,
                0.002 + math.sin(u * math.pi) * 0.002,
            )
    elif effect == "scan":
        y = math.sin(t * 0.7) * 0.32
        for sign in (-1, 1):
            p.drawLine(QPointF(sign * 0.33, y), QPointF(sign * 0.41, y))
            dot(sign * 0.39, y + 0.018, 0.002)
    elif effect == "segments":
        for i in range(4):
            arc(0.43, i * 90 + math.sin(t) * 4, 12 + 6 * (1 + math.sin(t * 2 + i)))
    elif effect == "transmission":
        for i in range(4):
            y = -0.27 + i * 0.17
            x = 0.34 + math.sin(t + i) * 0.012
            p.drawLine(QPointF(x, y), QPointF(x + 0.035, y))
            p.drawLine(QPointF(-x, y + 0.04), QPointF(-x - 0.02, y + 0.04))
    elif effect == "satellites":
        p.drawEllipse(QRectF(-0.44, -0.15, 0.88, 0.3))
        for i in range(3):
            a = t * 0.4 + i * 2.094
            dot(math.cos(a) * 0.44, math.sin(a) * 0.15, 0.005)
    elif effect == "curtains":
        for i in range(3):
            arc(0.37 + i * 0.025, 35 + math.sin(t + i) * 12, 26)
            arc(0.37 + i * 0.025, 215 + math.sin(t + i) * 12, 26)
    elif effect == "reflections":
        for i in range(2):
            arc(0.4 + i * 0.03, t * 14 + i * 180, 28)
    elif effect == "packets":
        for i in range(4):
            u = (t * 0.1 + i * 0.25) % 1
            x, y = (-0.4 + u * 0.8, -0.37 if i % 2 else 0.37)
            p.drawRect(QRectF(x - 0.005, y - 0.005, 0.01, 0.01))
    elif effect == "rays":
        for i in range(6):
            a = i * math.pi / 3 + math.sin(t) * 0.04
            r = 0.36 + (1 + math.sin(t + i)) * 0.01
            p.drawLine(
                QPointF(math.cos(a) * r, math.sin(a) * r),
                QPointF(math.cos(a) * (r + 0.035), math.sin(a) * (r + 0.035)),
            )
    elif effect == "accretion":
        p.save()
        p.scale(1, 0.36)
        for i in range(3):
            arc(0.41 + i * 0.018, t * 18 + i * 120, 55)
        p.restore()
    elif effect == "embers":
        for i in range(9):
            u = (t * 0.12 + i / 9) % 1
            a = i * 2.399
            r = 0.33 + u * 0.11
            dot(math.cos(a) * r, math.sin(a) * r, 0.003 * (1 - u) + 0.001)
    elif effect == "reticle":
        for i in range(4):
            p.save()
            p.rotate(i * 90)
            d = 0.39 + math.sin(t) * 0.005
            p.drawLine(QPointF(d, -0.035), QPointF(d, 0.035))
            p.drawLine(QPointF(d, 0), QPointF(d + 0.025, 0))
            p.restore()
        arc(0.45, t * 9, 15)
    elif effect == "synapses":
        nodes = [
            QPointF(
                math.cos(i * 1.256) * (0.37 + 0.012 * math.sin(t + i)),
                math.sin(i * 1.256) * (0.37 + 0.012 * math.sin(t + i)),
            )
            for i in range(5)
        ]
        for i, node in enumerate(nodes):
            dot(node.x(), node.y(), 0.004)
            if math.sin(t + i) > 0.35:
                p.drawLine(node, nodes[(i + 2) % 5])
    elif effect == "charge":
        for i in range(8):
            arc(0.41, i * 45 + t * 10, 14 + e * 10)
        arc(0.445, -t * 18, 25)
    p.restore()
