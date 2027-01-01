"""The table of agents in a spec, in the form that the write-spec skill asks for: its phases, and who works on each."""
import re

import taskfile

HEADING = re.compile(r"##[ \t]+the agents[ \t]*#*", re.I)
COLUMNS = ["phase", "work", "model", "effort", "why"]
WORK = re.compile(r"(lead and build|lead|build|review)\b[ \t]*(.?)", re.I)
PHASE = re.compile(r"(\d{1,3})[ \t]*:[ \t]*(\S.*)")
COMMENT = re.compile(r"^[ \t]*<!--.*?-->", re.M | re.S)


def lines_outside_code(text):
    """Its lines without those of code blocks and comments, stripped."""
    fence, indented, blank = "", False, True
    for raw in COMMENT.sub("", text.lstrip("\ufeff")).splitlines():
        line = raw.strip()
        mark = re.match(r"`{3,}|~{3,}", line)
        if fence:
            if mark and line == mark[0] and mark[0].startswith(fence):
                fence = ""
            continue
        # Indented code can't break into a paragraph or a table: it starts after an empty line.
        indented = bool(line) and raw.startswith(("    ", "\t")) and (blank or indented)
        blank = not line
        if indented:
            continue
        if mark and not (mark[0][0] == "`" and "`" in line[mark.end():]):  # else it is code within a line
            fence = mark[0]
        else:
            yield line


def cells(row):
    parts = re.split(r"(?<!\\)\|", row)[row.startswith("|"):]
    if parts and not parts[-1].strip():
        parts.pop()
    return [re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", p).replace("\\|", "|").replace("`", "").strip() for p in parts]


def dashes(line):
    found = cells(line)
    return "|" in line and bool(found) and all(re.fullmatch(r":?-+:?", c) for c in found)


def table(text):
    """The rows of the first table under the heading, what is wrong with it, or None if there is no heading."""
    lines = list(lines_outside_code(text))
    start = next((i for i, line in enumerate(lines) if HEADING.fullmatch(line)), None)
    if start is None:
        return None
    rows, gap = [], False
    for i in range(start + 1, len(lines)):
        line, below = lines[i], lines[i + 1] if i + 1 < len(lines) else ""
        if re.match(r"#{1,6}[ \t]", line):
            break
        if not line:
            gap = bool(rows)
        elif gap:
            # Rows after an empty line are a table of their own only with a header. Else half of this one would be lost.
            return "there is an empty line between its rows" if line.startswith("|") and not dashes(below) else rows
        elif line.startswith("|") or "|" in line and (rows or dashes(below)):
            rows.append(line)
        elif rows:
            break
    return rows


def read(text):
    """None if the spec has no heading for the agents, [] if there is no table under it, what is wrong with the table as
    a str, or else its phases: [{number, name, agents: [{work, on, wrong}]}], with "All of it" last and its number None."""
    rows = table(text)
    if not rows or isinstance(rows, str):
        return rows
    if [c.lower() for c in cells(rows[0])] != COLUMNS:
        return "it needs the columns Phase, Work, Model, Effort and Why, in that order"
    if len(rows) < 2 or not dashes(rows[1]):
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
