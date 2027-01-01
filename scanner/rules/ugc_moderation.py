"""Guideline 1.2 (User-Generated Content): chat/comment/upload features
detected without any visible moderation/report/block hooks anywhere in the
project."""

import re

from ..models import Finding
from .guideline_2_1 import _strip_comments_and_strings

GUIDELINE = "1.2"

UGC_PATTERN = re.compile(r"\b(sendMessage|postComment|ChatViewController|uploadPhoto|Comment)\b")
MODERATION_PATTERN = re.compile(r"\b(report|block|moderate|moderation|flag)\b", re.IGNORECASE)
# camelCase names such as `reportUser`, `didBlockUser` or `ReportContentView`.
# The object is required so `blockOperation`/`reportProgress` don't count.
MODERATION_NAME_PATTERN = re.compile(
    r"(?:\b(?:report|block|flag|mute|hide)|(?:Report|Block|Flag|Mute|Hide))"
    r"(?:User|Content|Message|Comment|Post|Photo|Abuse)s?(?![a-z])"
)


def check_moderation(source_files: dict):
    ugc_hit = None
    for path, text in source_files.items():
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            code = _strip_comments_and_strings(raw_line)
            # Stripping keeps columns aligned and stops at `//`, so this drops
            # only the comment: labels like Button("Report") still count.
            uncommented = raw_line[:len(code)]
            if MODERATION_PATTERN.search(uncommented) or MODERATION_NAME_PATTERN.search(
                uncommented
            ):
                return []
            if ugc_hit is None:
                match = UGC_PATTERN.search(code)
                if match:
                    ugc_hit = (path, line_no, match)
    if ugc_hit is None:
        return []

    path, line_no, match = ugc_hit
    return [
        Finding(
            guideline=GUIDELINE,
            title="User-generated content feature without moderation hooks",
            confidence=0.55,
            evidence=f"{match.group(0)} found in {path}, but no report/block/"
            "moderation logic found anywhere in the project.",
            fix="Add a way for users to report or block abusive content/users, "
            "and a filter for objectionable material, per Guideline 1.2.",
            file=path,
            line=line_no,
        )
    ]


def run(project):
    return check_moderation(project.source_files)
