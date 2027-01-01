"""Hides what must not get from a worker's session to the page: known kinds of keys and passwords, and characters that could
make a text look like another one.

It can't find everything, such as a password in plain words, and the page says so. Hiding too much is the safe side. Always hide
first and cut after that: half a key isn't recognised any more.
"""
import re

HIDDEN = "[hidden]"
ANY_CASE = re.I | re.S

ESCAPES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|\x1b[@-_]")  # such as colours
CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200d\u2060\ufeff]")  # also those with no width, which can split a key
TURNS = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # these turn the direction of a text

# What is replaced as a whole. Names in front of a value stay, as they say what was hidden.
WHOLE = [
    re.compile(r"-----BEGIN [^-]*PRIVATE KEY.*?(?:-----END[^-]*-----|\Z)", re.S),
    # Keys with a known beginning: GitHub, Anthropic and OpenAI, AWS, Google, GitLab, Slack, Stripe, npm, PyPI and Hugging Face.
    re.compile(r"(?<![A-Za-z0-9])(?:gh[a-z]_\w{6,}|github_pat_\w+|sk-[\w-]{6,}|(?:AKIA|ASIA|ABIA|ACCA)[A-Z0-9]{8,}|AIza[\w-]{6,}|ya29\.[\w.-]+"
               r"|GOCSPX-[\w-]+|gl[a-z]{2,6}-[\w.-]{6,}|xox[a-z]-[\w-]+|xapp-[\w-]+|[sr]k_(?:live|test)_\w+|whsec_\w+|npm_\w{6,}|pypi-[\w-]{6,}|hf_\w{6,})"),
    re.compile(r"(?<=hooks\.slack\.com/services/)[\w/-]+"),
    re.compile(r"eyJ[\w-]{5,}(?:\.[\w-]*)*"),  # a signed token
]
AFTER = [
    re.compile(r"(\b(?:proxy-)?authorization\\?[\"']?\s*[:=]\s*\\?[\"']?)[^\"'\\\n]+", ANY_CASE),
    re.compile(r"(\b(?:set-)?cookie\\?[\"']?\s*:\s*\\?[\"']?)[^\"'\\\n]+", ANY_CASE),
    re.compile(r"(\b(?:bearer|basic)(?:\s|%20|\+)+[\"']?)[^\s\"']+", ANY_CASE),
    re.compile(r"(://[^\s/:@\"']{0,200}:)[^\s\"']{0,500}(?=@)"),  # a password in a link
    re.compile(r"(://)[^\s/:@\"']{8,500}(?=@)"),  # a key in its place
    re.compile(r"((?<!\S)(?:-[A-Za-z]*[uU]|--(?:proxy-)?user)[\s=]*)(?:\"[^\"]*:[^\"]*\"?|'[^']*:[^']*'?|[^\s\"']*:\S+)"),  # for curl
]
# A name that says its value is a secret, and what stands between the two.
NAME = re.compile(r"(?i:token|secret|passw(?:or)?d|passphrase|passcode|pwd|pass(?![a-z])|credential|api[ _-]?key|(?:access|private|signing|encryption)key"
                  r"|[_-]key(?![a-z0-9]))[\w.-]{0,60}")
BETWEEN = re.compile(r"\\*[\"'`]?[\])]*\s*(?:[!=:]?={1,3}>?|=>|:)\s*")
OPENS = re.compile(r"(\\*)([\"'`])")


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
    return hide_named(text)


def hide_named(text):
    """Hides the value after each name that says it is a secret, in code, JSON and commands."""
    found, at = [], 0
    while name := NAME.search(text, at):
        begin = name.end()
        if between := BETWEEN.match(text, begin):
            begin = between.end()
        elif (space := re.compile(r"\s+").match(text, begin)) and re.search(r"(?<!\S)(?:--[\w-]*|set\s+\S*)$", text[max(0, name.start() - 60):name.start()]):
            begin = space.end()  # as in `--token abc` and `config set token abc`
        else:
            found.append(text[at:begin])
            at = begin
            continue
        found += [text[at:begin], HIDDEN]
        at = end_of_value(text, begin)
        # What was taken for the value may have been its type, as in `token: str = "abc"`.
        while more := re.compile(r"\s*=\s*(?=\S)").match(text, at):
            at = end_of_value(text, more.end())
    return "".join(found) + text[at:]


def end_of_value(text, at):
    """Where the value that begins here ends. It may have quotes, also in its middle or with backslashes, as in a shell."""
    first = at
    while at < len(text) and not text[at].isspace():
        if opens := OPENS.match(text, at):
            after = text[opens.end():opens.end() + 1]
            if at > first and (not after or after.isspace() or after in ",;)}]&|<>"):
                return at  # the end of what the whole stands in
            at = end_of_quoted(text, opens)
        elif text.startswith("$(", at):
            at = text.find(")", at) + 1 or len(text)
        else:
            at += 2 if text[at] == "\\" else 1
    return min(at, len(text))


def end_of_quoted(text, opens):
    """After the quote that closes this one, which has as many backslashes. Without one, all of the rest counts."""
    closes = re.compile(rf"(?<!\\){re.escape(opens[0])}") if opens[1] else re.compile(rf"(?:\\.|[^\\{opens[2]}])*{opens[2]}", re.S)
    found = closes.search(text, opens.end()) if opens[1] else closes.match(text, opens.end())
    return found.end() if found else len(text)
