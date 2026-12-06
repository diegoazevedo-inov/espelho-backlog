"""Núcleo compartilhado: configuração, credenciais e estado.

Todo nome específico de uma instalação (projetos, quadros, repositório, fuso, vocabulário
das colunas, prefixo de sprints a reaproveitar) vem da configuração. O código não conhece
nenhum backlog real. No Jira, os IDs de tipos e campos vêm da configuração; os IDs de prioridade
têm como padrão os do Jira Cloud e podem ser sobrescritos em "prioridades".

Ordem de busca da configuração:
  1. variável de ambiente ESPELHO_CONFIG
  2. config.json ao lado deste arquivo (ignorado pelo git)
  3. config.exemplo.json (backlog fictício, roda sem conta em nenhuma ferramenta)
"""
import importlib
import json
import os

BASE = os.path.dirname(os.path.realpath(__file__))


def carregar_config():
    caminho = os.environ.get("ESPELHO_CONFIG")
    if not caminho:
        local = os.path.join(BASE, "config.json")
        caminho = local if os.path.exists(local) else os.path.join(BASE, "config.exemplo.json")
    with open(caminho, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_arquivo"] = os.path.abspath(caminho)
    cfg["_dir"] = os.path.dirname(cfg["_arquivo"])
    return cfg


def caminho(cfg, relativo):
    """Resolve caminhos da configuração relativos ao próprio arquivo de configuração."""
    return relativo if os.path.isabs(relativo) else os.path.join(cfg["_dir"], relativo)


def dir_estado(cfg):
    d = caminho(cfg, cfg.get("dir_estado", "estado"))
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def credenciais(nome):
    """Lê <dir>/<nome>.env. As credenciais nunca ficam na pasta do código."""
    d = os.path.expanduser(os.environ.get("ESPELHO_CREDENCIAIS", "~/.config/espelho-backlog"))
    arq = os.path.join(d, f"{nome}.env")
    if not os.path.exists(arq):
        raise SystemExit(f"credenciais ausentes: {arq}")
    with open(arq, encoding="utf-8") as f:
        return dict(l.strip().split("=", 1) for l in f if "=" in l and not l.startswith("#"))


def _modulo(nome):
    """'jira' → adaptadores.jira; um nome com ponto ('pacote.modulo') é importado como está,
    para que qualquer fonte ou espelho externo possa ser usado sem alterar este repositório."""
    return importlib.import_module(nome if "." in nome else f"adaptadores.{nome}")


def fonte(cfg):
    """A fonte da verdade (o adaptador que o método consulta e altera)."""
    return _modulo(cfg["fonte"]["adaptador"]).Fonte(cfg)


def espelho(cfg, nome):
    """Um espelho: só recebe. Nada volta dele para a fonte."""
    conf = cfg["espelhos"][nome]
    return _modulo(conf["adaptador"]).Espelho(cfg, conf)


def fluxo(cfg):
    return cfg["metodo"]["status_fluxo"]


def status_feito(cfg):
    return cfg["metodo"]["status_feito"]


def para_espelho(cfg, c):
    """O item com o status traduzido para o vocabulário dos espelhos (metodo.status_fluxo).

    Um status da fonte fora do fluxo (ex.: um status de descarte criado só na fonte) precisa de
    equivalência declarada em metodo.equivalencia_status: {"Rejeitado": {"status": "Concluído",
    "etiqueta": "descartado"}}. O item vai para a coluna indicada e leva a etiqueta, que cada
    espelho aplica do seu jeito (rótulo, etiqueta, label). Status sem equivalência é erro, com
    o identificador do item: nenhum espelho recebe uma coluna que não tem. A etiqueta não pode
    ter espaço, porque o rótulo do Jira não aceita.
    """
    fl = fluxo(cfg)
    if c["status"] in fl:
        return dict(c, etiquetas=[])
    eq = cfg["metodo"].get("equivalencia_status", {}).get(c["status"])
    if eq is None:
        raise SystemExit(f"OP#{c.get('op_id', c.get('id'))}: status '{c['status']}' fora do fluxo e sem "
                         "equivalência em metodo.equivalencia_status")
    if eq.get("status") not in fl:
        raise SystemExit(f"equivalencia_status: '{c['status']}' aponta para '{eq.get('status')}', "
                         "que não está em metodo.status_fluxo")
    etiqueta = eq.get("etiqueta")
    if etiqueta is not None and not (isinstance(etiqueta, str) and etiqueta and not any(x.isspace() for x in etiqueta)):
        raise SystemExit(f"equivalencia_status: a etiqueta de '{c['status']}' deve ser um texto sem espaços")
    return dict(c, status=eq["status"], etiquetas=[eq["etiqueta"]] if eq.get("etiqueta") else [])
