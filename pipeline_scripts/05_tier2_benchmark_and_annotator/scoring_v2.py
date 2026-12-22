"""Version 2 scoring only. Never change the frozen blind word alignment."""
import re

RULE_CELL = re.compile(r':?-{3,}:?')


def flatten_tables(text):
    """Only flatten pipe rows in blocks with a Markdown alignment row."""
    lines = text.splitlines(keepends=True)
    start = 0
    while start < len(lines):
        if not lines[start].strip().startswith('|') or not lines[start].strip().endswith('|'):
            start += 1
            continue
        end = start
        rows = []
        while end < len(lines):
            line = lines[end].strip()
            if not (line.startswith('|') and line.endswith('|') and line.count('|') >= 3):
                break
            rows.append([c.strip() for c in line[1:-1].split('|')])
            end += 1
        if len(rows) >= 2 and all(RULE_CELL.fullmatch(c) for c in rows[1]):
            for j, row in enumerate(rows):
                lines[start+j] = ('' if j == 1 else ' '.join(row)) + '\n'
        start = max(start+1, end)
    return ''.join(lines)


def score_text(text, table=False):
    """After joining frozen hunks, drop standalone markup tokens in known table boxes."""
    if not table:
        return text
    return ' '.join(w for w in text.split() if w != '|' and not RULE_CELL.fullmatch(w))
