#!/usr/bin/env bash
set -euo pipefail
umask 077
repo='lucasamaralvida3-del/SR-STUDIO'
alias='sr-mobile'
dir="$HOME/.srstudio-signing"
key="$dir/sr-mobile.p12"
mkdir -p "$dir"
command -v gh >/dev/null
command -v keytool >/dev/null
gh auth status --hostname github.com
test "$(gh api user --jq .login)" = 'lucasamaralvida3-del' || { echo 'Entre com a conta proprietária do SR-STUDIO.'; exit 1; }
names="$(gh secret list --repo "$repo" --json name --jq '.[].name')"
if [[ ! -f "$key" ]] && grep -q '^SR_ANDROID_' <<< "$names"; then
  echo 'Já existem secrets de assinatura. Não vou criar outra chave. Recupere a chave original antes de continuar.'
  exit 1
fi
read -r -s -p 'Senha da chave (mínimo 12 caracteres): ' SR_LOCAL_KEY_PASSWORD
echo
if (( ${#SR_LOCAL_KEY_PASSWORD} < 12 )); then echo 'Senha muito curta.'; exit 1; fi
export SR_LOCAL_KEY_PASSWORD
trap 'unset SR_LOCAL_KEY_PASSWORD confirmation' EXIT
if [[ ! -f "$key" ]]; then
  read -r -s -p 'Repita a senha: ' confirmation
  echo
  [[ "$SR_LOCAL_KEY_PASSWORD" == "$confirmation" ]] || { echo 'Senhas diferentes.'; exit 1; }
  unset confirmation
  keytool -genkeypair -keystore "$key" -storetype PKCS12 -alias "$alias" -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=SR Studio Mobile, O=SR Studio, C=BR' -storepass:env SR_LOCAL_KEY_PASSWORD -keypass:env SR_LOCAL_KEY_PASSWORD
fi
keytool -list -keystore "$key" -alias "$alias" -storepass:env SR_LOCAL_KEY_PASSWORD
base64 -w0 "$key" | gh secret set SR_ANDROID_KEYSTORE_BASE64 --repo "$repo"
printf '%s' "$SR_LOCAL_KEY_PASSWORD" | gh secret set SR_ANDROID_STORE_PASSWORD --repo "$repo"
printf '%s' "$alias" | gh secret set SR_ANDROID_KEY_ALIAS --repo "$repo"
printf '%s' "$SR_LOCAL_KEY_PASSWORD" | gh secret set SR_ANDROID_KEY_PASSWORD --repo "$repo"
echo 'SECRETS CONFIGURADOS COM SUCESSO'
echo "Chave privada protegida em: $key"
echo 'Guarde backup seguro do arquivo .p12 e da senha. Não desinstale o Termux antes do backup.'
echo 'Informe ao responsável pela publicação que os secrets estão configurados.'
