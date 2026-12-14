"""Offline evidence scores for three specialties outside the text model scope."""

import re
import unicodedata

_EAR_SITE = re.compile(r"\b(?:ear|ears|tai)\b")
_EAR_SYMPTOM = re.compile(
    r"\b(?:earache|ear pain|ear infection|otitis|dau(?: \w+){0,3} tai"
    r"|u tai|nghe kem|chay dich (?:tu |trong )?(?:ong )?tai"
    r"|hearing loss|ear discharge|discharge from (?:the )?ear)\b"
)
_TEETH = re.compile(
    r"\b(?:toothache|dental caries|tooth decay|dental cavity|tooth pain"
    r"|dau rang|nhuc rang|e buot rang|sau rang|rang ham|rang bi vo)\b"
)
_DENTAL_SITE = re.compile(r"\b(?:tooth|teeth|gum|gums|rang|nuou)\b")
_DENTAL_SYMPTOM = re.compile(r"\b(?:pain|decay|cavity|sensitive|bleeding|dau|buot|sau|chay mau)\b")
_FRACTURE = re.compile(
    r"\b(?:fracture[ds]?|broken (?:bone|arm|hand|leg|wrist|ankle)|gay xuong|gay tay|gay chan|gay ngon|gay co tay|gay cang tay|ran xuong|trat khop|dislocated joint)\b"
)
_INJURY = re.compile(r"\b(?:fell|fall|crash|accident|injured|injury|te xe|nga xe|bi nga|tai nan|chan thuong)\b")
_LOCAL_INJURY = re.compile(r"\b(?:wrist|forearm|ankle|swelling|swollen|bruis(?:e|ed|ing)|co tay|cang tay|co chan|bam tim|sung)\b")


def scope_score(text: str) -> int:
    text = unicodedata.normalize("NFC", text.casefold())
    text = re.sub(r"\b(?:tại|rằng)\b", " ", text)
    text = unicodedata.normalize("NFD", text.replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    ear = 2 if _EAR_SYMPTOM.search(text) else int(bool(_EAR_SITE.search(text)))
    dental = 2 if _TEETH.search(text) else (
        1 + int(bool(_DENTAL_SYMPTOM.search(text))) if _DENTAL_SITE.search(text) else 0
    )
    injury = 2 if _FRACTURE.search(text) else (
        1 + int(bool(_LOCAL_INJURY.search(text))) if _INJURY.search(text) else 0
    )
    return max(ear, dental, injury)
