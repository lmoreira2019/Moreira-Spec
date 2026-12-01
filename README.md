<div align="center">
  <img src="logo.png" alt="Logo Moreira Spec" width="120" />
  <h1>Moreira Spec</h1>
  <p><strong>Diagnóstico de Hardware portátil e moderno para Windows, inspirado no CPU-Z.</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Vers%C3%A3o-v2.1.0-8B5CF6?style=for-the-badge" alt="Versão v2.1.0" />
    <img src="https://img.shields.io/badge/Plataforma-Windows%2010%2F11-0284C7?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-38BDF8?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Licen%C3%A7a-MIT-10B981?style=for-the-badge" alt="Licença MIT" />
  </p>
</div>

---

## Sobre o Projeto

O **Moreira Spec** é um aplicativo desktop leve e portátil para Windows desenvolvido em Python com interface moderna em modo escuro (*Dark Mode*). Projetado tanto para usuários finais quanto para técnicos e equipes de TI, permite inspecionar rapidamente todos os componentes do computador, gerar relatórios profissionais em PDF, copiar resumos prontos para WhatsApp e automatizar a coleta diária de inventário de máquinas.

### Principais Recursos (v2.1.0)

- **Portátil (sem instalação):** roda a partir de um único executável `MoreiraSpec.exe`, ideal para pendrive ou compartilhamento em rede.
- **QR Code para App Android (Moreira Spec Mobile):** gera um QR Code compacto (`MS2:`) na barra lateral esquerda para leitura offline pela câmera do celular, com opção de ampliar na tela e exportar inventário consolidado com fotos em `.zip`.
- **Visual Dark Mode moderno:** paleta escura elegante com opção de alternar temas de cor (*Moreira Dark*, *Emerald Night*, *Crimson Carbon* e *Arctic Light*).
- **Leitura completa de hardware & perfil avançado:**
  - **Resumo & Equipamento:** distingue **Notebook vs. Desktop vs. All-in-One**, mostra fabricante, modelo, versão comercial, Service Tag e saúde da bateria.
  - **Diagnóstico & Sugestões de Upgrade:** avalia gargalos automaticamente (HD mecânico → SSD, RAM + slot livre, saúde S.M.A.R.T., plataforma antiga) e avisa quando a máquina precisa ser **reiniciada** (uptime elevado).
  - **Processador (CPU) e Geração:** identifica geração **Intel Core (1ª–14ª / Core Ultra / Série N)** e **AMD Ryzen**, compatibilidade Windows 11, núcleos/threads, frequências, uso e **temperatura via WMI/ACPI**.
  - **Placa-Mãe & BIOS:** fabricante, modelo, número de série e versão/data da BIOS.
  - **Perfil de Memória RAM:** total, em uso/disponível, **slots totais/ocupados/livres**, capacidade máxima, **DIMM/SODIMM**, **Single/Dual Channel**, alerta de frequência e detalhamento de cada pente físico.
  - **Placa de Vídeo (GPU):** todas as GPUs detectadas, VRAM dedicada real (64-bit) e versão do driver.
  - **Armazenamento & Saúde S.M.A.R.T.:** identifica **SSD NVMe / SSD SATA / HD Mecânico (HDD)**, exibe badges visuais de saúde (`Saudável / OK`, `Atenção` ou aviso Admin para S.M.A.R.T.) e partições com barra de uso.
  - **Sistema:** versão/build do Windows, usuário, domínio e tempo ligado (*uptime*).
- **Exportação Profissional Multi-Formato:** **Excel (`.xlsx`) individual e consolidado multi-máquinas**, **TXT (`.txt`)**, **PDF**, **JSON v2**, **CSV** e **Copiar para WhatsApp** com 1 clique.
- **Inventário & Coleta Diária (TI):** etiquetas opcionais (Cliente, Setor, Patrimônio, Responsável), agendamento nativo no Windows e modo CLI ultraleve (`--coleta-silenciosa`).
- **Verificador de Atualizações:** consulta automaticamente novas versões publicadas no GitHub Releases.

---

## Screenshots

![Tela Principal](docs/print-principal.png)

<!-- Adicione outros prints na pasta docs/ quando desejar:
![Aba Armazenamento](docs/print-armazenamento.png)
![Relatório PDF](docs/print-pdf.png)
-->

---

## Download (Portátil — v2.1.0)

Não precisa instalar Python para usar! Baixe o executável oficial pronto **`MoreiraSpec.exe` (v2.1.0)**:

- **[Baixar MoreiraSpec.exe (v2.1.0)](https://github.com/lmoreira2019/Moreira-Spec/releases/latest/download/MoreiraSpec.exe)**
- **[Ver todas as Releases](https://github.com/lmoreira2019/Moreira-Spec/releases)**
- **[Manual de Uso Completo (Offline / Web)](docs/manual.html)**

> **Dica:** Para leitura completa de sensores térmicos (ACPI) e status avançado S.M.A.R.T. dos SSDs/HDs, execute o `MoreiraSpec.exe` clicando com o botão direito → **Executar como administrador**.
>
> **Sobre avisos do Windows SmartScreen / Controle Inteligente de Aplicativos:** por ser um projeto open source independente cujo `.exe` ainda não possui certificado comercial de assinatura digital (*Code Signing*), o Windows pode exibir alerta de aplicativo desconhecido. Caso prefira, você pode auditar todo o código-fonte aqui no repositório e executar diretamente pelo Python oficial (`executar.bat` ou `python main.py`).

---

## Como Usar em Cada Situação

Escolha o fluxo que melhor se adapta à sua necessidade:

### 1. Atendimento Avulso / Suporte Rápido ao Cliente
*Ideal para diagnosticar um computador ou notebook na hora:*
1. Execute o **`MoreiraSpec.exe`** (ou **`executar.bat`** se estiver rodando pelo código-fonte).
2. Navegue pelas abas (**Resumo**, **Diagnóstico & Upgrades**, **Memória RAM**, **Armazenamento**).
3. Clique em **Copiar WhatsApp** no topo para copiar o resumo pronto, ou acesse **Inventário & Coleta (TI)** para exportar em **PDF**, **TXT** ou **Excel (.xlsx)**.

### 2. Levantamento de Inventário em Campo ou Máquinas Alugadas (Pendrive)
*Ideal para ir de máquina em máquina montando um único inventário:*
1. Coloque o `MoreiraSpec.exe` em um pendrive (ou pasta compartilhada).
2. Em cada computador, abra a aba **Inventário & Coleta (TI)** e preencha os campos opcionais (**Cliente**, **Setor**, **Patrimônio**, **Responsável**).
3. Clique em **"＋ Adicionar ao Excel Consolidado (.xlsx)"** e aponte para o mesmo arquivo (ex.: `Inventario_MoreiraSpec.xlsx` no pendrive).
4. Cada nova máquina será adicionada (ou atualizada) automaticamente em uma linha própria na planilha consolidada.

### 3. Parque de Máquinas dentro da Empresa (Coleta Diária Automática)
*Ideal para monitorar dezenas de PCs automaticamente todos os dias:*
- **Pela interface:** na aba **Inventário & Coleta (TI)**, informe a pasta de destino (local ou rede, ex.: `\\SERVIDOR\InventarioTI`), escolha o horário e clique em **Ativar Coleta Diária**.
- **Em lote via GPO / Intune / Script de Logon (Modo Silencioso sem janela):**
  ```bat
  MoreiraSpec.exe --coleta-silenciosa --pasta "\\SERVIDOR\InventarioTI" --formato json,xlsx,csv --retencao 30
  ```
  Os dados são gravados de forma atômica em `inventario_consolidado.xlsx`, `inventario_atual.csv` (UTF-8 com BOM para Excel PT-BR), `historico_diario.csv` e snapshots JSON diários na subpasta `historico/`.

---

## Como Rodar pelo Código-Fonte

### Pré-requisitos
- Windows 10 ou Windows 11
- [Python 3.10+](https://www.python.org/downloads/) instalado

### Passos
```bash
# 1. Clone o repositório
git clone https://github.com/lmoreira2019/Moreira-Spec.git
cd Moreira-Spec

# 2. Instale as dependências
pip install -r requirements.txt

# 3. Execute o aplicativo
python main.py
```

---

## Como Compilar o `.exe` Portátil

O projeto já inclui o script automatizado `build.bat` configurado com **PyInstaller** (`--onefile --noconsole --noupx`):

1. Dê um duplo clique no arquivo **`build.bat`** (ou execute `build.bat` no Prompt de Comando).
2. O script instalará as dependências e gerará o executável único em:
   ```text
   dist\MoreiraSpec.exe
   ```

---

## Autor

Desenvolvido por **Lucas Ramos Moreira**

- WhatsApp (Contato / Suporte): [(31) 99496-1568](https://wa.me/5531994961568)
- GitHub: [https://github.com/lmoreira2019](https://github.com/lmoreira2019)
- Repositório: [https://github.com/lmoreira2019/Moreira-Spec](https://github.com/lmoreira2019/Moreira-Spec)

---

## Licença

Este projeto está licenciado sob a **Licença MIT** — consulte o arquivo [LICENSE](LICENSE) para mais detalhes.
