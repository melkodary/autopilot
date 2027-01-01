"""The table of agents in a spec, in the form that the write-spec skill asks for: its phases, and who works on each."""
import re

import taskfile

HEADING = re.compile(r"##[ \t]+the agents[ \t]*#*", re.I)
COLUMNS = ["phase", "work", "model", "effort", "why"]
WORK = re.compile(r"(lead and build|lead|build|review)\b[ \t]*(.?)", re.I)
PHASE = re.compile(r"(\d+)[ \t]*:[ \t]*(\S.*)")


def lines_outside_code(text):
    fence = ""
    for line in text.splitlines():
        line = line.strip()
        mark = re.match(r"`{3,}|~{3,}", line)
        if fence:
            if mark and line == mark[0] and mark[0].startswith(fence):
                fence = ""
        elif mark:
            fence = mark[0]
        else:
            yield line


def table(text):
    """The rows of the first table under the heading, or None if there is no heading."""
    rows, found = [], False
    for line in lines_outside_code(text):
        if not found:
            found = bool(HEADING.fullmatch(line))
        elif line.startswith("|"):
            rows.append(line)
        elif rows or re.match(r"#{1,6}[ \t]", line):
            break
    return rows if found else None


def cells(row):
    parts = re.split(r"(?<!\\)\|", row)[1:]
    if parts and not parts[-1].strip():
        parts.pop()
    return [re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", p).replace("\\|", "|").replace("`", "").strip() for p in parts]


def read(text):
    """None if the spec has no heading for the agents, [] if there is no table under it, what is wrong with the table as
    a str, or else its phases: [{number, name, agents: [{work, on, wrong}]}], with "All of it" last and its number None."""
    rows = table(text)
    if not rows:
        return rows
    if [c.lower() for c in cells(rows[0])] != COLUMNS:
        return "it needs the columns Phase, Work, Model, Effort and Why, in that order"
    if len(rows) < 2 or not all(re.fullmatch(r":?-+:?", c) for c in cells(rows[1])):
        return "there is no line of dashes under its header"
    if len(rows) == 2:
        return "it has no rows"
    phases = {}
    for n, row in enumerate(rows[2:], 1):
        found = cells(row)
        if len(found) != len(COLUMNS):
            return f"row {n} doesn't have {len(COLUMNS)} cells"
        if not all(found[:4]):
            return f"row {n} has an empty cell"
        phase, work, model, effort = found[0], found[1], found[2].lower(), found[3].lower()
        numbered = PHASE.fullmatch(phase)
        if not numbered and phase.lower() != "all of it":
            return f"row {n} has the phase \"{phase}\""
        does = WORK.match(work)
        if not does or does[1].lower() in ("lead", "review") and does[2] not in ("", ":"):
            return f"row {n} has the work \"{work}\""
        if problem := taskfile.model_problem({}, model, effort):
            kind, value = ("model", model) if problem.startswith("unknown model") else ("effort", effort)
            return f"row {n} has the {kind} \"{value}\""
        number = int(numbered[1]) if numbered else None
        one = phases.setdefault(number, {"number": number, "name": numbered[2] if numbered else "All of it", "agents": []})
        one["agents"].append({"work": work, "on": f"{model.capitalize()}, {effort}",
                              "wrong": "fable" in model and does[1].lower() in ("build", "lead and build")})
    return sorted(phases.values(), key=lambda p: p["number"] is None)  # stable: else in the order of the table
