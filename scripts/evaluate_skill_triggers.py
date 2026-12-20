"""Deterministic check that skill descriptions stay distinct and carry the words users say.

Ranks every English routing-corpus prompt against all skill descriptions with TF-IDF cosine
similarity, and measures how similar any two descriptions are. This is a lexical proxy: it
finds missing vocabulary and overlapping descriptions without a model call, and it does not
predict what a model selects. Live routing is measured by run_routing_evals.py.
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents/skills"
STOP = set("a an and are as at be before by do for from in is it not of on only or that the this to use used using when with "
           "without your our you we i me my its their then than into over under if can may should".split())


def tokens(text):
    found = []
    for word in re.findall(r"[a-z]{2,}", text.casefold().replace("behaviour", "behavior")):
        if word in STOP:
            continue
        for suffix in ("ations", "ation", "ings", "ing", "ies", "ied", "ers", "er", "ed", "es", "s", "e", "y"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[:-len(suffix)]
                break
        found.append(word)
    return found


def descriptions(root=SKILLS):
    result = {}
    for path in sorted(root.glob("*/SKILL.md")):
        data = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
        result[data["name"]] = "{} {}".format(data["name"].replace("-", " "), data["description"])
    return result


def vectors(texts):
    counts = {name: Counter(tokens(text)) for name, text in texts.items()}
    frequency = Counter(term for count in counts.values() for term in count)
    weight = {term: math.log(1 + len(counts) / seen) for term, seen in frequency.items()}
    return {name: {t: n * weight[t] for t, n in count.items()} for name, count in counts.items()}, weight


def cosine(left, right):
    size = math.sqrt(sum(v * v for v in left.values())) * math.sqrt(sum(v * v for v in right.values()))
    return sum(v * right.get(t, 0) for t, v in left.items()) / size if size else 0.0


def evaluate(texts, cases):
    space, weight = vectors(texts)
    names = sorted(space)
    pairs = sorted(((round(cosine(space[a], space[b]), 3), a, b) for i, a in enumerate(names) for b in names[i + 1:]), reverse=True)
    first = third = 0
    misses = []
    for case in cases:
        prompt = {t: n * weight.get(t, 0) for t, n in Counter(tokens(case["prompt"])).items()}
        ranking = sorted(names, key=lambda n: (-cosine(prompt, space[n]), n))
        position = ranking.index(case["primary"]) + 1 if cosine(prompt, space[case["primary"]]) > 0 else len(names) + 1
        first += position == 1
        third += position <= 3
        if position > 3:
            misses.append({"id": case["id"], "expected": case["primary"], "position": position, "top": ranking[:3]})
    return {"prompts": len(cases), "top1": first, "top3": third, "closest_pairs": pairs[:5], "misses": misses}


def english_cases(path=ROOT / "tests/routing_cases.yaml"):
    cases = yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]
    return [c for c in cases if (c.get("message_expectations") or {}).get("language", "en") == "en"
            and c["primary"] != "adaptive-workflow" and not c.get("workspace_files")]


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    print(json.dumps(evaluate(descriptions(), english_cases()), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
