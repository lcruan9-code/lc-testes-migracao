"""Leitor minimo de dumps MySQL (CREATE TABLE + INSERT ... VALUES). Sem dependencias externas."""
import re


def parse_values(s, i=0):
    rows, n = [], len(s)
    esc = {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', 'Z': '\x1a'}
    while i < n:
        c = s[i]
        if c == '(':
            i += 1
            row = []
            while True:
                while s[i] in ' \t':
                    i += 1
                if s[i] == "'":
                    i += 1
                    buf = []
                    while True:
                        ch = s[i]
                        if ch == '\\':
                            buf.append(esc.get(s[i + 1], s[i + 1]))
                            i += 2
                        elif ch == "'":
                            if i + 1 < n and s[i + 1] == "'":
                                buf.append("'")
                                i += 2
                            else:
                                i += 1
                                break
                        else:
                            buf.append(ch)
                            i += 1
                    row.append(''.join(buf))
                else:
                    j = i
                    while s[j] not in ',)':
                        j += 1
                    tok = s[i:j].strip()
                    i = j
                    if tok.upper() == 'NULL':
                        row.append(None)
                    else:
                        try:
                            row.append(int(tok))
                        except ValueError:
                            try:
                                row.append(float(tok))
                            except ValueError:
                                row.append(tok)
                if s[i] == ',':
                    i += 1
                    continue
                if s[i] == ')':
                    i += 1
                    break
            rows.append(row)
        elif c == ';':
            break
        else:
            i += 1
    return rows


def load_dump(path):
    """Retorna (colunas_por_tabela, tabelas) onde tabelas[t] e lista de dicts."""
    text = open(path, encoding='utf-8', errors='replace').read()
    cols = {}
    for m in re.finditer(r"CREATE TABLE `(\w+)` \((.*?)\) ENGINE", text, re.S):
        cols[m.group(1)] = re.findall(r"^\s+`(\w+)` ", m.group(2), re.M)
    raw = {}
    for m in re.finditer(r"INSERT INTO `(\w+)` VALUES ", text):
        raw.setdefault(m.group(1), []).extend(parse_values(text, m.end()))
    tables = {t: [dict(zip(cols[t], r)) for r in rows] for t, rows in raw.items() if t in cols}
    return cols, tables
