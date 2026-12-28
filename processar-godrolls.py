#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Robo dos god rolls: baixa as wish lists da comunidade (formato DIM),
processa e escreve o godrolls.json enxuto na raiz do repositorio.

Fontes (repositorio 48klocs/dim-wish-list-sources, o mesmo que o
DIM carrega por padrao):
  - voltron.txt        -> "rolls": pares de perks consagrados
  - choosy_voltron.txt -> "lixo": armas marcadas como ruins em
                          QUALQUER roll (entradas negativas)

Regras (identicas as da v49/v50 do app "Destiny 2 - Grades e Builds"):
  - rolls: de cada linha "dimwishlist:item=<hash>&perks=p1,p2,p3,p4,..."
    vale o par (p3, p4) - os dois perks principais da combinacao.
    Pares repetidos sao descartados e a lista de cada arma sai
    ordenada.
  - lixo: linhas "dimwishlist:item=-<hash>" SEM "perks=" - a arma
    inteira e considerada lixo pelos curadores, nao importa o roll.
    Linhas de comentario (comecam com "//") sao ignoradas, como o
    proprio DIM faz. Negativas COM perks (roll ruim especifico) nao
    entram no "lixo".

Protecao: se uma fonte nao baixar, ou se o resultado sair vazio ou
degenerado (menos de MIN_ARMAS armas com rolls, nenhum par, lixo
vazio, ou nenhum par com modo atribuido), o script sai com erro e
NAO escreve o godrolls.json - melhor ficar com a lista antiga
publicada do que publicar lista quebrada.

Uso:
  python3 processar-godrolls.py [saida.json]
  Sem argumentos, escreve godrolls.json ao lado deste script.

Saida (JSON compacto):
  {"versao": 2, "rolls": {"<hash>": [[p3, p4], ...]},
   "lixo": ["<hash>", ...], "modos": {"<hash>": "EPA-..."}}

Campo "modos" (28/12/2026): o modo de jogo de cada par, extraido da
propria Voltron. A lista bruta marca o modo em volta de cada grupo
de rolls (um grupo = uma recomendacao de curador, com varias linhas
dimwishlist): nas tags estruturadas das notas ("|tags:PvE ..."),
no grupo de tags entre parenteses logo apos o autor das notas
("(PvE / M+KB / ...)"), no comentario do roll ("// Arma - PvE ..."),
no titulo do bloco ("PvE Podcast 179 ...") ou, em ultimo caso, na
fonte do bloco (a pasta "player-versus-enemies-rolls" do
AdamsdownBoy so diz PvE). Vale o sinal MAIS LOCAL nessa ordem; o
modo de um par e a UNIAO dos modos de todos os grupos em que ele
aparece. Medido na fonte de 28/12/2026: 98,8% dos pares atribuidos
(63,4% so PvE, 28,6% so PvP, 6,8% ambos, 1,2% sem sinal nenhum).

Codificacao enxuta: "modos" e uma string por arma, alinhada por
POSICAO com a lista ordenada de pares de "rolls" da mesma arma:
o caractere i descreve o par i - 'E' = so PvE, 'P' = so PvP,
'A' = ambos, '-' = sem atribuicao. "rolls" e "modos" nascem da
mesma passada, entao nao desalinha dentro do mesmo arquivo.
O app atual ignora o campo (a "versao" segue 2: ele escolhe o
formato pela presenca de "rolls", nunca leu "versao").
"""

import json
import os
import re
import sys
import urllib.request

BASE_FONTES = ('https://raw.githubusercontent.com/48klocs/'
               'dim-wish-list-sources/master/')
URL_VOLTRON = BASE_FONTES + 'voltron.txt'
URL_CHOOSY = BASE_FONTES + 'choosy_voltron.txt'

# Sanidade minima: a lista real tem mais de 1.200 armas. Se uma fonte
# quebrar e o resultado despencar, aborta sem publicar.
MIN_ARMAS = 500

RE_ITEM = re.compile(r'dimwishlist:item=(-?\d+)(?:&perks=([0-9,]+))?')
RE_PVE = re.compile(r'(?<![A-Za-z])PvE(?![A-Za-z])')
RE_PVP = re.compile(r'(?<![A-Za-z])PvP(?![A-Za-z])')
RE_PVE_MIN = re.compile(r'(?<![A-Za-z])pve(?![A-Za-z])')
RE_PVP_MIN = re.compile(r'(?<![A-Za-z])pvp(?![A-Za-z])')


def _modos_em(texto):
    """Tokens de modo citados no texto: {'E'}, {'P'}, ambos ou set()."""
    s = set()
    if RE_PVE.search(texto) or RE_PVE_MIN.search(texto):
        s.add('E')
    if RE_PVP.search(texto) or RE_PVP_MIN.search(texto):
        s.add('P')
    return s


def _modo_tags(notes):
    """Tags estruturadas: o trecho apos '|tags:' da linha de notas."""
    if not notes or '|tags:' not in notes:
        return None
    trecho = notes.split('|tags:', 1)[1].split(')')[0].split('|')[0]
    return _modos_em(trecho)


def _modo_notes_paren(notes):
    """Primeiro grupo entre parenteses das notas - onde os curadores
    poem as tags do roll ('Autor (PvE / M+KB / ...): ...')."""
    if not notes:
        return None
    grupos = re.findall(r'\(([^)]*)\)', notes[len('//notes:'):])
    return _modos_em(grupos[0]) if grupos else None


def _modo_fonte(url):
    """Fonte do bloco: so sabe dizer PvE (pasta player-versus-enemies
    ou arquivo com marcador 'pve' no nome). Nunca chuta PvP."""
    if not url:
        return None
    if 'player-versus-enemies' in url:
        return {'E'}
    nome = url.rsplit('/', 1)[-1].lower()
    if re.search(r'(?<![a-z])pve(?![a-z])', nome):
        return {'E'}
    return None


def _atribuir_modo(notes, coment, titulo, fonte):
    """Sinal mais local vence: tags > parenteses das notas >
    comentario do roll > titulo do bloco > fonte do bloco."""
    for sinal in (_modo_tags(notes), _modo_notes_paren(notes),
                  _modos_em(coment) if coment else None,
                  _modos_em(titulo) if titulo else None,
                  _modo_fonte(fonte)):
        if sinal:
            return sinal
    return None


def _codigo_modo(s):
    if s == {'E'}:
        return 'E'
    if s == {'P'}:
        return 'P'
    if s:
        return 'A'
    return '-'


def baixar(url):
    """Baixa uma fonte como texto. Levanta excecao se falhar."""
    req = urllib.request.Request(
        url, headers={'User-Agent': 'godrolls-robo/1.0'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        if resp.status != 200:
            raise RuntimeError('HTTP %s em %s' % (resp.status, url))
        bruto = resp.read()
    if not bruto:
        raise RuntimeError('Fonte vazia: %s' % url)
    return bruto.decode('utf-8', errors='replace')


def processar_rolls(texto):
    """Voltron -> ({hash: [[p3, p4], ...]}, {hash: 'EPA-...'}) -
    pares unicos e ordenados, com o modo de cada par."""
    rolls = {}
    vistos = {}
    modos_par = {}
    titulo = None
    fonte_bloco = None
    fonte_pendente = None
    g_coment = None
    g_notes = None
    g_itens = False
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith('// taken from'):
            fonte_pendente = linha
            continue
        if linha.startswith('title:') or linha.startswith('@title:'):
            titulo = linha.split(':', 1)[1]
            fonte_bloco = fonte_pendente
            fonte_pendente = None
            g_coment = None
            g_notes = None
            g_itens = False
            continue
        if linha.startswith('//notes:'):
            if g_itens:
                g_coment = None
                g_itens = False
            g_notes = linha
            continue
        if linha.startswith('//'):
            # Comentario novo depois que o grupo ja rendeu itens
            # abre grupo novo; antes disso, so o PRIMEIRO vale
            # (os seguintes sao lista de perks/continuacao).
            if g_itens:
                g_coment = linha
                g_notes = None
                g_itens = False
            elif g_coment is None:
                g_coment = linha
            continue
        m = RE_ITEM.match(linha)
        if not m or m.group(1).startswith('-') or not m.group(2):
            continue
        perks = m.group(2).split(',')
        if len(perks) < 4:
            continue
        g_itens = True
        h = m.group(1)
        par = (int(perks[2]), int(perks[3]))
        if h not in rolls:
            rolls[h] = []
            vistos[h] = set()
        if par not in vistos[h]:
            vistos[h].add(par)
            rolls[h].append([par[0], par[1]])
        modo = _atribuir_modo(g_notes, g_coment, titulo, fonte_bloco)
        if modo:
            modos_par.setdefault((h, par), set()).update(modo)
    modos = {}
    for h in rolls:
        rolls[h] = sorted(rolls[h])
        modos[h] = ''.join(
            _codigo_modo(modos_par.get((h, tuple(par)), set()))
            for par in rolls[h])
    return rolls, modos


def processar_lixo(texto):
    """Choosy -> (lista de hashes 'lixo em qualquer roll', nº de
    negativas com perks, ignoradas por serem outro recurso)."""
    lixo = []
    vistos = set()
    neg_com_perks = 0
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith('//'):
            continue  # comentario: o DIM ignora (ex.: item=-13)
        if not linha.startswith('dimwishlist:item=-'):
            continue
        if 'perks=' in linha:
            neg_com_perks += 1
            continue
        m = RE_ITEM.match(linha)
        if m and m.group(1) not in vistos:
            vistos.add(m.group(1))
            lixo.append(m.group(1)[1:])  # sem o sinal de menos
    return lixo, neg_com_perks


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    saida = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        base, 'godrolls.json')

    try:
        print('Baixando %s' % URL_VOLTRON)
        texto_voltron = baixar(URL_VOLTRON)
        print('Baixando %s' % URL_CHOOSY)
        texto_choosy = baixar(URL_CHOOSY)
    except Exception as e:
        print('ERRO ao baixar as fontes: %s' % e, file=sys.stderr)
        print('godrolls.json NAO foi alterado.', file=sys.stderr)
        return 1

    rolls, modos = processar_rolls(texto_voltron)
    lixo, neg_perks = processar_lixo(texto_choosy)
    pares = sum(len(v) for v in rolls.values())
    dist_modos = {'E': 0, 'P': 0, 'A': 0, '-': 0}
    for s in modos.values():
        for c in s:
            dist_modos[c] += 1

    # --- protecao contra lista quebrada -------------------------------
    problemas = []
    if len(rolls) < MIN_ARMAS:
        problemas.append('so %d armas com rolls (minimo esperado: %d)'
                         % (len(rolls), MIN_ARMAS))
    if pares == 0:
        problemas.append('nenhum par de perks encontrado')
    if not lixo:
        problemas.append('lista de lixo vazia')
    if pares - dist_modos['-'] == 0:
        problemas.append('nenhum par com modo atribuido '
                         '(a marcacao PvE/PvP da fonte sumiu?)')
    if problemas:
        print('ERRO: resultado degenerado, publicacao abortada:',
              file=sys.stderr)
        for p in problemas:
            print('  - %s' % p, file=sys.stderr)
        print('godrolls.json NAO foi alterado.', file=sys.stderr)
        return 1

    dados = {'versao': 2, 'rolls': rolls, 'lixo': lixo, 'modos': modos}
    # Escreve em arquivo temporario e troca no fim: nunca deixa um
    # godrolls.json pela metade no repositorio.
    temporario = saida + '.tmp'
    with open(temporario, 'w', encoding='utf-8') as f:
        json.dump(dados, f, separators=(',', ':'), ensure_ascii=False)
    os.replace(temporario, saida)

    intersecao = [h for h in lixo if h in rolls]
    print('Saida         : %s (%d bytes)' % (saida, os.path.getsize(saida)))
    print('rolls         : %d armas / %d pares' % (len(rolls), pares))
    print('modos         : PvE %d / PvP %d / ambos %d / sem sinal %d'
          ' (%.1f%% atribuidos)'
          % (dist_modos['E'], dist_modos['P'], dist_modos['A'],
             dist_modos['-'],
             100.0 * (pares - dist_modos['-']) / pares if pares else 0))
    print('lixo          : %d hashes' % len(lixo))
    print('neg. c/ perks : %d (fora do "lixo" - outro recurso)' % neg_perks)
    print('intersecao lixo x rolls: %d' % len(intersecao))
    for h in intersecao:
        print('  - %s' % h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
