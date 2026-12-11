"""Parse issuer material conservatively. Keep source wording with each value."""
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser

from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

AGENT = "MFAPIsETL"
FEE = re.compile(r"^(joining|annual|renewal|membership|annual subscription)\s*(?:fees?)?\s*[:|–-]?\s*(?:(?:₹|INR|Rs\.?)\s*([\d,]+(?:\.\d{1,2})?)|(nil|zero))\s*((?:\+|plus|excluding).*?)?$", re.I)
AMOUNT = r"(?:₹|INR|Rs\.?)\s*([\d,]+(?:\.\d{1,2})?)"
ELIGIBILITY = {
    "minimum_monthly_salary": rf"minimum monthly salary\s*[:|-]?\s*{AMOUNT}",
    "minimum_annual_income": rf"minimum annual income\s*[:|-]?\s*{AMOUNT}",
    "minimum_age": r"minimum age\s*[:|-]?\s*(\d+)\s*years?",
    "maximum_age": r"maximum age\s*[:|-]?\s*(\d+)\s*years?",
}


def parse(lines):
    fields = dict.fromkeys(("joining_fee", "annual_fee", *ELIGIBILITY, "employment_type"))
    evidence, rewards, benefits, offers, issues = {}, [], [], [], []

    def put(key, value, line):
        if key in evidence and fields[key] != value:
            issues.append("conflicting " + key)
        else:
            fields[key] = value
        evidence.setdefault(key, []).append(line)

    for raw in dict.fromkeys(lines):
        line = " ".join(raw.strip(" *-").split())
        if re.search(r"(?:salary|income|fee)s?\s*(?:[:|]\s*(?:(?:INR|Rs\.?|₹)\s*)?|(?:INR|Rs\.?|₹)\s*)-\d", line, re.I):
            issues.append("negative salary or fee")
        fee = FEE.fullmatch(line)
        if fee:
            field = "joining_fee" if fee[1].lower() == "joining" else "annual_fee"
            if fee[1].lower() == "membership":
                issues.append("membership period requires review")
                continue
            put(field, float((fee[2] or "0").replace(",", "")), line)
        for key, pattern in ELIGIBILITY.items():
            match = re.fullmatch(pattern, line, re.I)
            if match:
                put(key, int(match[1]) if key.endswith("age") else float(match[1].replace(",", "")), line)
        employment = re.fullmatch(r"employment type\s*[:|]\s*(salaried|self[- ]employed)", line, re.I)
        if employment:
            put("employment_type", employment[1].lower().replace(" ", "-"), line)
        cashback = re.fullmatch(r"(\d+(?:\.\d+)?)% cashback on (.+?)(?:, capped at "+AMOUNT+r" per month)?[.]?", line, re.I)
        points = re.fullmatch(r"(\d+) reward points? per "+AMOUNT+r" spent on (.+)", line, re.I)
        if cashback:
            rate = float(cashback[1])
            if rate > 100:
                issues.append("invalid cashback percentage")
            else:
                rewards.append(dict(reward_type="cashback", reward_rate=rate, reward_unit="percent", spend_category=cashback[2], monthly_cap=float(cashback[3].replace(",","")) if cashback[3] else None, exclusions=None, evidence=line))
        if points:
            rewards.append(dict(reward_type="points", reward_rate=int(points[1]), reward_unit="points per INR "+points[2], spend_category=points[3], monthly_cap=None, exclusions=None, evidence=line))
        for kind in ("lounge", "fuel", "dining", "shopping"):
            if len(line) <= 500 and re.search(r"\b"+kind+r"\b", line, re.I) and re.search(r"\d",line):
                benefits.append(dict(benefit_type=kind, benefit_description=line, frequency=None, conditions=line))
        if re.match(r"merchant offer\s*:",line,re.I):
            offers.append(dict(description=line))
    if fields["minimum_age"] and fields["maximum_age"] and fields["minimum_age"] > fields["maximum_age"]:
        issues.append("invalid age range")
    return dict(**fields, rewards=rewards, benefits=benefits, merchant_offers=offers, evidence=evidence), sorted(set(issues))


def document(body, pdf=False, source=None, links=None):
    if pdf:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(body)) as doc:
            lines = []
            for page in doc.pages:
                page_text = page.extract_text() or ""
                lines.extend(page_text.splitlines())
                if "Renewal Fee" in page_text and "Credit Card Name" in page_text:
                    for table in page.extract_tables():
                        for cells in table:
                            lines.append(" ".join(" ".join((cell or "").split()) for cell in cells))
            return lines
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(body, "html.parser")
    for tag in soup.select('script, style, nav, header, footer, aside, form, [class*="cardListing__"], #CreditCardChild, #explore_more'):
        tag.decompose()
    region = soup.select_one("main") or soup.body or soup
    if links is not None and source:
        from pipeline.enrichment import product_links
        links.update(product_links(region,source))
    for row in region.select("tr"):
        row.replace_with(" | ".join(cell.get_text(" ", strip=True) for cell in row.select("th, td"))+"\n")
    title = soup.title.get_text(" ",strip=True) if soup.title else ""
    return [title, *region.stripped_strings]


class Collector:
    def __init__(self, archive, persist=None):
        self.persist = persist
        self.archive = Path(archive)
        self.session = Session()
        self.session.headers.update({"User-Agent": AGENT})
        retry = Retry(total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.rules = {}
        self.links = {}

    def fetch(self, url, redirects=0):
        host = urlsplit(url)
        if host.scheme != "https" or not host.hostname:
            raise ValueError("expected official HTTPS source")
        root = "https://" + host.netloc
        if root not in self.rules:
            self.rules[root] = None
            response = self.session.get(root+"/robots.txt", timeout=(6,20), allow_redirects=False)
            rules = RobotFileParser()
            if response.status_code != 404:
                if response.status_code != 200:
                    raise ValueError("robots policy unavailable")
                rules.parse(response.text.splitlines())
            else:
                rules.parse([])
            self.rules[root] = rules
        if self.rules[root] is None:
            raise ValueError("issuer robots policy unavailable after retries")
        if not self.rules[root].can_fetch(AGENT, url):
            raise ValueError("source disallows collection")
        response = self.session.get(url, timeout=(6,25), allow_redirects=False)
        if response.is_redirect:
            target = urljoin(url,response.headers["Location"])
            if redirects >= 4 or urlsplit(target).netloc != host.netloc or urlsplit(target).scheme != "https":
                raise ValueError("review redirected source URL: "+target)
            return self.fetch(target, redirects+1)
        if response.status_code != 200:
            raise ValueError("source HTTP "+str(response.status_code))
        body = response.content
        pdf = body.startswith(b"%PDF-")
        if not pdf and "html" not in response.headers.get("Content-Type","").lower():
            raise ValueError("unsupported response type")
        digest = hashlib.sha256(body).hexdigest()
        self.archive.mkdir(parents=True, exist_ok=True)
        path = self.archive / (digest + (".pdf" if pdf else ".html"))
        path.write_bytes(body)
        if self.persist:
            self.persist(digest, "pdf" if pdf else "html", body)
        self.links = {}
        return document(body, pdf, url, self.links), digest, "pdf" if pdf else "html"
