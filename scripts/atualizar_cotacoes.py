"""Busca cotações no Yahoo Finance (lado servidor, sem CORS) e grava cotacoes.json.

Roda no GitHub Actions. Lê os tickers direto do index.html (atributos data-ticker) e
soma os extras (ETFs em USD e câmbio). Não toca no index.html nem em Qtd/PM.
"""
import datetime as dt, json, re, time, urllib.request, zoneinfo

TZ = zoneinfo.ZoneInfo("America/Sao_Paulo")
EXTRAS = ["SOLT", "TXXS", "BRL=X"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


def tickers():
    html = open("index.html", encoding="utf-8").read()
    achados = set(re.findall(r'data-ticker="([A-Z0-9]+(?:\.SA)?)"', html))
    return sorted(achados | set(EXTRAS))


def dia(ts):
    return dt.datetime.fromtimestamp(ts, TZ).date()


def buscar(t):
    for host in ("query1", "query2"):
        url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=5d"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=15) as r:
                res = json.load(r)["chart"]["result"][0]
        except Exception as e:  # tenta o outro host
            erro = str(e)
            continue
        m = res["meta"]
        preco = m.get("regularMarketPrice")
        if not preco or preco <= 0:
            return None, "sem-preco"
        # Variação do dia = preço − último fechamento ANTES do pregão atual
        # (meta.chartPreviousClose com range=5d é o fechamento de 5 dias atrás).
        prev = None
        hoje = dia(m["regularMarketTime"])
        ts, cl = res.get("timestamp") or [], (res["indicators"]["quote"][0].get("close") or [])
        for i in range(min(len(ts), len(cl)) - 1, -1, -1):
            if cl[i] and cl[i] > 0 and dia(ts[i]) < hoje:
                prev = cl[i]
                break
        prev = prev or m.get("previousClose")
        out = {"preco": round(preco, 4), "hora": m["regularMarketTime"]}
        if prev:
            out["varDiaRS"] = round(preco - prev, 4)
            out["varDia"] = round((preco - prev) / prev * 100, 4)
        return out, None
    return None, erro


def main():
    cot, falhas = {}, {}
    for t in tickers():
        r, err = buscar(t)
        if r:
            cot[t] = r
        else:
            falhas[t] = err
        time.sleep(0.3)
    if not cot:
        raise SystemExit("Nenhuma cotação obtida: " + json.dumps(falhas)[:500])
    try:  # mantém o último preço conhecido de quem falhou agora
        antigo = json.load(open("cotacoes.json", encoding="utf-8")).get("cotacoes", {})
        for t in falhas:
            if t in antigo:
                cot[t] = antigo[t]
    except Exception:
        pass
    dados = {"atualizado": int(time.time()), "fonte": "Yahoo Finance (GitHub Actions)",
             "cotacoes": dict(sorted(cot.items())), "falhas": falhas}
    json.dump(dados, open("cotacoes.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(cot)} cotações, {len(falhas)} falhas: {list(falhas)}")


if __name__ == "__main__":
    main()
