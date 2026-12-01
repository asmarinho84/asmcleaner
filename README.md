# ASM Cleaner (asmcleaner)

Gerenciador de aplicativos, limpeza de residuos e diagnostico de atualizadores (APT / DPKG) para Linux Mint e Ubuntu.

## Instalacao rapida (1 comando)
bash -c "$(curl -fsSL https://raw.githubusercontent.com/asmarinho84/asmcleaner/main/instalar.sh)"

Com atalho na Area de Trabalho:
curl -fsSL https://raw.githubusercontent.com/asmarinho84/asmcleaner/main/instalar.sh | bash -s -- --desktop

Sem atalho na Area de Trabalho:
curl -fsSL https://raw.githubusercontent.com/asmarinho84/asmcleaner/main/instalar.sh | bash -s -- --no-desktop

## Clonar repositorio
git clone https://github.com/asmarinho84/asmcleaner.git && cd asmcleaner && bash instalar.sh

## Execucao direta
sudo apt update && sudo apt install -y python3-tk policykit-1 curl
curl -fsSL https://raw.githubusercontent.com/asmarinho84/asmcleaner/main/asmcleaner.py -o asmcleaner.py && python3 asmcleaner.py

## Uso e desinstalacao
- Abrir: procure ASM Cleaner no menu ou rode `asmcleaner` no terminal.
- Desinstalar: `bash -c "$(curl -fsSL https://raw.githubusercontent.com/asmarinho84/asmcleaner/main/desinstalar.sh)"`
