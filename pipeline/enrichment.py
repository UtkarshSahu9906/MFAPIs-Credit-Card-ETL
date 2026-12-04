"""Extract facts from labelled product text and first-party links."""
import re
from urllib.parse import urljoin, urlsplit

MONEY = r"(?:₹|INR|Rs\.?)\s*([0-9][0-9,]*(?:\.\d{1,2})?)"
LABEL = r"(joining|annual(?: renewal)?|renewal) fees?"
LABELED = re.compile(r"^(?:standard |the )?"+LABEL+r"(?:\s*\((?:per annum|one.time|2nd year onwards|waived if[^)]*)\))?\s*(?:2nd year onwards)?\s*[:|–-]?\s*(?:(?:is|of)\s+)?"+MONEY+r"(?=\s|[,+.(]|$)",re.I)


def enrich(payload, lines, source):
    issues = []
    for idx, raw in enumerate(lines):
        line = " ".join(raw.split()).strip(" *")
        if re.fullmatch(LABEL+r"(?:\s*\(waived if[^)]*\))?\s*[:|]?",line,re.I) and idx+1 < len(lines):
            line += " "+lines[idx+1]
        if len(line)>600:
            continue
        if re.search(r"\bno joining (?:fees? )?(?:and|or) (?:no )?annual fees?\b",line,re.I) and not re.search(r"\b(if|provided|unless|only|however)\b",line,re.I):
            fees = {"annual_fee":0,"joining_fee":0}
        else:
            match = LABELED.match(line)
            fees = {("joining_fee" if match[1].lower()=="joining" or "(one-time)" in line.lower() else "annual_fee"):float(match[2].replace(",",""))} if match else {}
        for key,value in fees.items():
            if payload[key] not in (None,value):
                issues.append("conflicting "+key)
            else:
                payload[key]=value
                evidence=payload["evidence"].setdefault(key,[])
                if line not in evidence:
                    evidence.append(line)
        if re.search(r"\b(?:reward points?|cashback|cashpoints)\b",line,re.I) and re.search(r"\d",line) and len(line)<=300 and not line.endswith("?"):
            payload.setdefault("reward_notes",[]).append(line)
        if re.search(r"\b(?:salary|salaried|self.employed|years of age|annual income|registered GST)\b",line,re.I) and len(line)<=300 and not line.endswith("?"):
            payload.setdefault("eligibility_notes",[]).append(line)
        if re.search(r"\b(?:discount|off)\b",line,re.I) and re.search(r"\b(?:Amazon|Flipkart|Swiggy|Zomato|EazyDiner|PVR|INOX|BookMyShow|MakeMyTrip|PayEazy)\b",line,re.I) and re.search(r"\d",line) and len(line)<=350 and not line.endswith("?"):
            offer=dict(description=line,source_url=source)
            if offer not in payload["merchant_offers"]:
                payload["merchant_offers"].append(offer)
    return sorted(set(issues))


def product_links(region, source):
    host=urlsplit(source).hostname or ""
    domain=host.removeprefix("www.")
    links={"application_links":[],"terms_links":[]}
    for tag in region.select("a[href]"):
        label=" ".join(tag.stripped_strings) or tag.get("aria-label","")
        url=urljoin(source,tag["href"])
        target=urlsplit(url)
        if target.scheme!="https" or target.username or not (target.hostname==domain or (target.hostname or "").endswith("."+domain)):
            continue
        if tag["href"].startswith("#"):
            continue
        kind=None
        if re.fullmatch(r"apply(?: now| online| here| for (?:this|the) card)?",label.strip(),re.I):
            kind="application_links"
        elif re.search(r"terms (?:and|&) conditions|key fact statement|most important terms|\bMITC\b",label,re.I):
            kind="terms_links"
        if kind and url not in links[kind]:
            links[kind].append(url)
    return links
