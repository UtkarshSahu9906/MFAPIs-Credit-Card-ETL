"""Issuer-specific rules for source layouts with employment bands or cycle caps."""
import re


def hsbc_eligibility(lines):
    rules = {}
    for raw in lines:
        line = " ".join(raw.split())
        if "minimum income" in line.lower():
            for amount, kind in re.findall(r"INR\s*([\d,]+) per year for (salaried|self-employed) individuals",line,re.I):
                rules.setdefault(kind, {}).update(minimum_annual_income=int(amount.replace(",","")),income_evidence=line)
        if "aged between" in line.lower():
            for low, high, kind in re.findall(r"(\d+) to (\d+) years old for (salaried|self-employed) individuals",line,re.I):
                rules.setdefault(kind, {}).update(minimum_age=int(low),maximum_age=int(high),age_evidence=line)
    return [dict(employment_type=k,**v) for k,v in sorted(rules.items())]


def sbi_cashback_table(lines, url):
    rewards = []
    text = " ".join(lines).replace("|"," ")
    pattern = r"\b(Online|Offline(?:\s*\(POS at Merchant Outlets\))?)\s+(\d+)\s*%\s+(?:[₹\x60]|Rs\.?|INR)?\s*([\d,]+)"
    for fields in re.finditer(pattern,text,re.I):
        rate = int(fields[2])
        if rate <= 100:
            rewards.append(dict(reward_type="cashback",reward_unit="percent",reward_rate=rate,spend_category=fields[1],monthly_cap=None,statement_cycle_cap=float(fields[3].replace(",","")),exclusions=None,evidence=fields[0],source_url=url))
    return rewards


def product_rules(source, payload, lines, warnings, sample):
    if not sample and source["card_name"] == "Gaj: Credit Card":
        # The FAQ names the product and specifies the year the annual fee starts.
        for line in lines:
            match = re.match(r"The Gaj: Credit Card comes with a Joining Fee of ₹([\d,]+) \+ GST and an Annual Fee \(applicable from second card anniversary year\) of ₹([\d,]+) \+ GST(?:[.]|$)", " ".join(line.split()), re.I)
            if match:
                for key, value in zip(("joining_fee","annual_fee"),match.groups()):
                    payload[key] = float(value.replace(",",""))
                    payload["evidence"][key] = [line]
                warnings = [w for w in warnings if w not in {"conflicting joining_fee","conflicting annual_fee"}]
                break
    if source["issuer"] == "HSBC":
        payload["eligibility_rules"] = hsbc_eligibility(lines)
    return warnings


def terms_rules(source, payload, terms, issues):
    from pipeline.evidence import parse
    if source["issuer"] == "HSBC":
        pdf_fields, pdf_issues = parse(terms)
        issues.extend(pdf_issues)
        for field in ("annual_fee","joining_fee"):
            if pdf_fields[field] is None:
                continue
            if payload[field] is not None and payload[field] != pdf_fields[field]:
                issues.append("HTML/PDF conflict: "+field)
            elif payload[field] is None:
                payload[field] = pdf_fields[field]
                payload["evidence"][field] = pdf_fields["evidence"][field]
                payload.setdefault("field_sources",{})[field] = source["terms_url"]
    rules = sbi_cashback_table(terms,source["terms_url"]) if source["issuer"] == "SBI Card" else []
    payload["rewards"].extend(rules)
    if source["issuer"] == "SBI Card" and not rules and not payload.get("fee_schedule"):
        issues.append("cashback PDF layout requires review")
