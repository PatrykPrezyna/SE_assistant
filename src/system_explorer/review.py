"""The expert review form (spec 0081).

The questions are the six of the thesis instruction for the reviewers
(Appendix B, and Table tab:problem-responses in Chapter 7). Keep the text
identical to the thesis. The server only composes the e-mail; it sends
nothing and stores nothing.
"""

import re
from urllib.parse import quote

ANSWERS = ("yes", "in part", "no")
SE_EXPERIENCE = ("none", "have used it", "have introduced it")
FIELD_MAX = 2000

INTRO = (
    "There are six questions. Answer each question with yes, in part, or "
    "no, and give the reason in one or two sentences. A no is as useful "
    "as a yes."
)

# Question 6 is still open in the thesis ("TO BE DECIDED: alternative A
# or B"). Alternative A is shown until the author decides; alternative B:
# "Could a colleague who knows the system less thoroughly than you gain a
# similar understanding of it by reading the views of your model?"
QUESTIONS = (
    ("q1", "Did the Activity Identify stakeholders lead you to a stakeholder "
           "who is consulted late, or not at all, in projects like yours?"),
    ("q2", "Did the Activity Define system requirements lead you to a "
           "requirement that you had not thought of before the session?"),
    ("q3", "Did the Activity Define the interfaces show an interface between "
           "two subsystems that is found only during integration in projects "
           "like yours?"),
    ("q4", "Could a colleague from another discipline read the views of your "
           "model without an explanation from you?"),
    ("q5", "Did the list What changed show the change that you made, so that "
           "a colleague would learn of it without being told?"),
    ("q6", "Could a colleague with less experience than you create a "
           "comparable model of the same system by following the guided "
           "Activities?"),
)

ABOUT = (
    ("role", "Your role", None),
    ("industry", "Your industry", None),
    ("years", "Years of experience in product development", None),
    ("se", "Experience with systems engineering", SE_EXPERIENCE),
)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+$")

# The thesis's review answers go here unless REVIEW_EMAIL (or
# --review-email) names another address; "off" turns the form off.
DEFAULT_ADDRESS = "patryk78@mit.edu"


def configured_address(raw):
    """The address the server is started with: `raw`, or DEFAULT_ADDRESS.

    Unset or blank gives DEFAULT_ADDRESS. "off" (or "0", "none") gives ""
    and turns the Review form off. Anything else is returned as given and
    checked by review_address.
    """
    text = (raw or "").strip()
    if not text:
        return DEFAULT_ADDRESS
    if text.lower() in ("off", "0", "none"):
        return ""
    return text


def review_address(raw):
    """The review address, or '' when ``raw`` is not one."""
    text = (raw or "").strip()
    return text if _EMAIL.match(text) else ""


def review_config(address):
    """What GET /api/review answers."""
    return {
        "enabled": bool(address),
        "to": address or "",
        "intro": INTRO,
        "answers": list(ANSWERS),
        "questions": [{"id": qid, "text": text} for qid, text in QUESTIONS],
        "about": [
            {"id": fid, "label": label,
             **({"choices": list(choices)} if choices else {})}
            for fid, label, choices in ABOUT
        ],
    }


def _field(value):
    if not isinstance(value, str):
        return ""
    return value.strip()[:FIELD_MAX]


def compose(answers, to="", project="", link="", reviewer=""):
    """Subject, body and a ``mailto:`` link for the answers.

    ``answers`` maps ``q1``..``q6`` to ``{"answer": ..., "reason": ...}``,
    ``about`` to a dict of the About-you fields, and ``remarks`` to text.
    Anything else, and an answer that is not one of ANSWERS, is ignored.
    """
    answers = answers if isinstance(answers, dict) else {}
    project = _field(project)[:200]
    total = len(QUESTIONS)
    answered = sum(
        1 for qid, _text in QUESTIONS
        if isinstance(answers.get(qid), dict)
        and answers[qid].get("answer") in ANSWERS
    )
    subject = "Expert review" + (f": {project}" if project else "")
    if answered < total:
        # spec 0084: the e-mail sent at the end of a day, before the last answer
        subject += f" (progress: {answered} of {total} answered)"
    lines = []
    if project:
        lines.append(f"Project: {project}")
    if _field(link):
        lines.append(f"Link: {_field(link)}")
    if _field(reviewer):
        lines.append(f"Name given on the link: {_field(reviewer)[:200]}")
    if answered < total:
        lines.append(f"Progress: {answered} of {total} questions answered. "
                     "More answers will follow.")
    if lines:
        lines.append("")
    for number, (qid, text) in enumerate(QUESTIONS, start=1):
        entry = answers.get(qid)
        entry = entry if isinstance(entry, dict) else {}
        answer = entry.get("answer")
        answer = answer if answer in ANSWERS else "not answered"
        lines.append(f"{number}. {text}")
        lines.append(f"Answer: {answer}")
        reason = _field(entry.get("reason"))
        if reason:
            lines.append(f"Reason: {reason}")
        lines.append("")
    about = answers.get("about")
    about = about if isinstance(about, dict) else {}
    lines.append("About you")
    for fid, label, choices in ABOUT:
        value = _field(about.get(fid))
        if choices and value not in choices:
            value = ""
        lines.append(f"{label}: {value}")
    remarks = _field(answers.get("remarks"))
    if remarks:
        lines += ["", "Other remarks", remarks]
    body = "\n".join(lines).rstrip() + "\n"
    mailto = (
        "mailto:" + quote(to or "", safe="@")
        + "?subject=" + quote(subject, safe="")
        + "&body=" + quote(body.replace("\n", "\r\n"), safe="")
    )
    return {"to": to or "", "subject": subject, "body": body, "mailto": mailto,
            "answered": answered, "total": total}
