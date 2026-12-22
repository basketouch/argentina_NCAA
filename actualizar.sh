#!/bin/bash
# Actualiza las estadísticas y, si se confirma, publica los cambios.
# Pensado para lanzarse con doble clic desde el escritorio.

cd "$(dirname "$0")" || exit 1

# Al abrirse desde Finder el PATH viene vacío de lo instalado por Homebrew
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

azul=$'\033[1;34m'; verde=$'\033[1;32m'; rojo=$'\033[1;31m'; gris=$'\033[0;90m'; fin=$'\033[0m'

pausa_y_salir() {
  echo
  echo "${gris}Pulsa Intro para cerrar esta ventana.${fin}"
  read -r
  exit "${1:-0}"
}

command -v clear >/dev/null 2>&1 && [ -n "$TERM" ] && clear
echo "${azul}  Jugadores argentinos en el exterior${fin}"
echo "${gris}  $(pwd)${fin}"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "${rojo}No encuentro python3. Instálalo o abre la Terminal y ejecútalo desde ahí.${fin}"
  pausa_y_salir 1
fi

# ---------------------------------------------------------------- 1. consultar
echo "${azul}1/3  Consultando las fuentes...${fin}"
echo "${gris}     Puede tardar un minuto: descarga los acumulados de cada club.${fin}"
echo
salida=$(python3 update_stats.py 2>&1)
echo "$salida"

if echo "$salida" | grep -q "Sin cambios"; then
  echo
  echo "${verde}Las estadísticas ya estaban al día. No hay nada que hacer.${fin}"
  pausa_y_salir 0
fi

# ------------------------------------------------------------------ 2. aplicar
echo
printf "%s" "${azul}¿Aplico estos cambios? (s/n) ${fin}"
read -r respuesta
case "$respuesta" in
  [sS]*) ;;
  *) echo "${gris}Cancelado. No se ha tocado nada.${fin}"; pausa_y_salir 0 ;;
esac

echo
echo "${azul}2/3  Guardando...${fin}"
python3 update_stats.py --escribir || { echo "${rojo}Error al escribir.${fin}"; pausa_y_salir 1; }
python3 sync.py                    || { echo "${rojo}Error al sincronizar la web.${fin}"; pausa_y_salir 1; }

# ----------------------------------------------------------------- 3. publicar
echo
if [ -z "$(git status --porcelain jugadores.json index.html 2>/dev/null)" ]; then
  echo "${verde}Listo. No había cambios que publicar.${fin}"
  pausa_y_salir 0
fi

printf "%s" "${azul}3/3  ¿Publico la web con los datos nuevos? (s/n) ${fin}"
read -r publicar
case "$publicar" in
  [sS]*) ;;
  *) echo "${gris}Guardado en local, sin publicar. Puedes subirlo luego con git push.${fin}"; pausa_y_salir 0 ;;
esac

git add jugadores.json index.html
git commit -q -m "Actualiza estadísticas — $(date '+%d/%m/%Y')" && git push -q \
  && echo "${verde}Publicado. La web se actualiza en un minuto.${fin}" \
  || echo "${rojo}No se pudo publicar. Revisa la conexión o tu acceso a GitHub.${fin}"

pausa_y_salir 0
