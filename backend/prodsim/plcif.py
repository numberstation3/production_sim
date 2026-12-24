"""Memory layout of GVL_Sim, see plc/Sim.

The simulator writes the first part of each structure (state), the PLC the second
one (commands). The state comes first because it can then be written with the
handle of the whole structure; handles stay safe when the PLC program changes. The
members are ordered so that there is no padding, whatever the pack mode is.
"""

from __future__ import annotations

import re
import unicodedata

import numpy as np

VERSION = 1  # ST_SimCtrl.nVersion, raise it with every change of the layout

# ST_SimCtrl, 16 bytes
CTRL_STATE = np.dtype([("bLive", "?"), ("bCollision", "?"), ("nVersion", "<u2"), ("nLifeCount", "<u4")])
CTRL_CMD = np.dtype([("bReset", "?"), ("bCycle", "?"), ("nReserved1", "<u2"), ("nReserved2", "<u4")])
CTRL = np.dtype(CTRL_STATE.descr + CTRL_CMD.descr)

# ST_SimObject, 112 bytes
OBJ_STATE = np.dtype(
    [
        ("bExists", "?"),
        ("bAttached", "?"),
        ("bDetect", "?"),
        ("bCollision", "?"),
        ("bMountOk", "?"),
        ("bInPos", "?"),
        ("nError", "<u2"),
        ("nObject", "<u2"),
        ("nCount", "<u2"),
        ("nParent", "<u2"),
        ("nReserved1", "<u2"),
        ("fMountDev", "<f8"),
        ("stPose", "<f8", (6,)),
        ("sName", "S32"),
    ]
)
OBJ_CMD = np.dtype(
    [
        ("bAttach", "?"),
        ("bRemove", "?"),
        ("bRefill", "?"),
        ("bReserved", "?"),
        ("AttachedTo", "<u2"),
        ("nReserved2", "<u2"),
    ]
)
OBJ = np.dtype(OBJ_STATE.descr + OBJ_CMD.descr)

# ST_SimObject.nError
ERR_NONE = 0
ERR_TARGET = 1  # AttachedTo: there is no such object (any more)
ERR_LOOP = 2  # AttachedTo: the chain would be closed to a loop
ERR_KIN = 3  # closed kinematic: its parts cannot follow the positions of its axes
ERR_RANGE = 4  # axis: the value from TwinCAT is beyond its minimum or maximum


def plc_string(text: str, size: int = 32) -> bytes:
    """STRING(size - 1) in the code page of TwinCAT."""
    return text.encode("cp1252", "replace")[: size - 1]


KEYWORDS = set(
    """ABS ACTION AND ARRAY AT BOOL BY BYTE CASE CONSTANT DATE DINT DO DT DWORD ELSE ELSIF END EXIT FALSE
    FOR FUNCTION IF INT LINT LREAL LWORD MAX METHOD MIN MOD NOT OF OR POINTER PROGRAM REAL REPEAT RETAIN
    RETURN SEL SINT STRING STRUCT SUPER THEN THIS TIME TO TOD TRUE TYPE UDINT UINT ULINT UNTIL USINT VAR
    WHILE WORD WSTRING XOR""".split()
)


def identifiers(names: dict[int, str]) -> dict[int, str]:
    """Unique PLC identifiers made from the names of the objects."""
    result: dict[int, str] = {}
    used: set[str] = set()
    german = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
    for i, name in names.items():
        text = unicodedata.normalize("NFKD", name.translate(german)).encode("ascii", "ignore").decode()
        text = re.sub(r"\W+", "_", text)
        text = re.sub(r"_+", "_", text).strip("_") or "Objekt"
        if text[0].isdigit() or text.upper() in KEYWORDS:
            text = f"Obj_{text}"
        if text.upper() in used:  # identifiers are not case sensitive
            text = f"{text}_{i}"
        used.add(text.upper())
        result[i] = text
    return result
