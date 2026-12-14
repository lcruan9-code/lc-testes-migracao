import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, '.')
import conexao, banco_juiz
tabela, ident, modo = sys.argv[1], int(sys.argv[2]), sys.argv[3]
r = conexao.ler_rede()
with tempfile.TemporaryDirectory() as t:
    cnf = conexao.escrever_cnf(r, Path(t) / 'my.cnf')
    s = banco_juiz.snapshot(cnf, r['DB'], tabela, ident)
f = Path('.sdd') / f'snap_{tabela}_{ident}.json'
if modo == 'antes':
    f.write_text(json.dumps(s), encoding='utf-8'); print('antes ok', len(s), 'colunas')
else:
    a = json.loads(f.read_text(encoding='utf-8'))
    print(banco_juiz.veredito(a, s), [k for k in s if a.get(k) != s[k]][:6])
