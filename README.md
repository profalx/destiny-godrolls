# Robô dos God Rolls — Destiny 2 · Grades e Builds

Robô que mantém atualizada, sozinho, a lista de god rolls (perks
consagrados) e de armas "lixo" usada pelo app **Destiny 2 — Grades e
Builds**.

## Como funciona

1. Toda **segunda-feira de manhã** (e quando disparado na mão), o
   GitHub Actions roda o `processar-godrolls.py`.
2. O script baixa as listas da comunidade do repositório
   [48klocs/dim-wish-list-sources](https://github.com/48klocs/dim-wish-list-sources)
   — o mesmo que o DIM carrega: `voltron.txt` (rolls consagrados) e
   `choosy_voltron.txt` (armas ruins em qualquer roll).
3. Ele processa tudo com as regras do app — de cada arma vale o par de
   perks principais (p3, p4), sem repetição e em ordem; as entradas
   negativas sem perks viram a lista de "lixo"; e cada par ganha o
   **modo de jogo** que a própria Voltron marca em volta do roll
   (tags das notas, comentário do roll, título/fonte do bloco) — e
   gera o arquivo enxuto **`godrolls.json`** (no formato
   `{"versao": 2, "rolls": {...}, "lixo": [...], "modos": {...}}`).
   O campo `modos` é uma string por arma, alinhada por posição com
   os pares de `rolls`: `E` = god roll só de PvE, `P` = só de PvP,
   `A` = ambos, `-` = a fonte não marca (1,2% dos pares). O app
   atual ignora esse campo; ele existe pra uma versão futura
   desenhar o selo de PvE/PvP por cópia.
4. Se o arquivo mudou, o próprio robô faz commit e push. Se uma fonte
   falhar ou o resultado sair estranho (poucas armas), ele **aborta
   sem publicar** — a lista antiga continua valendo.

O app busca o arquivo pronto neste endereço:

```
https://raw.githubusercontent.com/<A-DEFINIR: seu usuário>/<A-DEFINIR: nome do repositório>/main/godrolls.json
```

## Montagem (uma única vez)

1. Criar um repositório **público e vazio** no GitHub.
2. Subir estes arquivos para a raiz dele, mantendo a estrutura:
   - `processar-godrolls.py`
   - `godrolls.json`
   - `README.md`
   - `.github/workflows/atualizar-godrolls.yml`
3. Abrir a aba **Actions** do repositório, entrar no fluxo
   **"Atualizar god rolls"** e clicar em **Run workflow** para rodar
   a primeira vez na mão.
4. Conferir: a execução fica verde e, se a lista da comunidade tiver
   mudado, aparece um commit do `github-actions[bot]` atualizando o
   `godrolls.json`.

Depois disso, não precisa fazer mais nada: toda segunda-feira o robô
confere a fonte e publica a lista nova, se houver.

## Rodar na mão (opcional, no seu computador)

```bash
python3 processar-godrolls.py
```

Sem dependências — só Python 3. O script baixa as fontes, processa e
reescreve o `godrolls.json` ao lado dele.
