from __future__ import annotations
import re, pathlib, pdfplumber
from typing import List, Dict, Any

ING_START = re.compile(r'^\s*(ingredients?)\s*$', re.I)
STEP_START = re.compile(r'^\s*(instructions?|method|directions)\s*$', re.I)
SERVINGS_RE = re.compile(r'servings?\s*[:\-]\s*([0-9]+)', re.I)

SUBHEADER_HINTS = [
    r'^\s*for\b',                # "For the ..."
    r'^\s*to\s+make\b',         # "To make the ..."
    r':\s*$',                     # trailing colon
    r'\bfilling\b',
    r'\btopping\b',
    r'\bdough\b|\bcrust\b',
]

def looks_like_subheader(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    # skip very short divider-like lines
    if len(s) <= 2:
        return True
    if re.search(r':\s*$', s):
        return True
    # if no digits and matches common heading phrases, treat as subheader
    if not re.search(r'[0-9]', s):
        for rx in SUBHEADER_HINTS:
            if re.search(rx, s, re.I):
                return True
        # also: Title Case with <= 7 words and no units -> likely a heading
        words = s.split()
        if len(words) <= 7 and all(w[:1].isupper() for w in words if w):
            return True
    return False

ING_LINE_PATTERNS = [
    re.compile(r'^\s*[-•]?\s*(.+?)\s+([0-9]+(?:\.[0-9]+)?)\s*(cups?|cup|c|tablespoons?|tbsp|teaspoons?|tsp|grams?|g|kg)\s*$', re.I),
    re.compile(r'^\s*[-•]?\s*([0-9]+(?:\.[0-9]+)?)\s*(cups?|cup|c|tablespoons?|tbsp|teaspoons?|tsp|grams?|g|kg)\s+(.+?)\s*$', re.I),
    re.compile(r'^\s*[-•]?\s*(.+?)\s*$', re.I),
]

def read_pdf_text(pdf_path: pathlib.Path) -> str:
    chunks = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            t = t.replace('\u2022', '-')
            chunks.append(t)
    return "\n".join(chunks)

def parse_recipe_pdf(pdf_path: pathlib.Path) -> Dict[str, Any]:
    text = read_pdf_text(pdf_path)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    servings = None
    ingredients: List[Dict[str, Any]] = []
    steps: List[str] = []

    mode = None
    for line in lines:
        m = SERVINGS_RE.search(line)
        if m:
            try: servings = int(m.group(1))
            except: pass

        if ING_START.match(line): mode = 'ing'; continue
        if STEP_START.match(line): mode = 'step'; continue

        if mode == 'ing':
            parsed = parse_ingredient_line(line)
            if parsed: ingredients.append(parsed)
        elif mode == 'step':
            if len(line) > 0: steps.append(line)

    if not ingredients:
        for line in lines:
            parsed = parse_ingredient_line(line)
            if parsed: ingredients.append(parsed)

    if not ingredients:
        raise ValueError(f"No ingredients detected in {pdf_path.name}. Ensure headings 'Ingredients'/'Instructions' exist.")

    return {'servings': servings or 1, 'ingredients': ingredients, 'instructions': steps or []}

def parse_ingredient_line(line: str):
    for pat in ING_LINE_PATTERNS:
        m = pat.match(line)
        if m:
            groups = [g for g in m.groups() if g is not None]
            # If this matched the free-text pattern, ensure it's not a subsection header
            if pat.pattern.startswith('^\\s*[-•]?\\s*(.+?)\\s*$') and looks_like_subheader(line):
                return None
            if len(groups) == 3:
                if groups[0].replace('.', '', 1).isdigit():
                    amount = float(groups[0]); unit = groups[1]; name = groups[2]
                elif groups[1].replace('.', '', 1).isdigit():
                    name = groups[0]; amount = float(groups[1]); unit = groups[2]
                else:
                    name = groups[0]; amount = None; unit = None
            elif len(groups) == 1:
                name = groups[0]; amount = None; unit = None
            else:
                name = groups[0]; amount = float(groups[1]) if len(groups)>1 else None; unit = groups[2] if len(groups)>2 else None

            return {'name': name.strip(), 'amount': amount, 'unit': (unit or '').lower()}
    return None
