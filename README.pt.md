[English](README.md) · [Русский](README.ru.md) · [Español](README.es.md) · **Português** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Mostra o que enche o seu disco, explica em palavras simples o que é cada coisa e ajuda a liberar espaço. Para Windows 10/11 (x64), em 11 idiomas.

![DiskLens](docs/screenshot.en.png)

## Instalação

1. Baixe `DiskLens-Setup-<version>.exe` na página de [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) e execute-o.
2. Se o Windows mostrar “O Windows protegeu seu PC”, clique em “Mais informações” e depois em “Executar assim mesmo”. Isso acontece porque o instalador não tem assinatura digital.

Não é preciso ser administrador. Para remover o aplicativo: Configurações do Windows → “Aplicativos” → “DiskLens”.

## O que ele faz

- **O que ocupa espaço**: uma lista clara no lugar de um labirinto de pastas: o que é cada item e se ele pode ser excluído.
- **Liberar espaço**: um plano que calcula quanto espaço você vai recuperar. Os caches seguros podem ser limpos de uma vez.
- **Mover**: move uma pasta para outra unidade e deixa um link no lugar, para que os programas continuem funcionando. Um botão a move de volta.
- **Novidades** e **Histórico**: arquivos novos dos últimos 7 e 30 dias, e o que cresceu entre uma verificação e outra.
- **Pastas**, **Arquivos grandes** e **Memória (RAM)**.
- **Ícone perto do relógio** — o botão Fechar esconde a janela ali e o programa continua em execução: passe o mouse para ver o espaço livre e clique para abrir a janela. Para sair, clique com o botão direito no ícone → “Sair”. Se preferir que o botão Fechar encerre o programa, desmarque “O botão Fechar minimiza para a área de notificação”.

Você pode verificar uma unidade inteira ou só uma pasta.

## Segurança

- Nada é excluído sem a sua confirmação, e você sempre vê a lista completa antes.
- O aplicativo se recusa a excluir ou mover arquivos do Windows, programas instalados, toda a sua pasta de usuário e chaves de login.
- Se a Lixeira estiver desativada em uma unidade, o aplicativo avisa em vez de prometer que os arquivos poderão ser restaurados.
- Em caches, apenas o conteúdo é excluído. Arquivos em uso e arquivos temporários com menos de um dia são mantidos.
- Ao mover, o original só é excluído depois que todos os arquivos forem copiados e comparados byte a byte. Se algo der errado, tudo volta para onde estava.
- O aplicativo só se conecta à internet quando você clica em “Verificar atualizações” ou uma vez por dia, se ativar a verificação automática (desativada por padrão), e somente ao GitHub. Cada atualização é verificada por uma assinatura digital antes de ser instalada. As configurações, o histórico de verificações e o registro de movimentações ficam em `%USERPROFILE%\.disklens`.

As dicas vêm de uma lista integrada de pastas conhecidas. Leia a explicação antes de excluir qualquer coisa: a decisão é sua.

## Executando a partir do código-fonte

Você precisa do Python 3.12 ou mais recente, sem outras bibliotecas. Execute `app.pyw`.

- Testes: `python -m unittest`
- Aplicativo e instalador: `powershell -File build.ps1` (requer PyInstaller e Inno Setup 6)

| Arquivo | O que há dentro |
|---|---|
| `app.pyw` | a janela |
| `core.py` | verificação, plano, histórico, memória |
| `rules.py` | a lista de pastas conhecidas: o que são e o que fazer com elas |
| `remove.py` | exclusão, com proteção contra erros |
| `relocate.py` | mover pastas para outra unidade |
| `tray.py` | o ícone perto do relógio, uma única cópia em execução |
| `i18n.py`, `lang/` | idiomas |

Autor: Fazilbek (Fazilbek-dev).
