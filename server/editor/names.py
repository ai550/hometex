"""Display names for workspaces and projects, and the blank article a new project starts from."""

import re
import unicodedata

MAX_NAME = 80
LATEX_SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
LATEX_SPECIAL = re.compile("|".join(re.escape(char) for char in LATEX_SPECIALS))


def clean_name(value):
    """Return the trimmed name, or raise ValueError with a message for the person typing it."""
    if not isinstance(value, str):
        raise ValueError("Enter a name.")
    name = " ".join(value.split())
    if not name:
        raise ValueError("Enter a name.")
    if len(name) > MAX_NAME:
        raise ValueError(f"Use at most {MAX_NAME} characters.")
    if any(unicodedata.category(char).startswith("C") for char in name):
        raise ValueError("Remove the control characters from the name.")
    return name


def latex_escape(text):
    return LATEX_SPECIAL.sub(lambda match: LATEX_SPECIALS[match.group()], text)


def blank_project(title):
    source = (
        "\\documentclass{article}\n"
        "\n"
        f"\\title{{{latex_escape(title)}}}\n"
        "\\author{}\n"
        "\\date{\\today}\n"
        "\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "\n"
        "\\section{Introduction}\n"
        "\n"
        "\\end{document}\n"
    )
    return {"files": [{"id": "main", "name": "Main.tex", "source": source}], "folders": []}
