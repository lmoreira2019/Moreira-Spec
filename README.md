<div align="center">
  <img src="assets/ramaju_emblem.png" alt="Logo Ramaju Spec" width="130" />
  <h1>Ramaju Spec</h1>
  <p><strong>Diagnóstico, Monitoramento e Inventário de Hardware para Windows — Ramaju Sistemas</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Vers%C3%A3o-v3.0.0-38BDF8?style=for-the-badge" alt="Versão v3.0.0" />
    <img src="https://img.shields.io/badge/Plataforma-Windows%2010%2F11-0284C7?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-22D3EE?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Trial%20Gr%C3%A1tis-7%20Dias-22C55E?style=for-the-badge" alt="7 Dias Grátis" />
  </p>
</div>

---

## Sobre o Projeto

O **Ramaju Spec** é um software desktop profissional e portátil desenvolvido pela **Ramaju Sistemas** (*Technology. Quality. Innovation.*). Projetado com interface **Dark Premium** (e opção de Tema Claro), oferece diagnóstico técnico guiado, monitoramento em tempo real da sessão, auditoria completa de hardware/sistema operacional, gestão de inventário multi-cliente e geração de relatórios comerciais em PDF.

### Principais Recursos (v3.0.0)

- **Visão Geral (Dashboard):** alertas inteligentes reais (temperatura, pouco espaço em disco, saúde da bateria, fim de suporte do SO e reinicialização recomendada), 4 cards de monitoramento, identificação do equipamento e saúde por componente com critérios técnicos transparentes.
- **Diagnóstico Guiado:** classifica achados em `Normal`, `Atenção`, `Crítico` e `Não foi possível verificar`, detalhando evidência, impacto potencial e recomendação técnica.
- **Monitoramento em Tempo Real:** gráficos nativos de histórico da sessão para uso de CPU, uso de RAM, temperatura da CPU (quando disponível) e atividade de discos (MB/s), com janelas de `1 min`, `5 min` e `15 min`.
- **Páginas Detalhadas de Hardware & Sistema:**
  - **CPU:** geração Intel/AMD, núcleos, threads, frequências, cache L2/L3, temperatura e uso.
  - **Memória RAM:** perfil DDR, frequência atual/nominal, slots totais/ocupados/livres, Dual Channel e módulos físicos.
  - **GPU:** modelo, VRAM dedicada real (64-bit), versão/data de driver e resolução.
  - **Placa-mãe & BIOS:** fabricante, modelo, versão e data do firmware.
  - **Armazenamento:** discos NVMe/SSD/HDD, saúde S.M.A.R.T. e partições.
  - **Sistema Operacional, Drivers e Processos:** drivers assinados (`Win32_PnPSignedDriver`) e principais processos ativos por consumo de RAM/CPU.
- **Gestão, Inventário & Relatórios:**
  - **Inventário Multi-Cliente:** coleta em pendrive/rede, consolidador Excel e agendamento diário no Windows (`--coleta-silenciosa`).
  - **Histórico de Diagnósticos:** salva execuções e compara alterações de componentes ao longo do tempo.
  - **Relatórios Profissionais:** exportação em **PDF** (identidade Ramaju Spec), **CSV**, **Excel (`.xlsx`)**, **TXT** e **Copiar para WhatsApp**.
- **Planos & Trial de 7 Dias:** avaliação gratuita de 7 dias com todos os recursos Pro/Business liberados; após o período, os recursos essenciais permanecem gratuitos ou podem ser desbloqueados com chave offline (`RMJ-PRO-...` / `RMJ-BIZ-...`).

---

## Download (Portátil — v3.0.0)

Não precisa instalar Python para usar! Baixe o executável oficial **`RamajuSpec.exe` (v3.0.0)**:

- **[Baixar RamajuSpec.exe (v3.0.0)](https://github.com/lmoreira2019/Moreira-Spec/releases/latest/download/RamajuSpec.exe)**
- **[Ver todas as Releases](https://github.com/lmoreira2019/Moreira-Spec/releases)**
- **[Manual de Uso](docs/manual.html)**

> **Dica:** Para leitura completa de sensores térmicos (ACPI) e status avançado S.M.A.R.T. dos SSDs/HDs, execute o `RamajuSpec.exe` como Administrador.

---

## Como Rodar pelo Código-Fonte

```bash
git clone https://github.com/lmoreira2019/Moreira-Spec.git
cd Moreira-Spec
pip install -r requirements.txt
python main.py
```

### Modo Silencioso (Coleta Agendada / GPO)
```bat
RamajuSpec.exe --coleta-silenciosa --pasta "\\SERVIDOR\InventarioTI" --formato json,xlsx,csv --retencao 30
```

---

## Como Compilar o `.exe` Portátil

Execute o arquivo **`build.bat`** (ou `py -m PyInstaller --noconfirm --clean RamajuSpec.spec`) para gerar o executável único em:
```text
dist\RamajuSpec.exe
```

---

## Autor & Empresa

**Ramaju Sistemas** — Desenvolvido por **Lucas Ramos Moreira**

- GitHub: [https://github.com/lmoreira2019](https://github.com/lmoreira2019)
- Repositório: [https://github.com/lmoreira2019/Moreira-Spec](https://github.com/lmoreira2019/Moreira-Spec)

---

## Licença

Consulte o arquivo [LICENSE](LICENSE) para mais detalhes.
