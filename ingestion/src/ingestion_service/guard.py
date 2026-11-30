import re
from typing import Any

from fastapi import HTTPException

# General uploads remain unclassified. The separate Layer 4 route checks global and tender AI permissions.
# This marking check catches obvious labels only and does not establish an accredited environment.
_NAMES = (r"NATO\s+(?:SECRET|CONFIDENTIAL|RESTRICTED)|COSMIC\s+TOP\s+SECRET|TOP\s+SECRET|HEMLIG|KVALIFICERAT\s+HEMLIG|"
          r"SECRET//\w+|EU\s+(?:SECRET|CONFIDENTIAL|RESTRICTED)|RESTREINT\s+UE|CONFIDENTIEL\s+UE")
MARKINGS = re.compile(rf"\b(?:{_NAMES})\b", re.I)
# A buyer document may mention "NATO RESTRICTED" as a requirement, so for it only a marking on a line of its own counts.
LINE_MARKING = re.compile(rf"^[\s*\-_#\[\(]*({_NAMES})[\s*\-_\]\)]*$", re.I | re.M)


def _flatten(value: Any):
    if isinstance(value, dict):
        for item in value.values():
            yield from _flatten(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _flatten(item)
    elif value is not None:
        yield value


def find_marking(*values: Any, header_only: bool = False, allow_restricted: bool = False) -> str | None:
    for value in values:
        text = value if isinstance(value, str) else " ".join(map(str, _flatten(value)))
        for hit in (LINE_MARKING if header_only else MARKINGS).finditer(text):
            marking = (hit.group(1) if header_only else hit.group(0)).strip()
            if allow_restricted and re.search(r"RESTRICTED|RESTREINT", marking, re.I):
                continue
            return marking
    return None


def reject_classified(*values: Any, header_only: bool = False, allow_restricted: bool = False) -> None:
    marking = find_marking(*values, header_only=header_only, allow_restricted=allow_restricted)
    if marking:
        raise HTTPException(422, f"Rejected: the text carries the marking '{marking}'. Classified content must stay in the "
                                 "accredited enclave. Remove it and add only unclassified information.")
