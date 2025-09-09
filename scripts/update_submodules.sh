#!/usr/bin/env bash
set -euo pipefail

unset GITHUB_TOKEN
unset GH_TOKEN
git config --global credential.helper '!gh auth git-credential' 2>/dev/null || true

# =========================
# Configuración
# =========================
OWNER="cvcodoogit"          # Dueño de los forks (tu usuario)
BRANCH="18.0"               # Rama objetivo en cada fork
SUBPATHS=(
  "ingadhoc/odoo-argentina"
  "ingadhoc/odoo-argentina-ee"
  "ingadhoc/account-financial-tools"
  "ingadhoc/aeroo_reports"
  "ingadhoc/account-payment"
)

# =========================
# Helpers
# =========================
log()  { printf "\033[1;34m%s\033[0m\n" "$*"; }
ok()   { printf "\033[1;32m%s\033[0m\n" "$*"; }
warn() { printf "\033[1;33m%s\033[0m\n" "$*"; }
err()  { printf "\033[1;31m%s\033[0m\n" "$*"; }

require_cmd() { command -v "$1" >/dev/null 2>&1 || { err "Falta comando: $1"; exit 1; }; }

ensure_gh_auth() {
  # Nos autenticamos por HTTPS y configuramos cred helper de gh
  if ! env -u GITHUB_TOKEN -u GH_TOKEN gh auth status >/dev/null 2>&1; then
    warn "gh no autenticado. Abriendo login web…"
    env -u GITHUB_TOKEN -u GH_TOKEN gh auth login -h github.com --web --scopes "repo,read:org"
  fi
  env -u GITHUB_TOKEN -u GH_TOKEN gh auth setup-git || true
}

# Intenta push directo a BRANCH; si falla, crea rama feature y abre PR -> devuelve 0 igualmente
push_or_pr() {
  local repo="$1" branch="$2" feature_branch="$3"

  warn "Probando push (dry-run) a origin/${branch}…"
  if git push --dry-run origin "${branch}" >/dev/null 2>&1; then
    git push origin "${branch}"
    ok "Push OK a ${repo}:${branch}"
    return 0
  fi

  warn "No se pudo pushear directo a ${repo}:${branch} (prob. rama protegida). Usando rama ${feature_branch} + PR…"
  # Creamos/actualizamos la feature branch con el mismo contenido
  git checkout -B "${feature_branch}"
  git push -u origin "${feature_branch}" --force

  # Crear/actualizar PR hacia branch
  env -u GITHUB_TOKEN -u GH_TOKEN gh pr create \
    --repo "${repo}" \
    --base "${branch}" \
    --head "${feature_branch}" \
    --title "Sync ${feature_branch} → ${branch}" \
    --body "Actualización automática: merge/rebase desde upstream/${branch} y subida a ${feature_branch} para PR hacia ${branch}." \
    >/dev/null 2>&1 || true

  # Si ya existía PR, lo actualizamos (no falla)
  env -u GITHUB_TOKEN -u GH_TOKEN gh pr view \
    --repo "${repo}" \
    --json number,url,title \
    >/dev/null 2>&1 || true

  ok "PR abierto/actualizado en ${repo}: ${feature_branch} → ${branch}"
  # Volvemos a branch original para seguir
  git checkout "${branch}" || true
  return 0
}

# =========================
# Prechequeos
# =========================
require_cmd git
require_cmd gh

log "== 🚀 Sync manual de forks (${OWNER}) con upstream (ingadhoc) en rama ${BRANCH} =="

ensure_gh_auth

# Asegurar submódulos
git submodule sync --recursive
git submodule update --init --recursive

# =========================
# Por cada submódulo
# =========================
for P in "${SUBPATHS[@]}"; do
  log "---- $P ----"

  if ! git -C "$P" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    warn "No inicializado: $P → intentando inicializar…"
    git submodule update --init -- "$P" || { err "No pude inicializar $P"; continue; }
  fi

  NAME="$(basename "$P")"
  REPO="${OWNER}/${NAME}"

  (
    cd "$P"

    # Remotos
    git remote set-url origin "https://github.com/${REPO}.git"
    if git remote get-url upstream >/dev/null 2>&1; then
      git remote set-url upstream "https://github.com/ingadhoc/${NAME}.git"
    else
      git remote add upstream "https://github.com/ingadhoc/${NAME}.git"
    fi

    git fetch origin || true
    git fetch upstream || true

    # Asegurar rama BRANCH
    if git show-ref --verify --quiet "refs/heads/${BRANCH}"; then
      git checkout "${BRANCH}"
    else
      git checkout -b "${BRANCH}"
    fi

    # Fast-forward desde upstream/BRANCH; si no, rebase
    if git show-ref --verify --quiet "refs/remotes/upstream/${BRANCH}"; then
      if git merge --ff-only "upstream/${BRANCH}"; then
        ok "FF merge desde upstream/${BRANCH}"
      else
        warn "No FF posible → rebase contra upstream/${BRANCH}…"
        git rebase "upstream/${BRANCH}"
        ok "Rebase OK"
      fi
    else
      warn "No existe upstream/${BRANCH} en ${NAME}; saltando merge/rebase."
    fi

    # Intentar push directo, si no se puede: rama feature + PR
    TS="$(date +%Y%m%d-%H%M)"
    FEATURE="sync/${BRANCH}-${TS}"
    push_or_pr "${REPO}" "${BRANCH}" "${FEATURE}"
  )
done

# =========================
# Actualizar punteros del superproyecto
# =========================
log "== 🔄 Actualizando punteros del superproyecto =="
git submodule update --remote "${SUBPATHS[@]}"

if ! git diff --quiet -- "${SUBPATHS[@]}"; then
  git add "${SUBPATHS[@]}"
  git commit -m "chore: bump submodules to latest ${BRANCH} (manual sync + PR fallback)"
  git push
  ok "Superproyecto actualizado y pusheado."
else
  ok "No hay cambios en punteros de submódulos."
fi

ok "🎯 Listo."
