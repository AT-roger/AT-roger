#!/usr/bin/env python3
"""Gera extensions.svg: gráfico de arquivos por extensão nos repositórios públicos.

Variáveis de ambiente:
  GH_USER   usuário do GitHub (obrigatório)
  GH_TOKEN  token da API (opcional, mas evita limite de requisições)
  OUTPUT    caminho do SVG (padrão: extensions.svg)
"""
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

LANGS = {
    ".py": ("Python", "#3572A5"),
    ".jl": ("Julia", "#A270BA"),
    ".ipynb": ("Jupyter Notebook", "#DA5B0B"),
    ".html": ("HTML", "#E34C26"),
    ".css": ("CSS", "#563D7C"),
    ".js": ("JavaScript", "#F1E05A"),
    ".ts": ("TypeScript", "#3178C6"),
    ".tsx": ("TypeScript (TSX)", "#3178C6"),
    ".c": ("C", "#555555"),
    ".h": ("C/C++ (header)", "#6E7681"),
    ".cpp": ("C++", "#F34B7D"),
    ".cs": ("C#", "#178600"),
    ".java": ("Java", "#B07219"),
    ".rs": ("Rust", "#DEA584"),
    ".go": ("Go", "#00ADD8"),
    ".r": ("R", "#198CE7"),
    ".m": ("MATLAB/Octave", "#E16737"),
    ".sh": ("Shell", "#89E051"),
    ".sql": ("SQL", "#E38C00"),
    ".tex": ("TeX", "#3D6117"),
}

IGNORED_DIRS = {
    ".git", "node_modules", "venv", ".venv", "env", "__pycache__",
    "site-packages", "vendor", "dist", "build", ".ipynb_checkpoints",
}

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]


def api(url, token=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "extensions-chart",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def public_repos(user, token):
    repos, page = [], 1
    while True:
        url = f"https://api.github.com/users/{user}/repos?type=owner&per_page=100&page={page}"
        batch = api(url, token)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    # ignora forks e o próprio repositório do perfil (evita contar o script)
    return [r for r in repos if not r["fork"] and r["name"].lower() != user.lower()]


def count_repo(user, repo, token):
    url = (
        f"https://api.github.com/repos/{user}/{repo['name']}"
        f"/git/trees/{repo['default_branch']}?recursive=1"
    )
    try:
        tree = api(url, token)
    except urllib.error.HTTPError as err:
        if err.code in (404, 409):  # repositório vazio
            return Counter()
        raise
    counts = Counter()
    for item in tree.get("tree", []):
        if item["type"] != "blob":
            continue
        parts = item["path"].split("/")
        if any(p in IGNORED_DIRS for p in parts[:-1]):
            continue
        ext = os.path.splitext(parts[-1])[1].lower()
        if ext in LANGS:
            counts[ext] += 1
    return counts


def format_date(d):
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def render(counts, date_text):
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(counts.values()) or 1
    width = 480
    bar_y, bar_h = 34, 8
    list_y, row_h = 72, 26
    n_rows = (len(rows) + 1) // 2
    height = list_y + row_h * n_rows + 22

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Linguagens mais usadas nos repositórios públicos">',
        "<style>"
        'text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}'
        ".title{fill:#0969da}.name{fill:#1f2328}.pct{fill:#59636e}.note{fill:#59636e}"
        "@media (prefers-color-scheme: dark){"
        ".title{fill:#388bfd}.name{fill:#e6edf3}.pct{fill:#9198a1}.note{fill:#9198a1}}"
        "</style>",
        f'<defs><clipPath id="bar"><rect x="0" y="{bar_y}" width="{width}" height="{bar_h}" rx="{bar_h / 2}"/></clipPath></defs>',
        f'<text class="title" x="{width / 2}" y="18" font-size="16" text-anchor="middle">Linguagens mais usadas</text>',
        '<g clip-path="url(#bar)">',
    ]
    x = 0.0
    for ext, n in rows:
        w = width * n / total
        out.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{w + 0.5:.2f}" height="{bar_h}" fill="{LANGS[ext][1]}"/>')
        x += w
    out.append("</g>")

    for i, (ext, n) in enumerate(rows):
        name, color = LANGS[ext]
        col, row = i % 2, i // 2
        y = list_y + row * row_h
        dot_x, name_x, pct_x = (12, 30, 225) if col == 0 else (252, 270, 468)
        out.append(f'<circle cx="{dot_x}" cy="{y - 5}" r="5" fill="{color}"/>')
        out.append(f'<text class="name" x="{name_x}" y="{y}" font-size="14">{name}</text>')
        out.append(
            f'<text class="pct" x="{pct_x}" y="{y}" font-size="13" text-anchor="end">'
            f"{n / total * 100:.2f}%</text>"
        )
    out.append(
        f'<text class="note" x="{width / 2}" y="{height - 6}" font-size="11" text-anchor="middle">'
        f"{sum(counts.values())} arquivos · Contagem dos repositórios públicos em {date_text}.</text>"
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    user = os.environ.get("GH_USER")
    if not user:
        sys.exit("Defina GH_USER com o seu usuário do GitHub.")
    token = os.environ.get("GH_TOKEN")
    output = os.environ.get("OUTPUT", "extensions.svg")

    counts = Counter()
    for repo in public_repos(user, token):
        counts += count_repo(user, repo, token)

    today = datetime.now(timezone(timedelta(hours=-3)))  # horário de Brasília
    with open(output, "w", encoding="utf-8") as fh:
        fh.write(render(counts, format_date(today)))
    print(f"{sum(counts.values())} arquivos em {len(counts)} extensões -> {output}")


if __name__ == "__main__":
    main()
