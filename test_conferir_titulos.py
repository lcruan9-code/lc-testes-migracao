from conferir_titulos import resumir


def test_resumir_totais_vencido_e_vencendo():
    linhas = [("2026-12-01", 10.0), ("2026-12-09", 5.5), ("2026-12-20", 4.0)]
    assert resumir(linhas, "2026-12-09") == {"registros": 3, "total": 19.5, "vencido": 10.0, "vencendo": 5.5}


def test_resumir_vazio():
    assert resumir([], "2026-12-09") == {"registros": 0, "total": 0, "vencido": 0, "vencendo": 0}
