"""Forefront's own wording for a line item.

estimate.json keeps `description` exactly as the price files have it (that is what prices are looked up by, what the
checks compare, and what the Xactimate-format PDF prints). Forefront's own estimate layouts print this instead:

    1. the item's own "our_description", when the estimator wrote one;
    2. references/our_wording.csv (description -> ours), every description in the price files reworded once;
    3. the description as it is, when neither has it.

Edit our_wording.csv to change how a line reads everywhere; nothing else needs touching.
"""
import csv
import os

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "our_wording.csv")
_map = None


def _norm(s):
    return " ".join(str(s or "").split()).lower()


def wording():
    global _map
    if _map is None:
        _map = {}
        if os.path.exists(_FILE):
            with open(_FILE, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("description") and r.get("ours"):
                        _map[_norm(r["description"])] = r["ours"].strip()
    return _map


def ours(item):
    """The line's description in Forefront's wording. `item` is an estimate line (dict) or a plain description."""
    if isinstance(item, dict):
        if str(item.get("our_description") or "").strip():
            return item["our_description"].strip()
        item = item.get("description", "")
    return wording().get(_norm(item), str(item))


if __name__ == "__main__":
    import sys
    for d in sys.argv[1:]:
        print(ours(d))
