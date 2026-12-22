# APK Quick Tester — PARTE 5 (v2) — RUNTIME ANDROID INTEGRADO

**APK Quick Tester.exe** — app nativo para Windows (C + Win32, ~660 KB).

## Como funciona a execução (sem celular, sem ADB, sem passos manuais)

Ao clicar em **Iniciar**:

1. **Se houver emulador Android instalado** (BlueStacks, LDPlayer, Nox, MEmu, MuMu):
   usa o seu — inicia com o APK e abre o app direto (instala e lança via componentes internos).
2. **Caso contrário, usa o runtime Android INTEGRADO**, preparado 100% automaticamente
   pelo programa (apenas na primeira execução, ~1,7 GB de download, ~6 GB de disco):
   - **Emulador Android oficial do Google** (versão mais recente, consultada automaticamente);
   - **Imagem de sistema Android 12 (x86_64)** com **tradução ARM→x86 nativa**
     (roda APKs ARM e x86);
   - **Espelhador de tela** que abre o aplicativo numa **janela própria do Windows,
     mostrando SOMENTE o app** (sem interface do Android, sem Play Store, sem desktop virtual);
   - Máquina virtual Android criada pelo próprio programa (AVD "APKQT"),
     invisível em segundo plano, com **limite de RAM (Job Object)**, **núcleos de CPU**
     e **GPU** conforme as configurações da ABA 4;
   - Nas próximas execuções, o Android inicia rapidamente (imagem já preparada).

O download é feito direto dos servidores oficiais do Google (dl.google.com) e do
scrcpy (GitHub) — o programa localiza sozinho as versões atuais consultando os
metadados oficiais.

## Histórico
- P1 janela/abas/arrastar · P2 extração+Saves · P3 Temas · P4 Hardware/Desempenho
- P5 execução real: runtime integrado + app em janela própria

## Dados
```
%LOCALAPPDATA%\APKQuickTester\
├── runtime\       → emulador, imagem de sistema, componentes, espelhador, AVD
├── apps\ · saves\ · apps.dat · settings.dat
```

## Compilar (src/)
Linux + llvm-mingw: `./src/build.sh` (inclui -lwininet).
