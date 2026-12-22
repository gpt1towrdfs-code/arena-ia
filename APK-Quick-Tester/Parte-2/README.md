# APK Quick Tester — PARTE 4 / 5

**APK Quick Tester.exe** — app nativo para Windows (C + Win32 API, ~630 KB, sem dependências extras).

## O que a PARTE 4 entrega (ABA 4 — Opções & Desempenho)

1. **Detecção automática de hardware** (no iniciar e no botão "Detectar novamente"):
   - **Processador**: nome completo (registro do Windows) + nº de threads
   - **Memória RAM**: total físico (GlobalMemoryStatusEx)
   - **Placa de vídeo**: enumeração DXGI (dxgi.dll) — identifica GPU dedicada
     (memória própria ≥ 512 MB) e diferencia de integrada (Intel HD/UHD/Iris)
2. **Opções de desempenho**:
   - 🧠 **Limite de consumo de RAM** — slider de 10% a 100%, mostrando GB
   - ⚡ **Prioridade de CPU** — Baixa / Normal / Alta (aplicada na extração de APKs)
   - 🎮 **Aceleração por GPU** — botão liga/desliga
3. **Detecção inteligente**: sem GPU dedicada, a opção fica CINZA/indisponível e mostra
   *"O dispositivo atual não possui uma GPU dedicada"*; com GPU dedicada, ativa/desativa.
4. **Persistência**: ram/prio/gpu salvos em settings.dat junto com o tema (Parte 3).

## Partes anteriores (mantidas)
- Parte 1: janela, 4 abas, arrastar APK
- Parte 2: extração com progresso, botão Iniciar, aba Saves & Aplicativos Salvos
- Parte 3: Temas (Light/Dark/imagem própria/cor sólida) com repintura completa

## Onde ficam os dados

```
%LOCALAPPDATA%\APKQuickTester\
├── apps\          → APKs extraídos
├── saves\         → saves dos jogos/aplicativos
├── apps.dat       → lista de aplicativos salvos
└── settings.dat   → tema + ram/prio/gpu
```

## Como compilar (fonte em `src/`)

Linux + llvm-mingw: `./src/build.sh`
Windows + mingw-w64:

```
x86_64-w64-mingw32-windres src/app.rc -O coff -o app_res.o
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Isrc -o "APK Quick Tester.exe" ^
    src/main.c src/apk_core.c src/miniz.c app_res.o ^
    -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32 -lcomdlg32 -lwindowscodecs -ldxgi
```

- `main.c` — interface Win32 completa (temas, abas, extração, desempenho)
- `apk_core.c/h` — núcleo portátil testado (35 checks OK)
- `miniz.c/h` — ZIP em C puro (domínio público)
- `src/test_core.c` — testes do núcleo

## Próxima parte

- **Parte 5** — execução real do APK + saves + ajustes finais
