"""The results of two guided methods, read from the model (spec 0122).

Define operational scenarios keeps the life cycle concepts in the model as
named docs and metadata, and Define system requirements the analysis, the
resolved issues and the stakeholders' reviews. The parser gives this module
the statements of a package. The Life cycle view and the Review section of
the System requirements view show what it returns.

`methodology/operational_scenarios.py` and `system_requirements.py` write
these statements. This module does not import them: the page also shows a
model where the tools are not installed.
"""

import re

# metadata -> the attributes the page shows
FIELDS = {
    "StageScenario": ("stage", "scenario"),
    "StageNotRelevant": ("stage", "reason"),
    "Usability": ("performer", "skills", "pitfalls"),
    "SolutionConstraint": ("text", "source"),
    "ResolvedIssue": ("issue", "resolution"),
    "StakeholderReview": ("agreed", "date", "notes"),
}
# package -> its named docs the page shows
DOCS = {
    "LifeCycle": ("OperationalConcept", "NoConstraints"),
    "SystemRequirements": ("RequirementsAnalysis",),
}

_PATH = r"(?:'[^']+'|\w+)(?:::(?:'[^']+'|\w+))*"
# `@Usability about Nurse`, `metadata Usability about Nurse`, `@note : Usability`
_USE = re.compile(
    rf"^(?:@\s*|metadata\s+)(?!def\b)(?:(?:\w+|'[^']+')\s*(?::(?!:)|typed\s+by|defined\s+by)\s*)?"
    rf"({_PATH})(?:\s+about\s+(.+))?$", re.S)
_VALUE = re.compile(
    r"^(?:attribute\s+|ref\s+)?(?::>>\s*|redefines\s+)?(\w+)\s*(?::\s*[\w:]+\s*)?:?=\s*(.+)$", re.S)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}


def _last(path):
    return re.findall(r"'[^']+'|\w+", path)[-1].strip("'")


def _text(value):
    """A value as text: a string without its quotes and escapes, else its last word."""
    value = value.strip()
    if value.startswith('"') and value.endswith('"') and len(value) > 1:
        plain = re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)),
                       value[1:-1], flags=re.S)
        return " ".join(plain.split())
    return value.split("::")[-1].strip("'")


class Records:
    """What the statements read so far say."""

    def __init__(self):
        self._docs = {}
        self._uses = []  # (metadata name, names it is about, {attribute: text})

    def read_doc(self, package, name, text):
        """A named doc of a package. One of another package is not kept."""
        if name in DOCS.get(package, ()) and text:
            before = self._docs.get(name)
            self._docs[name] = f"{before} {text}" if before else text

    def read_use(self, block):
        """The statements in the body that no page shows, or None when this is
        not one of the records."""
        found = _USE.match(block["header"])
        kind = _last(found.group(1)) if found else ""
        if kind not in FIELDS:
            return None
        values, unread = {}, []
        for child in block.get("children") or []:
            value = _VALUE.match(child["header"])
            if value and value.group(1) in FIELDS[kind]:
                values[value.group(1)] = _text(value.group(2))
            else:
                unread.append(child)
        about = [_last(path) for path in re.findall(_PATH, found.group(2) or "")]
        self._uses.append((kind, about, values))
        return unread

    def _of(self, *kinds):
        return [use for use in self._uses if use[0] in kinds]

    def life_cycle(self):
        """The life cycle concepts, or None when the model has none."""
        stages = {}
        for kind, about, said in self._of("StageScenario", "StageNotRelevant"):
            name = said.get("stage", "")
            row = stages.setdefault(name, {"stage": name, "scenarios": [], "notRelevant": ""})
            if kind == "StageNotRelevant":
                row["notRelevant"] = said.get("reason", "")
            else:
                row["scenarios"] += about + [n for n in [said.get("scenario")] if n]
        usability = [
            {"performer": who, "skills": said.get("skills", ""), "pitfalls": said.get("pitfalls", "")}
            for _kind, about, said in self._of("Usability")
            for who in about + [n for n in [said.get("performer")] if n]]
        constraints = [{"text": said.get("text", ""), "source": said.get("source", "")}
                       for _kind, _about, said in self._of("SolutionConstraint")]
        found = {
            "concept": self._docs.get("OperationalConcept", ""),
            "stages": list(stages.values()),
            "usability": usability,
            "constraints": constraints,
            "noConstraints": self._docs.get("NoConstraints", ""),
        }
        return found if any(found.values()) else None

    def requirements_review(self, resolve=lambda name: None):
        """The analysis, the resolved issues and the reviews, or None.

        ``resolve`` gives the id of the element a name stands for; a name
        without one stays as it is.
        """
        found = {
            "analysis": self._docs.get("RequirementsAnalysis", ""),
            "issues": [
                {"text": said.get("issue", ""), "resolution": said.get("resolution", ""),
                 "requirements": [resolve(name) or name for name in about]}
                for _kind, about, said in self._of("ResolvedIssue")],
            "reviews": [
                {"stakeholder": who, "agreed": said.get("agreed") == "true",
                 "date": said.get("date", ""), "notes": said.get("notes", "")}
                for _kind, about, said in self._of("StakeholderReview") for who in about],
        }
        return found if any(found.values()) else None
