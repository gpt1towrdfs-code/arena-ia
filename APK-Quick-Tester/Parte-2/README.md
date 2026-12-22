# APK Quick Tester — PARTE 5/5 (VERSÃO FINAL)

**APK Quick Tester.exe** — app nativo para Windows (C + Win32 API, ~650 KB, sem dependências).

## Como o botão "Iniciar" executa o APK (de verdade)

Um .EXE nativo não contém o Android dentro dele — por isso o programa usa o
**ambiente Android disponível no PC**, nesta ordem:

1. **adb (Android platform-tools)** + dispositivo:
   - celular conectado via USB com "Depuração USB" ativada;
   - WSA (Windows Subsystem for Android) na porta 5855;
   - qualquer emulador já aberto (procura nas portas 5555/5556/62001/62025/21503/7555/16384).
2. **Emulador instalado** (procurado em Program Files): BlueStacks 5, LDPlayer 9/4,
   NoxPlayer, MEmu, MuMu Player 12/6 — iniciado **já com o APK**, com limite de
   RAM e prioridade de CPU aplicados; depois o programa conecta via adb para
   instalar e abrir o app automaticamente.

O aplicativo é aberto **DIRETO na tela do app** (via `adb shell monkey` com
LAUNCHER): **sem Play Store, sem tela inicial do Android** — foco total para o
desenvolvedor testar o próprio app e procurar bugs.

- **APKs x86 e ARM**: ambos funcionam; ARM executa pela camada de tradução
  ARM→x86 do ambiente (Intel Bridge nos emuladores, ou dispositivo ARM real).
- **Nome do pacote**: extraído do AndroidManifest.xml binário (parser AXML
  próprio, validado com APK real) — usado para abrir o app automaticamente.
- **Configurações da ABA 4 aplicadas na execução**:
  - limite de RAM → **Job Object** do Windows (`JOB_OBJECT_LIMIT_PROCESS_MEMORY`)
    no processo do ambiente Android;
  - prioridade de CPU → `SetPriorityClass` (IDLE/NORMAL/HIGH);
  - aceleração por GPU → preferência registrada e usada quando o ambiente suporta.
- **Registro de execução**: cada "Iniciar" bem-sucedido grava
  `saves\<app>\execucao.txt` (data/hora, pacote, ambiente) — a ABA 2 mostra o
  histórico real de execuções.
- **Sem ambiente disponível**: o programa explica as 3 opções (celular/adb,
  emulador, platform-tools) e oferece abrir a página oficial de download.

## Histórico completo (Partes 1-5)
- **P1**: janela, 4 abas, arrastar APK · **P2**: extração com progresso, botão
  Iniciar, aba Saves persistente · **P3**: Temas (Light/Dark/imagem/cor)
  · **P4**: hardware detectado + opções de desempenho · **P5**: execução real.

## Dados
```
%LOCALAPPDATA%\APKQuickTester\  apps\ · saves\ · apps.dat · settings.dat
```

## Compilar (fonte em src/)
Linux + llvm-mingw: `./src/build.sh` · Windows + mingw-w64:
```
x86_64-w64-mingw32-windres src/app.rc -O coff -o app_res.o
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Isrc -o "APK Quick Tester.exe" ^
    src/main.c src/apk_core.c src/miniz.c app_res.o ^
    -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32 -lcomdlg32 -lwindowscodecs -ldxgi
```
