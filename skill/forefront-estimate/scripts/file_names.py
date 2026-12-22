"""What a job's PDFs are called: "<name> - Reconstruction Estimate.pdf". Used by every script that writes one.

    1. "file_name" in estimate.json, when it's set ("Maple Court - Unit 12");
    2. a company, association or trust keeps its whole name (without an "Attn: <contact>"); one whose name has none of
       the words below ("Blue Spruce Tap Room") needs "file_name";
    3. a person goes by last name ("John Smith Jr." and "Smith, John" are both "Smith").
"""
import re

ORG = re.compile(r"\b(llc|llp|lp|ltd|inc|incorporated|corp|corporation|co|company|hoa|coa|association|assoc|assn|"
                 r"management|mgmt|properties|property|realty|apartments|condominiums?|condos?|townhomes|homeowners|"
                 r"owners|partners|partnership|group|holdings|enterprises|development|services|trust|estates?)\b", re.I)
ATTN = re.compile(r"[\s,;(-]+(attn|attention|c/o)\b.*$", re.I)       # the contact at a company isn't part of its name
SUFFIX = re.compile(r"[\s,]+(jr|sr|ii|iii|iv)\.?$", re.I)


def safe(name: str) -> str:
    """Characters a file name can't have (a slash above all) become "_"."""
    return "".join(ch if ch.isalnum() or ch in " -_.,&" else "_" for ch in str(name or ""))[:80].strip(" .")


def file_stem(data: dict, fallback: str = "Estimate") -> str:
    cust = ATTN.sub("", " ".join(str(data.get("customer") or "").split())).rstrip(", ")
    if ORG.search(cust):
        name = cust
    else:
        first, _, rest = cust.partition(",")
        if rest and not SUFFIX.fullmatch("," + rest.rstrip()):      # "Smith, John"; not "John Smith, Jr."
            name = SUFFIX.sub("", first)
        else:
            name = (SUFFIX.sub("", cust).split() or [""])[-1]
    return safe(data.get("file_name")) or safe(name) or safe(data.get("estimate_number")) or fallback
