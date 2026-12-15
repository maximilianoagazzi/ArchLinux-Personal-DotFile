# Fastfetch Mocha: wrapper local sobre /usr/bin/fastfetch.
export PATH="$HOME/.local/bin:$PATH"

# Only show on a fresh interactive Bash launched directly by foot.
if [[ $# -eq 0 && -z ${BASH_EXECUTION_STRING:-} && $(ps -o comm= -p "$PPID" 2>/dev/null) == foot ]] && command -v fastfetch-mocha >/dev/null 2>&1; then
    fastfetch-mocha
fi
