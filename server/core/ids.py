"""Checks for PAN, GSTIN, CIN, LLPIN, UDIN and mobile numbers."""
import re

STATES = {"01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
          "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
          "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura",
          "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh",
          "23": "Madhya Pradesh", "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra",
          "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
          "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
          "97": "Other Territory"}
PAN_LETTER = {"Private limited": "C", "Public limited": "C", "One person company": "C", "LLP": "F", "Partnership": "F",
              "Proprietorship": "P", "Individual": "P", "HUF": "H", "Trust": "T", "Society": "A"}
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CIN = re.compile(r"[UL]\d{5}[A-Z]{2}\d{4}(PTC|PLC|OPC|NPL|GOI|SGC|FLC|FTC|GAP|ULL|ULT)\d{6}")
GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]")


def gstin_check_digit(g):
    total = 0
    for i, ch in enumerate(g[:14]):
        p = CHARS.index(ch) * (2 if i % 2 else 1)
        total += p // 36 + p % 36
    return CHARS[(36 - total % 36) % 36]


def gstin_ok(g):
    return bool(GSTIN.fullmatch(g)) and g[:2] in STATES and gstin_check_digit(g) == g[14]


def client_errors(entity, pan, gstin, reg_id):
    if entity not in PAN_LETTER:
        return "Choose the entity type."
    if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan):
        return "PAN must be 5 letters, 4 digits, 1 letter."
    if pan[3] != PAN_LETTER[entity]:
        return f"The 4th letter of this PAN is {pan[3]}; for this entity type it should be {PAN_LETTER[entity]}."
    if gstin and (not gstin_ok(gstin) or gstin[2:12] != pan):
        return "The GSTIN is not valid or does not contain this PAN."
    if PAN_LETTER[entity] == "C" and not CIN.fullmatch(reg_id):
        return "Enter the 21-character CIN."
    if entity == "LLP" and not re.fullmatch(r"[A-Z]{3}-\d{4}", reg_id):
        return "The LLPIN looks like AAQ-4521."
    return ""


def mobile(raw):
    """Ten-digit Indian mobile number, or an empty string."""
    digits = re.sub(r"\D", "", raw or "")
    digits = re.sub(r"^(91|0)(?=\d{10}$)", "", digits)
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else ""


def udin_ok(u):
    return bool(re.fullmatch(r"\d{8}[A-Z0-9]{10}", u))
