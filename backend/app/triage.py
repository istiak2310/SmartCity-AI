"""Small English-language baseline for civic issue classification."""

import math
import re
from collections import Counter
from functools import lru_cache

MODEL_VERSION = "civic-text-nb-v1"

# Synthetic examples for the five civic categories supported by the report form.
TRAINING_EXAMPLES = {
    "Road damage": (
        "pothole in the road damaged asphalt unsafe traffic",
        "large potholes cracked pavement road surface",
        "road damaged after rain holes in street",
        "uneven carriageway broken asphalt dangerous for vehicles",
        "collapsed road surface deep hole near intersection",
        "cracks and bumps along the highway pavement",
        "damaged road outside school needs resurfacing",
        "pothole causing motorcycles to swerve",
        "broken footpath pavement cracked sidewalk",
        "road erosion and damaged asphalt after storm",
    ),
    "Garbage or waste": (
        "overflowing garbage bin rubbish scattered on street",
        "waste collection missed trash piling up",
        "illegal dumping of household garbage",
        "plastic litter and rubbish near park",
        "uncollected solid waste overflowing container",
        "trash bags abandoned beside road",
        "bad smell from accumulated garbage",
        "public waste bin full of litter",
        "refuse collection needed at dumping site",
        "garbage heap blocking pedestrian path",
    ),
    "Water leak": (
        "broken water pipe leaking drinking water",
        "water supply pipeline burst flooding road",
        "water leaking from underground main",
        "broken valve spilling tap water",
        "persistent water leak beside pavement",
        "damaged pipe wasting clean water",
        "water main rupture causing puddles",
        "leaking public tap needs repair",
        "burst pipe spraying water into street",
        "continuous water leakage from supply connection",
    ),
    "Blocked drain": (
        "blocked drain causing standing rainwater",
        "clogged drainage channel overflowing after rain",
        "stormwater drain blocked with debris",
        "sewer blockage causing wastewater overflow",
        "drainage ditch obstructed by sediment",
        "waterlogged street due to clogged drain",
        "blocked culvert preventing runoff",
        "sewage overflowing from blocked sewer",
        "drains clogged and rainwater unable to flow",
        "drain grate blocked by leaves and debris",
    ),
    "Broken streetlight": (
        "broken streetlight not working at night",
        "street lamp flickering on the road",
        "streetlights switched off after dark",
        "faulty street lighting pole outside school",
        "public lamp broken bulb needs replacement",
        "street light burned out intersection dark",
        "streetlight damaged after storm",
        "dark street due to failed lighting fixture",
        "street lamp electrical fault no illumination",
        "streetlights flicker and go out every evening",
    ),
}

STOP_WORDS = {
    "a", "an", "the", "at", "in", "on", "of", "to", "and", "or", "is", "are",
    "was", "were", "it", "this", "that", "there", "for", "with", "from", "near",
    "my", "our", "please", "need", "needs", "i", "we", "after", "due",
}


def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z]+", text.lower()) if word not in STOP_WORDS]


@lru_cache(maxsize=1)
def train_model() -> tuple[dict[str, Counter], set[str]]:
    counts = {
        category: Counter(word for example in examples for word in tokenize(example))
        for category, examples in TRAINING_EXAMPLES.items()
    }
    vocabulary = set().union(*(counter.keys() for counter in counts.values()))
    return counts, vocabulary


def classify_text(title: str, description: str) -> dict:
    counts, vocabulary = train_model()
    # Treat repeated terms once so repetitions cannot inflate the score.
    words = set(tokenize(f"{title} {description}")) & vocabulary
    if not words:
        return {"category": None, "score": None, "model_version": MODEL_VERSION}

    log_scores = {}
    for category, counter in counts.items():
        denominator = sum(counter.values()) + len(vocabulary)
        log_scores[category] = sum(math.log((counter[word] + 1) / denominator) for word in words)
    maximum = max(log_scores.values())
    probabilities = {category: math.exp(score - maximum) for category, score in log_scores.items()}
    total = sum(probabilities.values())
    ranked = sorted(
        ((category, weight / total) for category, weight in probabilities.items()),
        key=lambda prediction: prediction[1],
        reverse=True,
    )
    category, score = ranked[0]
    if score < 0.60 or score - ranked[1][1] < 0.20:
        category = None
    return {"category": category, "score": round(score, 3), "model_version": MODEL_VERSION}


def summarize_and_prioritize(title: str, description: str, category: str) -> dict:
    normalized = " ".join(description.split())
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    summary = " ".join(sentences[:2])
    if len(summary) > 360:
        summary = summary[:357].rsplit(" ", 1)[0] + "…"
    text = f"{title} {description}".casefold()
    reasons = []
    hazards = ("live wire", "electrocution", "collapsed", "injur", "fire", "gas leak", "danger to life")
    urgent = [phrase for phrase in hazards if phrase in text]
    if urgent:
        priority = "urgent"
        reasons.append("Reported potential safety hazard: " + ", ".join(urgent))
    elif any(phrase in text for phrase in ("flood", "burst pipe", "blocked road", "dangerous", "overflowing sewer")):
        priority = "high"
        reasons.append("Reported disruption or hazard to public infrastructure.")
    elif category == "Other":
        priority = "low"
        reasons.append("Issue needs manual classification and review.")
    else:
        priority = "medium"
        reasons.append("Standard civic-service issue.")
    return {"summary": summary, "suggested_priority": priority, "priority_reasons": reasons}
