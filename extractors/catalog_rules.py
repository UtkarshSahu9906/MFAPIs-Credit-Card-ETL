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
