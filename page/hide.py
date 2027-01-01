"""Hides what must not get from a worker's session to the page: known kinds of keys and passwords, and characters that could
make a text look like another one.

It can't find everything, such as a password in plain words, and the page says so. Hiding too much is the safe side. Always hide
first and cut after that: half a key isn't recognised any more.
"""
import re

HIDDEN = "[hidden]"
ANY_CASE = re.I | re.S

ESCAPES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|\x1b[@-_]")  # such as colours
CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200d\u00ad\u2060-\u2064\ufeff]")  # also those with no width, which can split a key
TURNS = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # these turn the direction of a text

# What is replaced as a whole. Names in front of a value stay, as they say what was hidden.
WHOLE = [
    re.compile(r"-----BEGIN [^-]*PRIVATE KEY.*?(?:-----END[^-]*-----|\Z)", re.S),
    # Keys with a known beginning: GitHub, Anthropic, AWS, Google, GitLab and Slack. What stands before one may be anything, such as `\n`.
    re.compile(r"gh[pousr]_(?=[A-Za-z0-9]{0,200}\d)[A-Za-z0-9]{6,}|github_pat_\w+|sk-ant-(?=[\w-]{0,200}\d)[\w-]+|(?:AKIA|ASIA|ABIA|ACCA|AROA|AIDA)[A-Z0-9]{8,}|AIza[\w-]{6,}|ya29\.[\w.-]+|GOCSPX-[\w-]+"
               r"|gl(?:pat|dt|rt|rtr|cbt|ptt|ft|imt|agent|oas|soat|ffct)-[\w.-]{6,}|xox[a-z]-[\w-]+|xapp-\d[\w-]+"),
    # And those whose beginning is also in plain words, so they need a digit: OpenAI, Stripe, npm, PyPI and Hugging Face.
    re.compile(r"(?:(?<![A-Za-z0-9])|(?<=\\[nrt])|(?<=%[0-9A-Fa-f]{2})|(?<=-H))(?:sk-(?=[\w-]{0,200}\d)[\w-]{6,}|[srp]k_(?:live|test)_\w+|whsec_\w+"
               r"|npm_(?=\w{0,200}\d)[A-Za-z0-9]{6,}|pypi-(?=[\w-]{0,200}\d)[\w-]{6,}|hf_(?=\w{0,200}\d)[A-Za-z0-9]{6,})"),
    re.compile(r"(?<=hooks\.slack\.com/services/)[\w/-]+"),
    re.compile(r"eyJ[\w-]{5,}(?:\.[\w-]*)*"),  # a signed token
]
HEADER = r"(?:(?:proxy-)?authorization|(?:set-)?cookie(?!\\?[\"']?\s*=))"  # a variable called cookie is a name as below
AFTER = [
    re.compile(rf"(([\"']){HEADER}\s*:\s*)(?:\\.|(?!\2)[^\\\n])+", re.I),  # a header in quotes, which may have others inside
    re.compile(rf"(\b{HEADER}\\?[\"']?\s*[:=]\s*\\?[\"']?)[^\"'\\\n]+", re.I),
    re.compile(r"(\bbearer(?:\s|%20|\+)+[\"']?)[^\s\"']+", re.I),
    re.compile(r"(\b(?i:basic)(?:\s|%20|\+)+[\"']?)(?=[^\s\"']{0,200}[A-Z0-9=$])[^\s\"']+"),  # the word alone is a plain one
    re.compile(r"(://[^\s/:@\"']{0,200}:)[^\s\"']{0,500}(?=@)"),  # a password in a link
    re.compile(r"(://)[^\s/:@\"']{8,500}(?=@)"),  # a key in its place
]
# A name that says its value is a secret, and what can stand between the two.
NAME = re.compile(r"(?i:token|secret|passw(?:or)?d|passphrase|passcode|pwd|pass(?![a-z])|credential|authorization|api[ _-]?key|(?:access|private|signing|encryption)key"
                  r"|[_-]key(?![a-z0-9])|cookie(?=\s*=))[\w.-]{0,60}")
# The first is a list of names with values: `{"name": "API_TOKEN", "value": "abc"}`, also in YAML.
BETWEEN = re.compile(r"\\{0,8}[\"'`]?\s*[,\n]\s*\\{0,8}[\"'`]?value\\{0,8}[\"'`]?\s*[:=]\s*|\\{0,8}[\"'`]?[\])]{0,3}\s*(?:[!=:+|?&]{0,3}={1,3}>?|=>|:|%3[AaDd])\s*|\\{0,8}[\"'`]\s*,\s*(?=\\{0,8}[\"'`$])|>(?=[^\s=])")
# Where a name takes its value after a space: `--token abc`, `config set token abc`, `setenv TOKEN abc`, `#define TOKEN "abc"`.
TAKES = re.compile(r"(?:(?<![\w-])--[\w-]*|\b(?:set|setenv|config|define|ENV)\s+(?:--?[\w-]+\s+)*[^\s;|&]*)$")
SQL = re.compile(r"passw(?:or)?d\s{1,20}[\"']", re.I)  # `ALTER USER me PASSWORD 'abc'`
# What says it without such a name: `curl -u name:password`, and the secrets that `gh` and others are given.
USER = re.compile(r"(?<![\w-])(?:-[A-Za-z0-9]{0,10}[uU]|--(?:proxy-)?user)(?:[\"']\s*,)?[\s=\\]*(?!<\(|\+)")  # not `diff -u <(…)` or `date -u +%H:%M`
GIVEN = re.compile(r"\bsecrets?\s+set\b[^\n|;&]{0,200}?\s(?:(?:--body|-b)[\s=]*|\w+=)")
# After a value, what says that another one follows: its type came first, as in `token: str = "abc"`, or it is what else to take.
MORE = re.compile(r"(?:\s*\|\s*[\w\[\]]+){0,4}\s*=\s*(?=\S)|\s*(?:\|\||\?\?|\bor\b|:)\s*(?=\\{0,8}[\"'`])")
BLOCK = re.compile(r"[|>][-+\d]*[ \t]*\n.*?(?:\n[ \t]*\n|\Z)", re.S)  # a value on the lines below, in YAML
OPENS = re.compile(r"(\\{0,8})(\"\"\"|\'\'\'|[\"'`])")


def clean(text):
    """Without what a terminal would act on. What turns the direction of text shows as a mark."""
    text = CONTROLS.sub("", ESCAPES.sub("", text.replace("\r\n", "\n"))).replace("\u2028", "\n").replace("\u2029", "\n")
    return TURNS.sub(lambda m: f"[U+{ord(m[0]):04X}]", text)


def hide(text):
    """The text, clean and with what looks like a secret hidden."""
    text = clean(text)
    for rule in WHOLE:
        text = rule.sub(HIDDEN, text)
    for rule in AFTER:
        text = rule.sub(rf"\1{HIDDEN}", text)
    return hide_after(GIVEN, hide_after(USER, hide_named(text), is_login))


def is_login(value):
    """Whether it may be a name with a password, and not the numbers of a user and a group."""
    return ":" in value and not re.fullmatch(r"\d+:\d+", value)


def hide_after(what, text, counts=bool):
    found, at = [], 0
    while begins := what.search(text, at):
        end = end_of_value(text, begins.end())
        hides = counts(text[begins.end():end])
        found.append(text[at:begins.end()])
        at = begins.end()
        if hides:
            found.append(HIDDEN)
            at = end
        elif end - at > 200:  # reading a long one again for each `-u` inside it would take too long
            found.append(text[at:end])
            at = end
    return "".join(found) + text[at:]


def hide_named(text):
    """Hides the value after each name that says it is a secret, in code, JSON and commands."""
    found, at = [], 0
    while name := NAME.search(text, at):
        begin = name.end()
        if between := BETWEEN.match(text, begin):
            begin = between.end()
        elif text[begin:begin + 1].isspace() and (TAKES.search(text[max(0, name.start() - 60):name.start()]) or SQL.match(text, name.start())):
            begin += len(text[begin:]) - len(text[begin:].lstrip())
        else:
            found.append(text[at:begin])
            at = begin
            continue
        end = end_of_value(text, begin)
        if name[0].lower() == "tokens" and re.fullmatch(r"\d{1,7}", text[begin:end]):  # how many, and not which
            found.append(text[at:end])
            at = end
            continue
        found += [text[at:begin], HIDDEN]
        at = end
        while more := MORE.match(text, at):
            at = end_of_value(text, more.end())
    return "".join(found) + text[at:]


def end_of_value(text, at):
    """Where the value that begins here ends. It may have quotes, also in its middle or with backslashes, as in a shell, and brackets."""
    if block := BLOCK.match(text, at):
        return block.end()
    first, depth = at, 0
    while at < len(text) and (depth or not text[at].isspace()):
        if text[at] in "\\\"'`" and (opens := OPENS.match(text, at)):
            after = text[opens.end():opens.end() + 1]
            if at > first and not depth and (not after or after.isspace() or after in ",;)}]&|<>"):
                return at  # the end of what the whole stands in
            at = end_of_quoted(text, opens)
            continue
        if text[at] in "([{":
            depth += 1
        elif text[at] in ")]}":
            if not depth and at > first and (at + 1 == len(text) or text[at + 1].isspace() or text[at + 1] in "\"'`\\,;)]}"):  # else it is part of a password
                return at
            depth = max(0, depth - 1)
        at += 2 if text[at] == "\\" else 1
    return min(at, len(text))


def end_of_quoted(text, opens):
    """After the quote that closes this one, which has as many backslashes. Without one, all of the rest counts."""
    if opens[1] or len(opens[2]) > 1:
        found = re.compile(rf"(?<!\\){re.escape(opens[0])}").search(text, opens.end())
    else:
        found = re.compile(rf"(?:[^\\{opens[2]}]|\\.)*{opens[2]}", re.S).match(text, opens.end())
    return found.end() if found else len(text)
