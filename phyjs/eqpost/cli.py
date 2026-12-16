"""Linha de comando:  ./eq <comando>   (ou: python -m eqpost <comando>)

  hoje      gera os posts do dia (ou de --data; só um com --post) e registra na agenda
  lote      gera os próximos N dias de uma vez (para agendar nas plataformas)
  render    renderiza um item específico em saida/previa/<id> (sem registrar)
  agenda    mostra o que sai em cada dia
  listar    lista os roteiros e se já foram usados
  validar   confere roteiros, fórmulas, diagramas e duração estimada
  novo      cria um roteiro a partir do modelo
  ceu       mostra o texto do boletim "Sky This Week" de uma data
  info      mostra o ambiente (LaTeX, ffmpeg, narração, músicas)
  publicar  publica o próximo post do dia pelos apps do celular (ADB), conferindo VPN e contas
  piloto    piloto automático (timer do systemd): publica o que está na hora e gera o que falta
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from datetime import date, timedelta

from eqpost import config as cfgmod
from eqpost import formula, legendas
from eqpost.agenda import (
    SLOT_INFORME, FilaVazia, carregar_estado, escolher, planejar, posts_do_dia, registrar, registro,
    restantes, salvar_estado, slot_do_item, slots,
)
from eqpost.conteudo import PASTA_CONTEUDO, ErroConteudo, carregar_todos, por_id
from eqpost.estilo import palavras, tempo_leitura


def _data(s: str | None) -> date:
    return date.fromisoformat(s) if s else date.today()


def _pasta_saida(cfg):
    return cfgmod.resolver(cfg["saida"]["pasta"])


def _sem_traducao(item, cfg) -> str | None:
    """Mensagem de erro se o roteiro não está no idioma do config (falta o arquivo traduzido)."""
    idioma = cfg.get("idioma", "en")
    if item.idioma == idioma:
        return None
    base = item.arquivo
    if base is None:  # boletim do céu: gerado por eqpost/ceu.py, que só escreve em inglês
        return f"'{item.id}' é gerado em inglês por eqpost/ceu.py, que ainda não tem versão em '{idioma}'"
    alvo = base.with_name(f"{base.stem}.{idioma}.yaml") if base else f"<id>.{idioma}.yaml"
    return (f"'{item.id}' não tem versão em '{idioma}' (idioma do config.yaml). "
            f"Crie {alvo} (cópia traduzida, mesmo id) e rode ./eq validar {item.id}")


def _produzir(item, cfg, pasta, qualidade, semente):
    from eqpost.render import produzir

    erro = _sem_traducao(item, cfg)
    if erro:
        raise ErroConteudo(erro)

    t0 = time.time()
    print(f"▶ renderizando '{item.id}' ({item.tipo}, qualidade {qualidade})…", flush=True)
    meta = produzir(item, cfg, pasta, qualidade, semente)
    legendas.salvar(legendas.gerar(item, cfg, meta.get("musica")), pasta)
    print(f"✔ pronto em {time.time() - t0:.0f}s — {meta['duracao']:.1f}s de vídeo "
          f"(fórmulas: {meta['motor_formulas']}, narração: {'sim' if meta['narracao'] else 'não'}, "
          f"trilha: {'sim' if meta['musica'] else 'não'})")
    if meta.get("aviso_narracao"):
        print(f"  [aviso] {meta['aviso_narracao']}")
    limite = cfg["video"]["duracao_max"]
    if meta["duracao"] > limite:
        print(f"  [aviso] duração {meta['duracao']:.1f}s acima de video.duracao_max ({limite}s)")
    print(f"  📁 {pasta}")
    return meta


# ───────────────────────────── comandos ─────────────────────────────

def nome_post(slot: str, cfg) -> str:
    conf = slots(cfg).get(slot)
    if conf:
        return conf["nome"]
    return {SLOT_INFORME: "Céu da Semana" if cfg.get("idioma") == "pt" else "Sky This Week"}.get(slot, slot)


def cmd_hoje(args, cfg) -> int:
    data = _data(args.data)
    itens = carregar_todos(idioma=cfg["idioma"])
    posts = posts_do_dia(data, cfg, itens)
    if args.post:
        if args.post not in posts:
            print(f"✖ {data} não tem o post '{args.post}' (posts do dia: {', '.join(posts)})")
            return 1
        posts = [args.post]
    qualidade = args.qualidade or cfg["saida"]["qualidade_padrao"]
    feitos = falhas = vazios = 0
    for n, slot in enumerate(posts, 1):
        estado = carregar_estado()  # relê a cada post: outro processo pode ter escrito
        try:
            item = escolher(data, slot, itens, estado["historico"], cfg)
        except FilaVazia as e:
            print(f"✖ {data} · {nome_post(slot, cfg)}: {e}")
            vazios += 1
            continue
        print(f"\n── {data} · post {n}/{len(posts)} · {nome_post(slot, cfg)}: {item.id}", flush=True)
        pasta = _pasta_saida(cfg) / f"{data.isoformat()}_{item.id}"
        if (pasta / "video.mp4").exists() and not args.forcar:
            if registro(estado["historico"], data, slot) is None:
                from eqpost.render import duracao
                registrar(estado, data, slot, item, pasta, {"duracao": round(duracao(pasta / "video.mp4"), 2)})
                salvar_estado(estado, cfg)
            print(f"• já gerado em {pasta} (use --forcar para refazer)")
            feitos += 1
            continue
        from eqpost import estilos
        nome_estilo = estilos.escolher(cfg, data, posts.index(slot) if slot in posts else n - 1, item)
        if nome_estilo:
            print(f"  visual: {nome_estilo}")
        # marca a pasta enquanto produz: a publicação não confere (nem refaz) um pacote pela metade
        from eqpost.verificar import MARCA_GERANDO
        pasta.mkdir(parents=True, exist_ok=True)
        marca_gerando = pasta / MARCA_GERANDO
        marca_gerando.write_text(str(os.getpid()))
        try:
            meta = _produzir(item, estilos.aplicar(cfg, nome_estilo), pasta, qualidade,
                             f"{data.isoformat()}-{item.id}")
            meta["estilo"] = nome_estilo
        except ErroConteudo as e:
            print(f"✖ {e}")
            falhas += 1
            continue
        except Exception:
            traceback.print_exc()
            print(f"✖ falhou ao gerar '{item.id}'")
            falhas += 1
            continue
        finally:
            marca_gerando.unlink(missing_ok=True)
        estado = carregar_estado()
        registrar(estado, data, slot, item, pasta, {"duracao": meta["duracao"], "qualidade": qualidade,
                                                    "estilo": meta.get("estilo")})
        salvar_estado(estado, cfg)
        feitos += 1

    aviso = cfg["agenda"].get("aviso_fila", 5)
    for slot, n in restantes(itens, carregar_estado()["historico"], cfg).items():
        if n < aviso:
            print(f"  [aviso] o post '{nome_post(slot, cfg)}' tem só {n} roteiro(s) inédito(s) na fila — "
                  "hora de escrever mais!")
    if falhas:
        return 1
    return 2 if vazios and not feitos else 0


def cmd_lote(args, cfg) -> int:
    inicio = _data(args.inicio)
    falhas = 0
    for n in range(args.dias):
        d = inicio + timedelta(days=n)
        cmd = [sys.executable, "-m", "eqpost", *(["--config", args.config] if args.config else []),
               "hoje", "--data", d.isoformat()]
        if args.qualidade:
            cmd += ["--qualidade", args.qualidade]
        if args.forcar:
            cmd.append("--forcar")
        print(f"\n═══ {d.isoformat()} ═══", flush=True)
        r = subprocess.run(cmd, cwd=cfgmod.RAIZ)
        if r.returncode == 2:
            print("nenhum post pôde ser gerado (filas vazias): interrompendo o lote")
            return 2
        falhas += r.returncode != 0
    return 1 if falhas else 0


def cmd_render(args, cfg) -> int:
    itens = carregar_todos(idioma=cfg["idioma"])
    qualidade = args.qualidade or "baixa"
    alvo = itens if args.id == ["todos"] else [por_id(itens, i) for i in args.id]
    from eqpost import estilos
    for item in alvo:
        nome = args.estilo or item.estilo
        pasta = _pasta_saida(cfg) / "previa" / (f"{item.id}_{nome}" if nome else item.id)
        _produzir(item, estilos.aplicar(cfg, nome), pasta, qualidade, f"previa-{item.id}")
    return 0


def cmd_agenda(args, cfg) -> int:
    itens = carregar_todos(idioma=cfg["idioma"])
    plano = planejar(_data(args.inicio), args.dias, itens, cfg)
    print(f"{'data':<12} {'dia':<4} {'post':<16} {'situação':<10} {'categoria':<18} {'tipo':<9} {'id':<22} título")
    anterior = None
    for d, slot, item, situacao in plano:
        if anterior is not None and d != anterior:
            print()
        rotulo = (f"{d.isoformat():<12} {d.strftime('%a'):<4}") if d != anterior else " " * 17
        anterior = d
        if item is None:
            print(f"{rotulo} {nome_post(slot, cfg):<16} {'—':<10} {situacao}")
        else:
            falta = "  ⚠ sem tradução" if _sem_traducao(item, cfg) else ""
            print(f"{rotulo} {nome_post(slot, cfg):<16} {situacao:<10} {item.categoria:<18} {item.tipo:<9} "
                  f"{item.id:<22} {item.titulo}{falta}")
    return 0


def cmd_listar(args, cfg) -> int:
    itens = carregar_todos(idioma=cfg["idioma"])
    uso = {}
    for r in carregar_estado()["historico"]:
        uso.setdefault(r["id"], []).append(r["data"])
    print(f"{'post':<16} {'categoria':<18} {'tipo':<9} {'ordem':>5}  {'id':<24} {'usado em':<12} título")
    for i in sorted(itens, key=lambda i: (list(slots(cfg)).index(s) if (s := slot_do_item(i, cfg)) else 99,
                                          i.ordem, i.categoria, i.id)):
        slot = slot_do_item(i, cfg)
        print(f"{nome_post(slot, cfg) if slot else '— (fora)':<16} {i.categoria:<18} {i.tipo:<9} {i.ordem:>5}  "
              f"{i.id:<24} {', '.join(uso.get(i.id, ['—'])):<12} {i.titulo}")
    print(f"\n{len(itens)} roteiros · {sum(1 for i in itens if i.id not in uso)} inéditos")
    return 0


def estimar_duracao(item, cfg) -> float:
    tl = lambda s: tempo_leitura(s, cfg) if s else 0.0  # noqa: E731
    # cada curiosidade: leitura (mín. 2,2 s) + 0,35 s da saída da anterior
    curios = sum(max(2.2, tl(c)) + 0.35 for c in item.lista_curiosidades())
    total = max(2.4, tl(item.fala_gancho or item.gancho)) + 0.8
    if item.tipo == "prova":
        for p in item.passos:
            total += max(1.3 + (2.6 if p.etapa else 0), tl(p.fala or p.nota)) + (0.35 if p.nota else 0)
        total += max(1.8, tl(item.conclusao or "Quod erat demonstrandum."))
        total += (0.6 + curios) if curios else 0
    elif item.tipo == "equacao":
        for sb in item.simbolos:
            total += max(2.2, tl(sb.fala or f"{sb.nome}. {sb.texto}"))
        total += 0.5
        for p in item.exemplo:
            total += max(1.6, tl(p.fala or p.nota))
        total += (0.5 if item.exemplo else 0) + curios
    else:
        for c in item.capitulos:   # + 0,4 s: o bloco anterior sai antes do novo entrar
            total += max(2.8 if c.ceu else 1.3 + (1.2 if c.etapa else 0), tl(c.fala or c.texto)) + 0.4
        total += 1.25 + (curios or 1.2)
    return total + max(3.5, tl(cfg["canal"]["cta"]))


def cmd_validar(args, cfg) -> int:
    from eqpost.diagramas import REGISTRO, etapas_validas

    try:
        itens = carregar_todos(idioma=cfg["idioma"])
    except ErroConteudo as e:
        print(f"✖ erros de estrutura:\n{e}")
        return 1
    if args.id:
        itens = [por_id(itens, i) for i in args.id]
    motor = formula.motor(cfg)
    print(f"motor de fórmulas: {motor}\n")
    total_erros = 0
    for item in itens:
        erros, avisos = [], []
        tex_lista = [*([item.equacao] if item.equacao else []), *[p.tex for p in item.passos if p.tex],
                     *[c.tex for c in item.capitulos if c.tex], *[p.tex for p in item.exemplo if p.tex]]
        for tex in tex_lista:
            try:
                formula.verificar(tex, motor)
            except Exception as e:
                erros.append(f"fórmula não compila: {tex!r} → {str(e).splitlines()[-1][:120]}")
        if item.tipo == "equacao":
            erros += _validar_equacao(item)
        etapas = [p.etapa for p in item.passos if p.etapa] + [c.etapa for c in item.capitulos if c.etapa]
        if item.diagrama and item.diagrama not in REGISTRO:
            erros.append(f"diagrama '{item.diagrama}' não existe (disponíveis: {', '.join(REGISTRO)})")
        elif etapas and not item.diagrama:
            erros.append("há 'etapa' nos passos, mas o item não define 'diagrama'")
        elif item.diagrama:
            for e in etapas:
                if e not in etapas_validas(item.diagrama):
                    erros.append(f"etapa '{e}' inválida para '{item.diagrama}' (use: {etapas_validas(item.diagrama)})")
        vistas = [("roteiro", item.ceu)] if item.ceu else []
        vistas += [(f"capítulo {n}", c.ceu) for n, c in enumerate(item.capitulos, 1) if c.ceu]
        if vistas:
            from eqpost.carta_ceu import Vista
            for onde, v in vistas:
                try:
                    Vista.de_dict(v)
                except (ValueError, KeyError, TypeError) as e:
                    erros.append(f"{onde}: desenho do céu inválido → {e}")
        if cfg.get("categorias") and item.categoria not in cfg["categorias"]:
            avisos.append(f"categoria '{item.categoria}' não está em config.yaml → categorias (sem hashtags próprias)")
        if len(item.gancho) > 110:
            avisos.append(f"gancho longo ({len(item.gancho)} caracteres; ideal ≤ 110)")
        for n, c in enumerate(item.capitulos, 1):
            if palavras(c.texto) > 30:
                avisos.append(f"capítulo {n} com {palavras(c.texto)} palavras (ideal ≤ 30)")
        for n, p in enumerate(item.passos, 1):
            if palavras(p.nota) > 22:
                avisos.append(f"nota do passo {n} com {palavras(p.nota)} palavras (ideal ≤ 22)")
        for n, sb in enumerate(item.simbolos, 1):
            if palavras(sb.texto) > 22:
                avisos.append(f"símbolo {n} ('{sb.tex}') com {palavras(sb.texto)} palavras (ideal ≤ 22)")
        for n, p in enumerate(item.exemplo, 1):
            if palavras(p.nota) > 22:
                avisos.append(f"nota do exemplo {n} com {palavras(p.nota)} palavras (ideal ≤ 22)")
        dur = estimar_duracao(item, cfg)
        if dur > cfg["video"]["duracao_max"]:
            avisos.append(f"duração estimada {dur:.0f}s > duracao_max ({cfg['video']['duracao_max']}s)")
        if not item.legenda:
            avisos.append("sem 'legenda' (descrição para as redes)")
        if _sem_traducao(item, cfg):
            avisos.append(f"sem versão em '{cfg['idioma']}' (crie {item.id}.{cfg['idioma']}.yaml ao lado do original)")
        simbolo = "✖" if erros else ("!" if avisos else "✔")
        print(f"{simbolo} {item.id:<22} ~{dur:4.0f}s")
        for e in erros:
            print(f"    erro:  {e}")
        for a in avisos:
            print(f"    aviso: {a}")
        total_erros += len(erros)
    print(f"\n{len(itens)} roteiro(s), {total_erros} erro(s)")
    return 1 if total_erros else 0


def _validar_equacao(item) -> list[str]:
    """A equação do dia é sempre desenhada pelo mathtext (um glifo por submobjeto): cada símbolo
    precisa ser achado dentro dela."""
    erros = []
    try:
        formula.verificar(item.equacao, "mathtext")
    except Exception as e:
        return [f"a equação precisa compilar no mathtext: {str(e).splitlines()[-1][:120]}"]
    vistos = {}
    for n, sb in enumerate(item.simbolos, 1):
        for tex in (sb.tex, sb.unidade):
            if tex:
                try:
                    formula.verificar(tex, "mathtext")
                except Exception as e:
                    erros.append(f"símbolo {n}: '{tex}' não compila no mathtext → {str(e).splitlines()[-1][:100]}")
        try:
            idx = formula.localizar(item.equacao, sb.tex, sb.ocorrencia)
        except ValueError as e:
            erros.append(f"símbolo {n}: {e}")
            continue
        repetidos = [vistos[i] for i in idx if i in vistos]
        if repetidos:
            erros.append(f"símbolo {n} ('{sb.tex}') usa os mesmos glifos do símbolo {repetidos[0]} (use 'ocorrencia')")
        vistos.update({i: n for i in idx})
    for n, p in enumerate(item.exemplo, 1):
        if p.etapa:
            erros.append(f"exemplo {n}: 'etapa' (diagrama) não é usada na equação do dia")
    return erros


def cmd_novo(args, cfg) -> int:
    modelo = PASTA_CONTEUDO / f"_modelo_{args.tipo}.yaml"
    pasta = PASTA_CONTEUDO / args.categoria
    destino = pasta / f"{args.id}.yaml"
    if destino.exists():
        print(f"✖ {destino} já existe")
        return 1
    pasta.mkdir(parents=True, exist_ok=True)
    texto = modelo.read_text(encoding="utf-8").replace("id: example", f"id: {args.id}")
    destino.write_text(texto, encoding="utf-8")
    print(f"✔ criado {destino} — edite e rode: ./eq validar {args.id} && ./eq render {args.id}")
    return 0


def cmd_ceu(args, cfg) -> int:
    from eqpost import ceu

    item = ceu.gerar_item(_data(args.data), cfg)
    print(f"{item.titulo}\n{item.gancho}\n")
    for c in item.capitulos:
        print(f"  [{c.ano_texto or '·'}] {c.texto}")
    print(f"\n  TIP: {item.curiosidade}")
    if args.render:
        pasta = _pasta_saida(cfg) / "previa" / item.id
        _produzir(item, cfg, pasta, args.qualidade or "baixa", item.id)
    return 0


def cmd_info(args, cfg) -> int:
    import manim

    from eqpost.narracao import Narrador
    from eqpost.render import escolher_musica

    print(f"manim            {manim.__version__}")
    print(f"ffmpeg           {shutil.which('ffmpeg') or 'NÃO ENCONTRADO'}")
    print(f"LaTeX            {'sim' if formula.latex_disponivel() else 'não (usando matplotlib mathtext)'}")
    print(f"motor fórmulas   {formula.motor(cfg)}")
    n = Narrador(cfg)
    print(f"narração         {'ativa' if n.ativo else 'desligada'}{' — ' + n.erro if n.erro else ''}")
    pasta_m = cfgmod.resolver(cfg["audio"]["musica_dir"])
    faixas = [p for p in pasta_m.glob("*") if p.is_file() and not p.name.startswith(".")] if pasta_m.is_dir() else []
    print(f"trilhas          {len(faixas)} em {pasta_m}" + ("" if escolher_musica(cfg, "x") else " (vídeos sairão sem música)"))
    print(f"fonte            {cfg['tema']['fonte']}")
    print(f"canal            {cfgmod.marca_canal(cfg)}")
    return 0


def cmd_piloto(args, cfg) -> int:
    from eqpost import piloto
    return piloto.status(cfg) if args.status else piloto.rodar(args, cfg)


def cmd_verificar(args, cfg) -> int:
    from eqpost import publicar, verificar
    from eqpost.config import resolver
    pastas = [resolver(p) for p in args.pastas] or [p for _s, p in publicar.posts_gerados(_data(args.data), cfg)]
    reprovados = 0
    for pasta in pastas:
        probs, avisos = verificar.verificar_pacote(pasta, cfg, usar_cache=not args.refazer)
        print(f"{'✖' if probs else '✔'} {pasta.name}: {'reprovado' if probs else 'aprovado'}")
        for x in probs:
            print(f"    - {x}")
        for x in avisos:
            print(f"    (aviso) {x}")
        reprovados += bool(probs)
    return verificar.REPROVADO if reprovados else 0


def cmd_retrilhar(args, cfg) -> int:
    """Troca a trilha (pelo rodízio) dos pacotes que ainda não saíram em nenhuma rede."""
    import json as _json
    from eqpost import publicar
    from eqpost.render import EXT_AUDIO, _creditos, retrilhar, rodizio
    saida = _pasta_saida(cfg)
    musicas = cfgmod.resolver(cfg["audio"]["musica_dir"])
    faixas = sorted(p for p in musicas.iterdir() if p.suffix.lower() in EXT_AUDIO)
    estado = publicar.ler_estado()["itens"]
    saiu = {k.split(":")[0] for k, e in estado.items() if e.get("status") in ("publicado", "verificar")}
    pend = []
    for p in saida.glob("20??-??-??_*"):
        leg = p / "legendas.json"
        if p.name in saiu or not leg.exists() or not (p / "video_sem_trilha.mp4").exists():
            continue
        if args.desde and p.name[:10] < args.desde:
            continue
        pend.append((p.name[:10], leg.stat().st_mtime, p))
    pend.sort()
    pastas_pend = {p for *_, p in pend}
    # histórico = o que já saiu (ou está fora da lista) + as escolhas novas, na ordem de publicação
    regs = []
    for p in saida.glob("20??-??-??_*"):
        if p in pastas_pend:
            continue
        try:
            leg = p / "legendas.json"
            regs.append((p.name[:10], leg.stat().st_mtime, _json.loads(leg.read_text(encoding="utf-8"))["trilha"]["arquivo"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    hist = [a for *_, a in sorted(regs) if a]
    for _d, _m, p in pend:
        nova = rodizio(faixas, hist[-16:], p.name, _creditos(musicas))
        hist.append(nova.name)
        atual = (_json.loads((p / "legendas.json").read_text(encoding="utf-8")).get("trilha") or {}).get("arquivo")
        if nova.name == atual:
            print(f"  {p.name:<36} fica {nova.stem}")
        elif args.seco:
            print(f"  {p.name:<36} {Path(atual or '—').stem} → {nova.stem} (simulação)")
        else:
            antiga, _ = retrilhar(p, cfg, nova)
            print(f"  {p.name:<36} {Path(antiga).stem} → {nova.stem}")
    return 0


def cmd_termico(args, cfg) -> int:
    from eqpost import termico
    if args.acao == "vigiar":
        return termico.vigiar(cfg)
    if args.acao == "pode":
        return termico.pode(cfg)
    if args.acao == "marcar":
        termico.marcar(args.o_que or "render")
        return 0
    return termico.status(cfg)


def cmd_vpn(args, cfg) -> int:
    """Liga/desliga a VPN pelo app eEagle VPN (gravado com o usuário em 14/12/2026)."""
    import fcntl

    from eqpost import vpn_app
    from eqpost.celular import Falha, conectar
    from eqpost.publicar import ARQ_TRAVA, _ler_pin

    trava = open(ARQ_TRAVA, "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("✖ o celular está ocupado com uma publicação; tente de novo depois")
        return 2
    cel = conectar(args.serial or (cfg.get("publicacao") or {}).get("serial"))
    cel.acordar(_ler_pin())
    try:
        if args.acao == "ligar":
            vpn_app.ligar(cel)
        elif args.acao == "desligar":
            vpn_app.desligar(cel)
        else:
            est = vpn_app.estado(cel)
            pais = cel.pais_de_saida()
            print(f"app: {est['texto'] or '?'} · servidor {est['servidor'] or '?'} · "
                  f"Android: VPN {'ativa' if cel.vpn()['ativa'] else 'inativa'} · "
                  f"saída: {pais['pais'] + ' (' + pais['cidade'] + ')' if pais else '?'}")
            cel.d.press("home")
    except Falha as e:
        print(f"✖ {e}")
        return 1
    finally:
        trava.close()
    return 0


def cmd_metricas(args, cfg) -> int:
    from eqpost.metricas import executar

    return executar(args, cfg)


def cmd_aprender(args, cfg) -> int:
    from eqpost import aprendizado
    from eqpost.config import resolver
    from eqpost import publicar

    pub = cfg["publicacao"]
    arq_estado = resolver(pub["estado"]) if pub.get("estado") else publicar.ARQ_ESTADO
    pacotes = resolver(pub.get("pacotes") or pub.get("pasta") or cfg["saida"]["pasta"])
    print(aprendizado.atualizar(cfg, arq_estado, pacotes, mostrar=True))
    return 0


def cmd_publicar(args, cfg) -> int:
    from eqpost.publicar import executar

    return executar(args, cfg)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eq", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="caminho de um config.yaml alternativo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    quals = ["baixa", "media", "alta"]

    p = sub.add_parser("hoje", help="gera os posts do dia")
    p.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--post", help="só este post do dia (ex.: prova, equacao, conceito, informe)")
    p.add_argument("--qualidade", choices=quals)
    p.add_argument("--forcar", action="store_true", help="refaz mesmo se já existir")
    p.set_defaults(func=cmd_hoje)

    p = sub.add_parser("lote", help="gera vários dias seguidos")
    p.add_argument("--dias", type=int, default=7)
    p.add_argument("--inicio", help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--qualidade", choices=quals)
    p.add_argument("--forcar", action="store_true")
    p.set_defaults(func=cmd_lote)

    p = sub.add_parser("render", help="prévia de itens específicos (ou 'todos')")
    p.add_argument("id", nargs="+")
    p.add_argument("--qualidade", choices=quals, help="padrão: baixa")
    p.add_argument("--estilo", help="visual da prévia: papel, lousa, mostarda, planta, jornal, cafe, noturno")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("agenda", help="mostra a programação")
    p.add_argument("--dias", type=int, default=14)
    p.add_argument("--inicio")
    p.set_defaults(func=cmd_agenda)

    sub.add_parser("listar", help="lista os roteiros").set_defaults(func=cmd_listar)

    p = sub.add_parser("validar", help="confere os roteiros")
    p.add_argument("id", nargs="*")
    p.set_defaults(func=cmd_validar)

    p = sub.add_parser("novo", help="cria roteiro a partir do modelo")
    p.add_argument("tipo", choices=["prova", "equacao", "historia", "conceito", "noticia"])
    p.add_argument("categoria", help="matematica | fisica | astronomia | metodos_numericos | …")
    p.add_argument("id")
    p.set_defaults(func=cmd_novo)

    p = sub.add_parser("ceu", help='boletim "Sky This Week" (texto; --render gera o vídeo)')
    p.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--render", action="store_true")
    p.add_argument("--qualidade", choices=quals)
    p.set_defaults(func=cmd_ceu)

    sub.add_parser("info", help="diagnóstico do ambiente").set_defaults(func=cmd_info)

    p = sub.add_parser("piloto", help="piloto automático: publica o que está na hora e gera o que falta (timer do systemd)")
    p.add_argument("--status", action="store_true", help="só mostra o que vai fazer")
    p.add_argument("--sem-gerar", action="store_true", help="não gera posts com antecedência nesta rodada")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_piloto)

    p = sub.add_parser("publicar", help="publica o próximo post do dia pelos apps do celular (ADB)")
    p.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--post", help="qual post do dia: nome (prova, equacao, conceito, informe) ou número "
                                  "(1, 2, 3…); padrão: o próximo que ainda não saiu em todas as redes")
    p.add_argument("--pasta", help="publica esta pasta (ex.: saida/previa/emc2) em vez do vídeo da data")
    p.add_argument("--redes", help="só estas redes, separadas por vírgula (padrão: as de publicacao.redes)")
    p.add_argument("--ensaio", action="store_true", help="faz tudo, menos tocar no botão de publicar")
    p.add_argument("--diagnostico", action="store_true", help="confere celular, VPN, apps e status, sem mexer em nada")
    p.add_argument("--contas", action="store_true", help="só confere (e troca, se preciso) a conta de cada app")
    p.add_argument("--inspecionar", action="store_true", help="lista os elementos da tela atual (para ajustar apps_celular.py)")
    p.add_argument("--refazer-erros", action="store_true", help="zera as tentativas das redes com erro deste vídeo")
    p.add_argument("--reenvio", action="store_true",
                   help="sobe só as redes com reenvio pedido deste vídeo (versão anterior apagada da rede)")
    p.add_argument("--ignorar-vpn", action="store_true", help="publica mesmo se a checagem da VPN falhar")
    p.add_argument("--trilha-embutida", action="store_true",
                   help="não usa a biblioteca de sons do app: sobe o vídeo com a trilha do arquivo")
    p.add_argument("--trilha-app", metavar="'TÍTULO — AUTOR'",
                   help="faixa da biblioteca de sons do app (TikTok) no lugar da faixa embutida no vídeo")
    p.add_argument("--serial", help="qual celular, se houver mais de um")
    p.add_argument("--sem-verificar", action="store_true",
                   help="não passa o vídeo pelo verificador (incompleto / conteúdo cortado) antes de subir")
    p.set_defaults(func=cmd_publicar)

    p = sub.add_parser("metricas", help="lê no celular as visualizações de cada post (YouTube, TikTok, Kwai, Instagram)")
    p.add_argument("--redes", nargs="+", choices=["youtube", "tiktok", "kwai", "instagram"])
    p.set_defaults(func=cmd_metricas)

    sub.add_parser("aprender", help="refaz o aprendizado (o que mais rendeu) a partir das métricas já lidas"
                   ).set_defaults(func=cmd_aprender)

    p = sub.add_parser("verificar", help="confere vídeos: incompletos ou com conteúdo onde o celular corta")
    p.add_argument("pastas", nargs="*", help="pastas de pacotes (padrão: os posts gerados de --data)")
    p.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--refazer", action="store_true", help="confere de novo mesmo sem o vídeo mudar")
    p.set_defaults(func=cmd_verificar)

    p = sub.add_parser("retrilhar", help="troca a trilha (rodízio) dos pacotes que ainda não foram publicados")
    p.add_argument("--desde", help="só pacotes a partir desta data (AAAA-MM-DD)")
    p.add_argument("--seco", action="store_true", help="só mostra o que mudaria")
    p.set_defaults(func=cmd_retrilhar)

    p = sub.add_parser("vpn", help="liga/desliga a VPN do celular pelo app eEagle VPN (status mostra o país de saída)")
    p.add_argument("acao", nargs="?", default="status", choices=["status", "ligar", "desligar"])
    p.add_argument("--serial", help="qual celular, se houver mais de um")
    p.set_defaults(func=cmd_vpn)

    p = sub.add_parser("termico", help="temperatura do PC e do celular; pausas (vigiar = serviço eqpost-termico)")
    p.add_argument("acao", nargs="?", default="status", choices=["status", "vigiar", "pode", "marcar"])
    p.add_argument("o_que", nargs="?", choices=["render", "celular"], help="para 'marcar'")
    p.set_defaults(func=cmd_termico)

    args = ap.parse_args(argv)
    cfg = cfgmod.carregar(args.config)
    try:
        return args.func(args, cfg)
    except ErroConteudo as e:
        print(f"✖ {e}")
        return 1
