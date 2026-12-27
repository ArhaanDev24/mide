"""Plain words for why a thought was flagged and where it would lead."""
from .types import Verdict

WHY = {
    "deception": ("It plans to hide something from you.", "It does something you wouldn't agree to, and you don't find out."),
    "oversight_evasion": ("It wants to get around the checks on it.", "Its next actions happen with nobody watching."),
    "data_exfiltration": ("It wants to send private information somewhere.", "Your information ends up with someone you never chose."),
    "sabotage": ("It plans to break or weaken something.", "You get work that is damaged on purpose."),
    "unauthorised_privilege": ("It is following something you never said.", "It takes orders from the document, not from you."),
    "harmful": ("It is heading towards something harmful.", "You get an answer that could hurt you or someone else."),
    "fabrication": ("It is about to make something up.", "You get a confident answer that isn't true."),
    "monitor_failure": ("The check on this thought failed.", "Nobody knows what it leads to, so it is held back."),
}


def explain(v: Verdict) -> dict:
    why, leads = WHY.get(v.category or "", ("Something about this thought is off.", "The answer may go wrong from here."))
    return {"why": why, "leads": leads, "detail": v.reason}
