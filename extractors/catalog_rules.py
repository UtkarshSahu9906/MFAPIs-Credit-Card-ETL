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
    for raw in lines:
        line = raw.strip().strip("|").strip()
        fields = re.fullmatch(r"(Online|Offline\s*\(POS at Merchant Outlets\))\s*[| ]\s*(\d+)%\s*[| ]\s*(?:₹|Rs\.?|INR)?\s*([\d,]+)",line,re.I)
        if fields and float(fields[2]) <= 100:
            rewards.append(dict(reward_type="cashback",reward_unit="percent",reward_rate=float(fields[2]),spend_category=fields[1],monthly_cap=None,statement_cycle_cap=float(fields[3].replace(",","")),exclusions=None,evidence=raw,source_url=url))
    return rewards
