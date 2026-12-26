/*
 * NexoMirror - painel de configuracao (launcher) para Windows x64.
 *
 * Um unico .exe: contem embutidos o cliente de espelhamento (scrcpy modificado,
 * Apache-2.0), o ADB (Android Platform Tools) e o servidor do Android.
 * Ao abrir, extrai esses arquivos para %LOCALAPPDATA%\NexoMirror\bin e
 * executa a sessao conforme as opcoes do painel.
 */
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

/* IDs dos recursos embutidos (ver resources.rc) */
#define RES_ICON_APP   1
#define RES_ADB        101
#define RES_ADBAPI     102
#define RES_ADBUSB     103
#define RES_SERVER     104
#define RES_CORE       105
#define RES_PNG        106

enum {
    ID_MODE = 201, ID_MAXSIZE, ID_BITRATE, ID_FPS, ID_SOUND, ID_SCREEN,
    ID_BRIGHT, ID_FILL, ID_APP, ID_START, ID_STOP, ID_RESTORE, ID_INFO, ID_LOG,
    ID_DEVICE, ID_REFRESH, ID_OTG,
    ID_LBL_BASE
};

#define WM_APP_LOG  (WM_APP + 1)
#define WM_APP_DONE (WM_APP + 2)

typedef struct {
    int mode;      /* 0 = qualidade, 1 = desempenho */
    int maxsize;
    int bitrate;   /* Mbps */
    int fps;
    int sound;     /* 1 = transmitir som */
    int screen;    /* 0 = normal, 1 = reduzir brilho, 2 = apagar tela */
    int bright;    /* 0-255, usado com screen == 1 */
    int fill;      /* 1 = ajustar resolucao do celular a proporcao do PC */
    int otg;       /* 1 = teclado e mouse do PC como dispositivos HID (OTG) */
    wchar_t app[128];
    wchar_t serial[64];
} Config;

static HWND g_hwnd, g_log, g_info, g_start, g_stop, g_restore;
static HFONT g_font;
static wchar_t g_bin[MAX_PATH], g_adb[MAX_PATH], g_core[MAX_PATH], g_state[MAX_PATH];
static HANDLE g_proc = NULL;
static HANDLE g_thread = NULL;
static volatile LONG g_running = 0;
static wchar_t g_serial[64];          /* celular em uso na sessao */
static wchar_t g_devs[8][64];         /* seriais dos celulares encontrados */
static int g_ndevs = 0;
static HWND g_dev;

/* ------------------------------------------------------------ utilidades */

static void log_w(const wchar_t *s) {
    wchar_t *cp = _wcsdup(s);
    if (cp) PostMessageW(g_hwnd, WM_APP_LOG, 0, (LPARAM)cp);
}

static void trim_ascii(char *s) {
    size_t n = strlen(s);
    while (n && (s[n - 1] == '\r' || s[n - 1] == '\n' || s[n - 1] == ' ' || s[n - 1] == '\t')) s[--n] = 0;
    char *p = s;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    if (p != s) memmove(s, p, strlen(p) + 1);
}

/* Executa "adb <args>" sem janela e captura a saida. Retorna o codigo de saida. */
static int run_adb(const wchar_t *args, char *out, DWORD outsz) {
    SECURITY_ATTRIBUTES sa = { sizeof(sa), NULL, TRUE };
    HANDLE rd = NULL, wr = NULL;
    out[0] = 0;
    if (!CreatePipe(&rd, &wr, &sa, 0)) return -1;
    SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);

    STARTUPINFOW si;
    memset(&si, 0, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdOutput = wr;
    si.hStdError = wr;

    wchar_t cmd[2048];
    _snwprintf(cmd, 2048, L"\"%ls\" %ls", g_adb, args);
    PROCESS_INFORMATION pi;
    memset(&pi, 0, sizeof(pi));
    BOOL ok = CreateProcessW(NULL, cmd, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, g_bin, &si, &pi);
    CloseHandle(wr);
    if (!ok) {
        CloseHandle(rd);
        return -1;
    }
    DWORD total = 0, n = 0;
    while (total < outsz - 1 && ReadFile(rd, out + total, outsz - 1 - total, &n, NULL) && n > 0) total += n;
    out[total] = 0;
    WaitForSingleObject(pi.hProcess, 60000);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    CloseHandle(rd);
    return (int)code;
}

/* Executa um comando "adb shell ..." e so registra a saida no log. */
/* Executa "adb -s <serial> <args>" (ou "adb <args>" se nenhum celular escolhido). */
static int adb_dev(const wchar_t *args, char *out, DWORD outsz) {
    wchar_t full[1536];
    if (g_serial[0]) _snwprintf(full, 1536, L"-s %ls %ls", g_serial, args);
    else _snwprintf(full, 1536, L"%ls", args);
    return run_adb(full, out, outsz);
}

static void adb_shell(const wchar_t *shellargs) {
    char out[1024];
    wchar_t args[1024];
    _snwprintf(args, 1024, L"shell %ls", shellargs);
    adb_dev(args, out, sizeof(out));
    trim_ascii(out);
}

static BOOL device_ready(void) {
    char out[4096];
    run_adb(L"devices", out, sizeof(out));
    if (!g_serial[0]) return strstr(out, "\tdevice") != NULL;
    char ser[64];
    WideCharToMultiByte(CP_UTF8, 0, g_serial, -1, ser, sizeof(ser), NULL, NULL);
    size_t n = strlen(ser);
    for (char *p = strstr(out, ser); p; p = strstr(p + 1, ser)) {
        if ((p == out || p[-1] == '\n') && strncmp(p + n, "\tdevice", 7) == 0) return TRUE;
    }
    return FALSE;
}

/* Lista os celulares conectados (estado "device") no combo. */
static void refresh_devices(void) {
    char out[4096];
    SendMessageW(g_dev, CB_RESETCONTENT, 0, 0);
    g_ndevs = 0;
    run_adb(L"devices -l", out, sizeof(out));
    char *line = out;
    while (*line) {
        char *eol = strchr(line, '\n');
        if (eol) *eol = 0;
        char ser[64] = { 0 }, state[32] = { 0 }, model[64] = { 0 };
        if (sscanf(line, "%63s %31s", ser, state) == 2 && strcmp(state, "device") == 0 && g_ndevs < 8) {
            char *m = strstr(line, "model:");
            if (m) sscanf(m + 6, "%63s", model);
            wchar_t wser[64], wmodel[64], disp[160];
            MultiByteToWideChar(CP_UTF8, 0, ser, -1, wser, 64);
            MultiByteToWideChar(CP_UTF8, 0, model, -1, wmodel, 64);
            _snwprintf(disp, 160, L"%ls  (%ls)", wser, model[0] ? wmodel : L"celular");
            wcscpy(g_devs[g_ndevs], wser);
            SendMessageW(g_dev, CB_ADDSTRING, 0, (LPARAM)disp);
            g_ndevs++;
        }
        if (!eol) break;
        line = eol + 1;
    }
    if (g_ndevs == 0) SendMessageW(g_dev, CB_ADDSTRING, 0, (LPARAM)L"(nenhum celular encontrado)");
    SendMessageW(g_dev, CB_SETCURSEL, 0, 0);
    wchar_t msg[128];
    _snwprintf(msg, 128, L"Celulares encontrados: %d", g_ndevs);
    log_w(msg);
}

/* Le "settings get system <chave>" e devolve o valor (ou "" se nulo). */
static void get_setting(const wchar_t *key, char *dst, size_t n) {
    char out[256];
    wchar_t args[256];
    _snwprintf(args, 256, L"shell settings get system %ls", key);
    adb_dev(args, out, sizeof(out));
    trim_ascii(out);
    if (strcmp(out, "null") == 0) out[0] = 0;
    strncpy(dst, out, n - 1);
    dst[n - 1] = 0;
}

static BOOL extract_res(int id, const wchar_t *name) {
    HRSRC h = FindResourceW(NULL, MAKEINTRESOURCEW(id), RT_RCDATA);
    if (!h) return FALSE;
    HGLOBAL g = LoadResource(NULL, h);
    if (!g) return FALSE;
    DWORD size = SizeofResource(NULL, h);
    void *data = LockResource(g);
    wchar_t path[MAX_PATH];
    _snwprintf(path, MAX_PATH, L"%ls\\%ls", g_bin, name);

    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return TRUE; /* em uso (ex.: adb ja rodando): usa o existente */
    DWORD written = 0;
    BOOL ok = WriteFile(f, data, size, &written, NULL) && written == size;
    CloseHandle(f);
    return ok;
}

static BOOL prepare_files(void) {
    wchar_t base[MAX_PATH];
    DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", base, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return FALSE;
    _snwprintf(g_bin, MAX_PATH, L"%ls\\NexoMirror", base);
    CreateDirectoryW(g_bin, NULL);
    _snwprintf(g_bin, MAX_PATH, L"%ls\\NexoMirror\\bin", base);
    CreateDirectoryW(g_bin, NULL);

    _snwprintf(g_adb, MAX_PATH, L"%ls\\adb.exe", g_bin);
    _snwprintf(g_core, MAX_PATH, L"%ls\\nexomirror-core.exe", g_bin);
    _snwprintf(g_state, MAX_PATH, L"%ls\\session.txt", g_bin);

    BOOL ok = TRUE;
    ok &= extract_res(RES_ADB, L"adb.exe");
    ok &= extract_res(RES_ADBAPI, L"AdbWinApi.dll");
    ok &= extract_res(RES_ADBUSB, L"AdbWinUsbApi.dll");
    ok &= extract_res(RES_SERVER, L"scrcpy-server");
    ok &= extract_res(RES_CORE, L"nexomirror-core.exe");
    ok &= extract_res(RES_PNG, L"scrcpy.png");
    SetEnvironmentVariableW(L"ADB", g_adb);
    return ok;
}

/* ------------------------------------------------ calculo da proporcao */

/* Resolucao alvo: 75% da maior dimensao do celular, com a proporcao do monitor. */
static void compute_fill(int pw, int ph, int mw, int mh, int *nw, int *nh) {
    int longest = pw > ph ? pw : ph;
    int side = longest * 3 / 4;
    if (mw >= mh) {
        *nw = side;
        *nh = (int)((long long)side * mh / mw);
    } else {
        *nh = side;
        *nw = (int)((long long)side * mw / mh);
    }
    *nw &= ~1;
    *nh &= ~1;
}

/* ------------------------------------------------ estado e restauracao */

static void save_state(const char *orig_bright, const char *orig_bmode,
                       int pw, int ph, int dimmed, int fill, int screen_off) {
    char buf[512], ser[64] = { 0 };
    WideCharToMultiByte(CP_UTF8, 0, g_serial, -1, ser, sizeof(ser), NULL, NULL);
    _snprintf(buf, sizeof(buf),
              "serial=%s\r\nbright=%s\r\nbmode=%s\r\nsize=%dx%d\r\ndim=%d\r\nfill=%d\r\noff=%d\r\n",
              ser, orig_bright, orig_bmode, pw, ph, dimmed, fill, screen_off);
    HANDLE f = CreateFileW(g_state, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    DWORD w = 0;
    WriteFile(f, buf, (DWORD)strlen(buf), &w, NULL);
    CloseHandle(f);
}

static int read_flag(const char *txt, const char *key) {
    const char *p = strstr(txt, key);
    return p && p[strlen(key)] == '1';
}

static void read_value(const char *txt, const char *key, char *dst, size_t n) {
    dst[0] = 0;
    const char *p = strstr(txt, key);
    if (!p) return;
    p += strlen(key);
    size_t i = 0;
    while (p[i] && p[i] != '\r' && p[i] != '\n' && i < n - 1) { dst[i] = p[i]; i++; }
    dst[i] = 0;
}

/* Desfaz o que a ultima sessao alterou no celular (usa session.txt). */
static void restore_from_state(void) {
    HANDLE f = CreateFileW(g_state, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    char txt[512] = { 0 };
    DWORD r = 0;
    ReadFile(f, txt, sizeof(txt) - 1, &r, NULL);
    CloseHandle(f);

    char ser[64];
    read_value(txt, "serial=", ser, sizeof(ser));
    if (ser[0]) MultiByteToWideChar(CP_UTF8, 0, ser, -1, g_serial, 64);
    if (!device_ready()) {
        log_w(L"Restauracao pendente: conecte o celular para restaurar brilho e tamanho.");
        return;
    }
    char v[64];
    if (read_flag(txt, "dim=")) {
        read_value(txt, "bmode=", v, sizeof(v));
        if (v[0]) {
            wchar_t a[128];
            _snwprintf(a, 128, L"settings put system screen_brightness_mode %hs", v);
            adb_shell(a);
        }
        read_value(txt, "bright=", v, sizeof(v));
        if (v[0]) {
            wchar_t a[128];
            _snwprintf(a, 128, L"settings put system screen_brightness %hs", v);
            adb_shell(a);
        }
        log_w(L"Brilho do celular restaurado.");
    }
    if (read_flag(txt, "fill=")) {
        adb_shell(L"wm size reset");
        log_w(L"Resolucao do celular restaurada.");
    }
    if (read_flag(txt, "off=")) {
        adb_shell(L"input keyevent KEYCODE_WAKEUP");
    }
    DeleteFileW(g_state);
}

/* ------------------------------------------------ sessao */

static DWORD WINAPI session_thread(LPVOID param) {
    Config c = *(Config *)param;
    free(param);
    wcscpy(g_serial, c.serial);

    log_w(L"Iniciando ADB e procurando o celular...");
    run_adb(L"start-server", (char[256]){ 0 }, 256);
    if (!device_ready()) {
        log_w(L"Nenhum celular encontrado. Ative a Depuracao USB e conecte o cabo.");
        goto done;
    }

    /* Versao do Android: a captura de som exige Android 11 (API 30) ou superior */
    char sdk_out[64] = { 0 };
    adb_dev(L"shell getprop ro.build.version.sdk", sdk_out, sizeof(sdk_out));
    int sdk = atoi(sdk_out);
    int audio_ok = (sdk == 0) || sdk >= 30;
    if (c.sound && sdk > 0 && sdk < 30) {
        log_w(L"Som: este celular nao permite captura de som (requer Android 11+). O som sera desativado.");
    }
    if (c.sound && sdk == 30) {
        log_w(L"Android 11: mantenha a TELA DO CELULAR DESBLOQUEADA ao iniciar, senao o som nao e capturado.");
    }

    /* Le o estado original do celular antes de alterar qualquer coisa */
    char orig_bright[32], orig_bmode[32], orig_size[64];
    get_setting(L"screen_brightness", orig_bright, sizeof(orig_bright));
    get_setting(L"screen_brightness_mode", orig_bmode, sizeof(orig_bmode));
    if (!orig_bright[0]) strcpy(orig_bright, "128");
    if (!orig_bmode[0]) strcpy(orig_bmode, "1");

    int pw = 0, ph = 0;
    char sz[256];
    adb_dev(L"shell wm size", sz, sizeof(sz));
    char *ps = strstr(sz, "Physical size:");
    if (ps) sscanf(ps, "Physical size: %dx%d", &pw, &ph);
    orig_size[0] = 0;
    if (pw == 0 || ph == 0) {
        pw = 1080;
        ph = 2400;
    }

    int do_dim = (c.screen == 1);
    int do_off = (c.screen == 2);
    int do_fill = c.fill;
    save_state(orig_bright, orig_bmode, pw, ph, do_dim, do_fill, do_off);

    if (do_dim) {
        wchar_t a[128];
        adb_shell(L"settings put system screen_brightness_mode 0");
        _snwprintf(a, 128, L"settings put system screen_brightness %d", c.bright);
        adb_shell(a);
        log_w(L"Brilho do celular reduzido.");
    }
    if (do_fill) {
        int mw = GetSystemMetrics(SM_CXSCREEN), mh = GetSystemMetrics(SM_CYSCREEN);
        int nw = 0, nh = 0;
        compute_fill(pw, ph, mw > 0 ? mw : 1920, mh > 0 ? mh : 1080, &nw, &nh);
        wchar_t a[128], msg[256];
        _snwprintf(a, 128, L"wm size %dx%d", nw, nh);
        adb_shell(a);
        _snwprintf(msg, 256, L"Resolucao do celular ajustada para %dx%d (proporcao da tela do PC).", nw, nh);
        log_w(msg);
    }

    /* Monta os argumentos do cliente */
    wchar_t args[1536];
    int n = _snwprintf(args, 1536,
        L"\"%ls\" --preset=%ls --max-size=%d --video-bit-rate=%dM --max-fps=%d --window-title=NexoMirror",
        g_core, c.mode == 0 ? L"quality" : L"game", c.maxsize, c.bitrate, c.fps);
    if (!c.sound || !audio_ok) {
        wcscat(args, L" --no-audio");
    } else {
        /* som inteiro do celular vai para o PC e a saida do celular fica muda;
           --require-audio: se a captura falhar, a sessao avisa em vez de seguir sem som */
        wcscat(args, L" --audio-source=output --require-audio");
    }
    if (do_off) wcscat(args, L" --turn-screen-off");
    if (c.otg) wcscat(args, L" --keyboard=uhid --mouse=uhid");
    if (c.app[0]) {
        wchar_t extra[200];
        _snwprintf(extra, 200, L" --start-app=%ls", c.app);
        wcscat(args, extra);
    }
    (void)n;
    {
        wchar_t extra[120];
        _snwprintf(extra, 120, L" --serial=%ls", c.serial);
        wcscat(args, extra);
    }

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof(si));
    memset(&pi, 0, sizeof(pi));
    si.cb = sizeof(si);
    if (!CreateProcessW(NULL, args, NULL, NULL, FALSE, 0, NULL, g_bin, &si, &pi)) {
        wchar_t msg[160];
        _snwprintf(msg, 160, L"Falha ao iniciar o espelhamento (erro %lu).", GetLastError());
        log_w(msg);
        goto done;
    }
    CloseHandle(pi.hThread);
    g_proc = pi.hProcess;
    log_w(L"Espelhamento iniciado. Feche a janela do celular ou clique em Parar.");
    WaitForSingleObject(g_proc, INFINITE);
    DWORD code = 0;
    GetExitCodeProcess(g_proc, &code);
    CloseHandle(g_proc);
    g_proc = NULL;
    {
        wchar_t msg[160];
        _snwprintf(msg, 160, L"Espelhamento encerrado (codigo %lu).", code);
        log_w(msg);
    }

done:
    restore_from_state();
    InterlockedExchange(&g_running, 0);
    PostMessageW(g_hwnd, WM_APP_DONE, 0, 0);
    return 0;
}

/* ------------------------------------------------ interface */

static HWND mk(const wchar_t *cls, const wchar_t *text, DWORD style, int x, int y, int w, int h, int id) {
    HWND hw = CreateWindowExW(0, cls, text, WS_CHILD | WS_VISIBLE | style, x, y, w, h,
                              g_hwnd, (HMENU)(INT_PTR)id, GetModuleHandleW(NULL), NULL);
    if (hw) SendMessageW(hw, WM_SETFONT, (WPARAM)g_font, TRUE);
    return hw;
}

static void label(const wchar_t *text, int x, int y, int w) {
    mk(L"STATIC", text, 0, x, y + 3, w, 20, ID_LBL_BASE + y);
}

static void set_mode_defaults(int mode) {
    if (mode == 0) {
        SetDlgItemInt(g_hwnd, ID_MAXSIZE, 2560, FALSE);
        SetDlgItemInt(g_hwnd, ID_BITRATE, 16, FALSE);
        SetDlgItemInt(g_hwnd, ID_FPS, 60, FALSE);
    } else {
        SetDlgItemInt(g_hwnd, ID_MAXSIZE, 1280, FALSE);
        SetDlgItemInt(g_hwnd, ID_BITRATE, 8, FALSE);
        SetDlgItemInt(g_hwnd, ID_FPS, 120, FALSE);
    }
}

static void update_info(void) {
    int mode = (int)SendDlgItemMessageW(g_hwnd, ID_MODE, CB_GETCURSEL, 0, 0);
    BOOL ok;
    UINT ms = GetDlgItemInt(g_hwnd, ID_MAXSIZE, &ok, FALSE);
    UINT br = GetDlgItemInt(g_hwnd, ID_BITRATE, &ok, FALSE);
    UINT fps = GetDlgItemInt(g_hwnd, ID_FPS, &ok, FALSE);
    int sound = IsDlgButtonChecked(g_hwnd, ID_SOUND) == BST_CHECKED;
    int screen = (int)SendDlgItemMessageW(g_hwnd, ID_SCREEN, CB_GETCURSEL, 0, 0);
    wchar_t txt[256];
    _snwprintf(txt, 256,
        L"Resolucao ate %u px  |  %u Mbps  |  %u FPS  |  Som: %ls  |  Celular: %ls%ls",
        ms, br, fps, sound ? L"sim" : L"nao",
        screen == 1 ? L"brilho reduzido" : screen == 2 ? L"tela apagada" : L"normal",
        IsDlgButtonChecked(g_hwnd, ID_FILL) == BST_CHECKED ? L"  |  preencher janela" : L"");
    (void)mode;
    SetWindowTextW(g_info, txt);
}

static BOOL read_config(Config *c, wchar_t *err, size_t errn);

static BOOL read_config(Config *c, wchar_t *err, size_t errn) {
    BOOL ok1, ok2, ok3, ok4;
    c->mode = (int)SendDlgItemMessageW(g_hwnd, ID_MODE, CB_GETCURSEL, 0, 0);
    c->maxsize = (int)GetDlgItemInt(g_hwnd, ID_MAXSIZE, &ok1, FALSE);
    c->bitrate = (int)GetDlgItemInt(g_hwnd, ID_BITRATE, &ok2, FALSE);
    c->fps = (int)GetDlgItemInt(g_hwnd, ID_FPS, &ok3, FALSE);
    c->bright = (int)GetDlgItemInt(g_hwnd, ID_BRIGHT, &ok4, FALSE);
    c->sound = IsDlgButtonChecked(g_hwnd, ID_SOUND) == BST_CHECKED;
    c->screen = (int)SendDlgItemMessageW(g_hwnd, ID_SCREEN, CB_GETCURSEL, 0, 0);
    c->fill = IsDlgButtonChecked(g_hwnd, ID_FILL) == BST_CHECKED;
    c->otg = IsDlgButtonChecked(g_hwnd, ID_OTG) == BST_CHECKED;
    GetDlgItemTextW(g_hwnd, ID_APP, c->app, 128);

    int di = (int)SendMessageW(g_dev, CB_GETCURSEL, 0, 0);
    if (di < 0 || di >= g_ndevs) {
        _snwprintf(err, errn, L"Nenhum celular selecionado. Conecte o cabo e clique em Atualizar.");
        return FALSE;
    }
    wcscpy(c->serial, g_devs[di]);
    if (!ok1 || !ok2 || !ok3 || !ok4) { _snwprintf(err, errn, L"Preencha os campos numericos."); return FALSE; }
    if (c->maxsize < 480 || c->maxsize > 4096) { _snwprintf(err, errn, L"Resolucao deve ficar entre 480 e 4096."); return FALSE; }
    if (c->bitrate < 1 || c->bitrate > 50) { _snwprintf(err, errn, L"Bitrate deve ficar entre 1 e 50 Mbps."); return FALSE; }
    if (c->fps < 15 || c->fps > 240) { _snwprintf(err, errn, L"FPS deve ficar entre 15 e 240."); return FALSE; }
    if (c->bright < 1 || c->bright > 255) { _snwprintf(err, errn, L"Brilho deve ficar entre 1 e 255."); return FALSE; }
    if (c->mode < 0) c->mode = 0;
    if (c->screen < 0) c->screen = 0;
    return TRUE;
}

static void start_session(void) {
    if (InterlockedCompareExchange(&g_running, 1, 0) != 0) {
        log_w(L"Ja existe uma sessao em andamento.");
        return;
    }
    Config *c = (Config *)calloc(1, sizeof(Config));
    wchar_t err[256];
    if (!c || !read_config(c, err, 256)) {
        free(c);
        InterlockedExchange(&g_running, 0);
        MessageBoxW(g_hwnd, err[0] ? err : L"Erro interno.", L"NexoMirror", MB_ICONWARNING);
        return;
    }
    EnableWindow(g_start, FALSE);
    g_thread = CreateThread(NULL, 0, session_thread, c, 0, NULL);
    if (!g_thread) {
        free(c);
        InterlockedExchange(&g_running, 0);
        EnableWindow(g_start, TRUE);
        log_w(L"Nao foi possivel iniciar a sessao.");
    }
}

static DWORD WINAPI restore_thread(LPVOID p) {
    (void)p;
    restore_from_state();
    log_w(L"Restauracao concluida.");
    return 0;
}

static LRESULT CALLBACK wndproc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE: {
        g_hwnd = hwnd;
        g_font = (HFONT)GetStockObject(DEFAULT_GUI_FONT);
        int y = 15;
        label(L"Celular a espelhar:", 20, y, 200);
        g_dev = mk(L"COMBOBOX", L"", CBS_DROPDOWNLIST | WS_VSCROLL, 230, y, 200, 200, ID_DEVICE);
        mk(L"BUTTON", L"Atualizar", BS_PUSHBUTTON, 440, y - 1, 90, 24, ID_REFRESH);
        y += 35;
        label(L"Modo de desempenho:", 20, y, 200);
        HWND mode = mk(L"COMBOBOX", L"", CBS_DROPDOWNLIST | WS_VSCROLL, 230, y, 280, 200, ID_MODE);
        SendMessageW(mode, CB_ADDSTRING, 0, (LPARAM)L"Qualidade (fidelidade visual)");
        SendMessageW(mode, CB_ADDSTRING, 0, (LPARAM)L"Desempenho (jogo, mais fluidez)");
        SendMessageW(mode, CB_SETCURSEL, 0, 0);

        y += 35; label(L"Resolucao maxima (px):", 20, y, 200);
        mk(L"EDIT", L"2560", WS_BORDER | ES_NUMBER | ES_AUTOHSCROLL, 230, y, 120, 22, ID_MAXSIZE);
        y += 35; label(L"Bitrate de video (Mbps):", 20, y, 200);
        mk(L"EDIT", L"16", WS_BORDER | ES_NUMBER | ES_AUTOHSCROLL, 230, y, 120, 22, ID_BITRATE);
        y += 35; label(L"FPS maximo:", 20, y, 200);
        mk(L"EDIT", L"60", WS_BORDER | ES_NUMBER | ES_AUTOHSCROLL, 230, y, 120, 22, ID_FPS);

        y += 35;
        HWND snd = mk(L"BUTTON", L"Som do celular vai para o PC (celular fica mudo)", BS_AUTOCHECKBOX, 20, y, 400, 22, ID_SOUND);
        CheckDlgButton(hwnd, ID_SOUND, BST_CHECKED);
        (void)snd;

        y += 35;
        mk(L"BUTTON", L"Usar teclado e mouse do PC no celular (modo OTG)", BS_AUTOCHECKBOX, 20, y, 490, 22, ID_OTG);

        y += 35; label(L"Tela do celular:", 20, y, 200);
        HWND scr = mk(L"COMBOBOX", L"", CBS_DROPDOWNLIST | WS_VSCROLL, 230, y, 280, 200, ID_SCREEN);
        SendMessageW(scr, CB_ADDSTRING, 0, (LPARAM)L"Normal");
        SendMessageW(scr, CB_ADDSTRING, 0, (LPARAM)L"Reduzir o brilho");
        SendMessageW(scr, CB_ADDSTRING, 0, (LPARAM)L"Apagar a tela (escura)");
        SendMessageW(scr, CB_SETCURSEL, 0, 0);

        y += 35; label(L"Brilho se reduzir (1-255):", 20, y, 200);
        mk(L"EDIT", L"10", WS_BORDER | ES_NUMBER | ES_AUTOHSCROLL, 230, y, 120, 22, ID_BRIGHT);

        y += 35;
        mk(L"BUTTON", L"Preencher a janela do PC (ajusta a resolucao do celular)", BS_AUTOCHECKBOX, 20, y, 490, 22, ID_FILL);

        y += 35; label(L"Pacote do app (vazio = tela inteira):", 20, y, 210);
        mk(L"EDIT", L"", WS_BORDER | ES_AUTOHSCROLL, 230, y, 280, 22, ID_APP);

        y += 40;
        g_info = mk(L"STATIC", L"", 0, 20, y, 490, 36, ID_INFO);

        y += 46;
        g_start = mk(L"BUTTON", L"Iniciar espelhamento", BS_DEFPUSHBUTTON, 20, y, 180, 34, ID_START);
        g_stop = mk(L"BUTTON", L"Parar", BS_PUSHBUTTON, 210, y, 110, 34, ID_STOP);
        g_restore = mk(L"BUTTON", L"Restaurar celular", BS_PUSHBUTTON, 330, y, 180, 34, ID_RESTORE);

        y += 46;
        g_log = mk(L"EDIT", L"", WS_BORDER | WS_VSCROLL | ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL,
                   20, y, 490, 150, ID_LOG);

        set_mode_defaults(0);
        refresh_devices();
        update_info();
        log_w(L"NexoMirror pronto. Escolha as opcoes e clique em Iniciar espelhamento.");
        return 0;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp), code = HIWORD(wp);
        if (id == ID_MODE && code == CBN_SELCHANGE) {
            int m = (int)SendDlgItemMessageW(hwnd, ID_MODE, CB_GETCURSEL, 0, 0);
            set_mode_defaults(m);
        }
        if (id == ID_REFRESH && code == BN_CLICKED) refresh_devices();
        if (id == ID_START && code == BN_CLICKED) start_session();
        if (id == ID_STOP && code == BN_CLICKED) {
            if (g_proc) TerminateProcess(g_proc, 0);
            else log_w(L"Nenhuma sessao em andamento.");
        }
        if (id == ID_RESTORE && code == BN_CLICKED) {
            HANDLE t = CreateThread(NULL, 0, restore_thread, NULL, 0, NULL);
            if (t) CloseHandle(t);
        }
        if ((code == BN_CLICKED || code == CBN_SELCHANGE || code == EN_CHANGE)) update_info();
        return 0;
    }
    case WM_APP_LOG: {
        wchar_t *s = (wchar_t *)lp;
        int len = GetWindowTextLengthW(g_log);
        SendMessageW(g_log, EM_SETSEL, len, len);
        SendMessageW(g_log, EM_REPLACESEL, 0, (LPARAM)s);
        SendMessageW(g_log, EM_REPLACESEL, 0, (LPARAM)L"\r\n");
        free(s);
        return 0;
    }
    case WM_APP_DONE:
        EnableWindow(g_start, TRUE);
        return 0;
    case WM_CLOSE:
        if (g_proc) TerminateProcess(g_proc, 0);
        if (g_thread) WaitForSingleObject(g_thread, 15000);
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, LPWSTR cmdline, int show) {
    (void)prev; (void)cmdline;
    WNDCLASSW wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = wndproc;
    wc.hInstance = inst;
    wc.hIcon = LoadIconW(inst, MAKEINTRESOURCEW(RES_ICON_APP));
    wc.hCursor = LoadCursorW(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"NexoMirrorWindow";
    RegisterClassW(&wc);

    if (!prepare_files()) {
        MessageBoxW(NULL, L"Nao foi possivel preparar os arquivos em %LOCALAPPDATA%\\NexoMirror.",
                    L"NexoMirror", MB_ICONERROR);
        return 1;
    }

    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    RECT rc = { 0, 0, 530, 700 };
    AdjustWindowRect(&rc, style, FALSE);
    HWND hwnd = CreateWindowW(L"NexoMirrorWindow", L"NexoMirror", style,
                              CW_USEDEFAULT, CW_USEDEFAULT, rc.right - rc.left, rc.bottom - rc.top,
                              NULL, NULL, inst, NULL);
    if (!hwnd) return 1;
    g_hwnd = hwnd;
    ShowWindow(hwnd, show);
    UpdateWindow(hwnd);

    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(hwnd, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    return (int)msg.wParam;
}
