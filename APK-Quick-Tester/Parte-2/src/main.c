/* =====================================================================
   APK Quick Tester — PARTE 4/5
   main.c — interface Win32 (C puro, mingw-w64)

   PARTE 1: janela "APK Quick Tester", 4 abas, área de arrastar.
   PARTE 2: botão "Iniciar", extração do APK com progresso,
            aba Saves & Aplicativos Salvos persistente.
   PARTE 3: aba Temas (Light, Dark, imagem própria, cor sólida) persistente.
   PARTE 4 (nova): aba Opções & Desempenho
            - detecção automática: processador, RAM, GPU dedicada (DXGI)
            - slider de limite de RAM, prioridade de CPU, aceleração por GPU
            - sem GPU dedicada: opção cinza + mensagem
            - tudo salvo em settings.dat
   ===================================================================== */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define _WIN32_WINNT 0x0601
#define WINVER 0x0601
#define _CRT_SECURE_NO_WARNINGS

#include <windows.h>
#include <windowsx.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <objidl.h>
#include <wincodec.h>
#include <commdlg.h>
#include <dxgi.h>
#include <wininet.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "apk_core.h"
#include "miniz.h"

/* ------------------------------------------------------------------ */
/* IDs dos controles                                                   */
/* ------------------------------------------------------------------ */
#define IDC_LBL_PARTE       100
#define IDC_DROP            101
#define IDC_BTN_INICIAR     102
#define IDC_LBL_STATUS      103
#define IDC_LBL_INFO        104
#define IDC_PROGRESS        105

#define IDC_LBL_APPS_TITLE  200
#define IDC_LIST_APPS       201
#define IDC_LBL_EMPTY       202
#define IDC_BTN_REFRESH     203
#define IDC_BTN_OPEN        204
#define IDC_BTN_REMOVE      205
#define IDC_LBL_SAVES_TITLE 210
#define IDC_LIST_SAVES      211
#define IDC_LBL_SAVES_NOTE  212

#define IDC_LBL_TEMA_TITLE  300
#define IDC_LBL_TEMA_HINT   301
#define IDC_BTN_LIGHT       302
#define IDC_BTN_DARK        303
#define IDC_BTN_IMG         304
#define IDC_BTN_IMGCLEAR    305
#define IDC_LBL_IMGPATH     306
#define IDC_BTN_COLOR       307
#define IDC_LBL_COLORVAL    308
#define IDC_LBL_TEMA_ATUAL  309

#define IDC_LBL_HW_TITLE    401
#define IDC_LBL_HW_CPU      402
#define IDC_LBL_HW_RAM      403
#define IDC_LBL_HW_GPU      404
#define IDC_BTN_HW_RESCAN   405
#define IDC_LBL_RAM_TITLE   406
#define IDC_SLIDER_RAM      407
#define IDC_LBL_RAM_VAL     408
#define IDC_LBL_PRIO_TITLE  409
#define IDC_BTN_PRIO0       410
#define IDC_BTN_PRIO1       411
#define IDC_BTN_PRIO2       412
#define IDC_LBL_GPU_TITLE   413
#define IDC_BTN_GPU         414
#define IDC_LBL_GPU_NOTE    415
#define IDC_LBL_OP_NOTE     416

/* mensagens da thread de extração -> UI */
#define WM_APP_PROGRESS     (WM_APP + 1)
#define WM_APP_EXTRACT_OK   (WM_APP + 2)
#define WM_APP_EXTRACT_FAIL (WM_APP + 3)

/* mensagem refletida pelo ListView para o owner-draw do cabeçalho */
#define OCM_DRAWITEM (WM_DRAWITEM + 0x2000)

/* mensagens da thread de EXECUÇÃO do APK -> UI (Parte 5) */
#define WM_APP_RUN_LOG  (WM_APP + 4)   /* lp = wchar_t* (heap; UI libera)  */
#define WM_APP_RUN_OK   (WM_APP + 5)   /* wp = 1: app rodando; 0: instalado */
#define WM_APP_RUN_FAIL (WM_APP + 6)   /* wp = 1: mostrar ajuda p/ instalar */

typedef struct {
    char apk[APK_PATH_LEN];
    char name[APK_NAME_LEN];
} ExtractJob;

/* ------------------------------------------------------------------ */
/* TEMAS                                                               */
/* ------------------------------------------------------------------ */
enum { THEME_LIGHT = 0, THEME_DARK = 1, THEME_IMAGE = 2, THEME_COLOR = 3 };

typedef struct {
    COLORREF bg, panel, text, subtext, accent, border;
    COLORREF btnFace, btnText, btnDisFace, btnDisText;
    COLORREF go, goText;
    int      isDark;
} ThemeColors;

static HWND  g_hwnd, g_tab, g_drop, g_btnIniciar, g_lblStatus, g_lblInfo, g_prog;
static HWND  g_lblAppsTitle, g_listApps, g_lblEmpty, g_btnRefresh, g_btnOpen, g_btnRemove;
static HWND  g_lblSavesTitle, g_listSaves, g_lblSavesNote;
static HWND  g_lblTemaTitle, g_lblTemaHint;
static HWND  g_btnLight, g_btnDark, g_btnImg, g_btnImgClear, g_lblImgPath;
static HWND  g_btnColor, g_lblColorVal, g_lblTemaAtual;
static HWND  g_lblHwTitle, g_lblHwCpu, g_lblHwRam, g_lblHwGpu, g_btnRescan;
static HWND  g_lblRamTitle, g_sliderRam, g_lblRamVal;
static HWND  g_lblPrioTitle;
static HWND  g_btnPrio0, g_btnPrio1, g_btnPrio2;
static HWND  g_lblGpuTitle, g_btnGpu, g_lblGpuNote, g_lblOpNote;
static HWND  g_lblParte;
static HFONT g_font, g_fontSmall, g_fontH, g_fontBtn, g_fontDrop, g_fontDrop2, g_fontTabSel;
static HBRUSH g_bgBrush, g_panelBrush;

static UINT  g_dpi = 96;
static int   DPI(int v) { return v * (int)g_dpi / 96; }
static HFONT MakeFont(int h, int weight, BOOL italic)
{
    return CreateFontW(-DPI(h), 0, 0, 0, weight, italic, FALSE, FALSE,
                       DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                       CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
}

/* estado do tema */
static int      g_themeId = THEME_LIGHT;
static COLORREF g_customColor = RGB(240, 242, 247);
static char     g_imagePath[APK_PATH_LEN] = { 0 };
static HBITMAP  g_bgBmp   = NULL;
static HDC      g_bgMemDC = NULL;
static int      g_bgW = 0, g_bgH = 0;
static ThemeColors g_c;

/* estado geral (Partes 1/2) */
static char    g_dataDir[APK_PATH_LEN], g_appsDir[APK_PATH_LEN], g_savesDir[APK_PATH_LEN], g_datPath[APK_PATH_LEN];
static char    g_settingsPath[APK_PATH_LEN] = { 0 };
static char    g_logPath[APK_PATH_LEN] = { 0 };
static SavedApp g_apps[APK_MAX_APPS];
static int      g_count = 0;
static volatile LONG g_busy = 0;
static int           g_lastPct = -1;
static char     g_lastFolder[APK_NAME_LEN] = { 0 };
static char     g_lastName[APK_NAME_LEN]   = { 0 };
static int      g_dropLoaded = 0;

/* hardware detectado (Parte 4) */
static char     g_hwCpuName[160] = { 0 };
static DWORD    g_hwThreads = 0;
static uint64_t g_hwRamBytes = 0;
static BOOL     g_hwGpuDedicated = FALSE;
static char     g_hwGpuName[160] = { 0 };
static unsigned g_hwGpuMemMB = 0;
static char     g_hwIgpuName[160] = { 0 };

/* opções de desempenho (Parte 4, persistidas) */
static int      g_ramPct  = 60;   /* % da RAM que o programa pode usar (10..100) */
static int      g_prioSel = 1;    /* 0=baixa 1=normal 2=alta                     */
static BOOL     g_gpuOn   = FALSE;/* aceleração por GPU (se houver dedicada)     */

/* execução do APK (Parte 5) */
static volatile LONG g_running = 0;
static char     g_runPkg[APK_NAME_LEN] = { 0 };   /* pacote do APK executado */
static char     g_runEnv[128]          = { 0 };   /* ambiente usado (runtime/emulador) */
static char     g_lastFailReason[2048] = { 0 };   /* motivo real da última falha   */

/* declarações antecipadas */
static void LogFW(const wchar_t *fmt, ...);
static const char *avdHomeStr(void);

static void SetFailReason(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    _vsnprintf(g_lastFailReason, sizeof(g_lastFailReason) - 1, fmt, ap);
    va_end(ap);
    g_lastFailReason[sizeof(g_lastFailReason) - 1] = 0;
    LogFW(L"Motivo da falha: %hs", g_lastFailReason);
}

/* runtime Android gerenciado (Parte 5 v2): baixado e configurado
   automaticamente pelo programa, sem nenhum passo manual            */
static char     g_rtRoot[APK_PATH_LEN]   = { 0 };  /* dataDir/runtime     */
static char     g_rtAdb[APK_PATH_LEN]    = { 0 };  /* ...\platform-tools\adb.exe */
static char     g_rtEmu[APK_PATH_LEN]    = { 0 };  /* ...\emulator\...\emulator.exe */
static char     g_rtScr[APK_PATH_LEN]    = { 0 };  /* ...\scrcpy\scrcpy.exe */
static char     g_rtImgDir[APK_PATH_LEN] = { 0 };  /* ...\system-images\android-31\google_apis\x86_64 */

static const wchar_t *g_tabNames[4] = {
    L"Carregar APK", L"Saves & Aplicativos Salvos", L"Temas", L"Opções & Desempenho"
};

/* ------------------------------------------------------------------ */
/* helpers básicos                                                     */
/* ------------------------------------------------------------------ */
/* registro de eventos em %LOCALAPPDATA%\APKQuickTester\log.txt
   (para diagnóstico remoto: tudo que o programa faz fica registrado)  */
static void LogFW(const wchar_t *fmt, ...)
{
    wchar_t buf[1200];
    va_list ap;
    va_start(ap, fmt);
    _vsnwprintf(buf, 1199, fmt, ap);
    va_end(ap);
    buf[1199] = 0;

    if (g_logPath[0]) {
        FILE *f = apk_fopen_utf8(g_logPath, "a");
        if (f) {
            time_t now = time(NULL);
            char ts[40];
            strftime(ts, sizeof(ts), "%d/%m/%Y %H:%M:%S", localtime(&now));
            char *u8 = apk_wide_to_utf8(buf);
            fprintf(f, "[%s] %s\n", ts, u8 ? u8 : "?");
            free(u8);
            fclose(f);
        }
    }
#ifdef APKQT_DIAG
    fwprintf(stdout, L"%s\n", buf);
    fflush(stdout);
#endif
}

/* versão do Windows (para diagnóstico) */
static void LogWindowsVersion(void)
{
    HKEY k;
    wchar_t disp[96] = { 0 }, build[96] = { 0 };
    DWORD sz, type;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE,
                      L"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion",
                      0, KEY_READ, &k) == ERROR_SUCCESS) {
        sz = sizeof(disp);
        RegQueryValueExW(k, L"DisplayVersion", NULL, &type, (LPBYTE)disp, &sz);
        sz = sizeof(build);
        RegQueryValueExW(k, L"CurrentBuildNumber", NULL, &type, (LPBYTE)build, &sz);
        RegCloseKey(k);
    }
    LogFW(L"Windows: build %s (%s)", build[0] ? build : L"?", disp[0] ? disp : L"?");
}

static COLORREF ShiftColor(COLORREF c, int delta)
{
    int r = GetRValue(c) + delta, g = GetGValue(c) + delta, b = GetBValue(c) + delta;
    if (r < 0) r = 0; if (r > 255) r = 255;
    if (g < 0) g = 0; if (g > 255) g = 255;
    if (b < 0) b = 0; if (b > 255) b = 255;
    return RGB(r, g, b);
}

static void SetUtf8Text(HWND h, const char *utf8)
{
    wchar_t *w = apk_utf8_to_wide(utf8);
    if (w) { SetWindowTextW(h, w); free(w); }
}

static HWND MkStatic(HWND parent, int id, const wchar_t *text, HFONT f)
{
    HWND h = CreateWindowW(L"Static", text, WS_CHILD | WS_VISIBLE,
                           0, 0, 10, 10, parent, (HMENU)(INT_PTR)id, NULL, NULL);
    SendMessageW(h, WM_SETFONT, (WPARAM)f, TRUE);
    return h;
}

static HWND MkButton(HWND parent, int id, const wchar_t *text, HFONT f)
{
    HWND h = CreateWindowW(L"Button", text,
                           WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_OWNERDRAW,
                           0, 0, 10, 10, parent, (HMENU)(INT_PTR)id, NULL, NULL);
    SendMessageW(h, WM_SETFONT, (WPARAM)f, TRUE);
    return h;
}

static void MoveCtrl(HWND h, int x, int y, int w, int ht)
{
    SetWindowPos(h, NULL, DPI(x), DPI(y), DPI(w), DPI(ht),
                 SWP_NOZORDER | SWP_NOACTIVATE);
}

static void SetTextF(HWND h, const wchar_t *fmt, ...)
{
    wchar_t buf[1400];
    va_list ap;
    va_start(ap, fmt);
    vswprintf(buf, 1399, fmt, ap);
    va_end(ap);
    buf[1399] = 0;
    SetWindowTextW(h, buf);
}

/* ------------------------------------------------------------------ */
/* cores do tema                                                       */
/* ------------------------------------------------------------------ */
static void ComputeThemeColors(int id)
{
    memset(&g_c, 0, sizeof(g_c));
    if (id == THEME_DARK) {
        g_c.bg = RGB(31, 32, 38);
        g_c.panel = RGB(43, 45, 53);
        g_c.text = RGB(230, 232, 238);
        g_c.subtext = RGB(158, 162, 174);
        g_c.accent = RGB(99, 163, 255);
        g_c.border = RGB(74, 77, 89);
        g_c.btnFace = RGB(59, 61, 71);
        g_c.btnText = RGB(230, 232, 238);
        g_c.btnDisFace = RGB(48, 50, 58);
        g_c.btnDisText = RGB(122, 125, 136);
        g_c.go = RGB(64, 158, 72);
        g_c.goText = RGB(255, 255, 255);
        g_c.isDark = 1;
    } else if (id == THEME_COLOR) {
        int lum = (GetRValue(g_customColor) * 299 + GetGValue(g_customColor) * 587
                   + GetBValue(g_customColor) * 114) / 1000;
        g_c.isDark = lum < 140;
        g_c.bg = g_customColor;
        g_c.panel = g_customColor;
        if (g_c.isDark) {
            g_c.text = RGB(232, 234, 240);
            g_c.subtext = RGB(170, 174, 185);
            g_c.border = ShiftColor(g_customColor, 45);
            g_c.btnFace = ShiftColor(g_customColor, 25);
            g_c.btnText = RGB(232, 234, 240);
            g_c.btnDisFace = ShiftColor(g_customColor, 12);
            g_c.btnDisText = RGB(130, 133, 144);
            g_c.accent = RGB(99, 163, 255);
        } else {
            g_c.text = RGB(38, 41, 48);
            g_c.subtext = RGB(95, 99, 110);
            g_c.border = ShiftColor(g_customColor, -45);
            g_c.btnFace = ShiftColor(g_customColor, -18);
            g_c.btnText = RGB(38, 41, 48);
            g_c.btnDisFace = ShiftColor(g_customColor, 35);
            g_c.btnDisText = RGB(150, 153, 162);
            g_c.accent = RGB(37, 99, 235);
        }
        g_c.go = RGB(64, 158, 72);
        g_c.goText = RGB(255, 255, 255);
    } else {                       /* LIGHT e IMAGE */
        g_c.bg = RGB(243, 244, 247);
        g_c.panel = RGB(255, 255, 255);
        g_c.text = RGB(38, 41, 48);
        g_c.subtext = RGB(112, 115, 126);
        g_c.accent = RGB(59, 130, 246);
        g_c.border = RGB(203, 207, 216);
        g_c.btnFace = RGB(255, 255, 255);
        g_c.btnText = RGB(38, 41, 48);
        g_c.btnDisFace = RGB(232, 234, 238);
        g_c.btnDisText = RGB(160, 163, 172);
        g_c.go = RGB(72, 160, 80);
        g_c.goText = RGB(255, 255, 255);
        g_c.isDark = 0;
    }
}

static void BuildThemeBrushes(void)
{
    if (g_bgBrush) DeleteObject(g_bgBrush);
    if (g_panelBrush) DeleteObject(g_panelBrush);
    g_bgBrush = CreateSolidBrush(g_c.bg);
    g_panelBrush = CreateSolidBrush(g_c.panel);
    if (g_tab) SetClassLongPtrW(g_tab, GCLP_HBRBACKGROUND, (LONG_PTR)(INT_PTR)g_panelBrush);
}

/* ------------------------------------------------------------------ */
/* imagem de fundo (WIC: bmp/jpg/png/gif)                              */
/* ------------------------------------------------------------------ */
static void DestroyBackgroundImage(void)
{
    if (g_bgMemDC) { DeleteDC(g_bgMemDC); g_bgMemDC = NULL; }
    if (g_bgBmp) { DeleteObject(g_bgBmp); g_bgBmp = NULL; }
    g_bgW = g_bgH = 0;
}

static BOOL LoadBackgroundImageFromPath(void)
{
    DestroyBackgroundImage();
    if (!g_imagePath[0]) return FALSE;

    wchar_t *wpath = apk_utf8_to_wide(g_imagePath);
    if (!wpath) return FALSE;

    BOOL ok = FALSE;
    IWICImagingFactory *fac = NULL;
    IWICBitmapDecoder *dec = NULL;
    IWICBitmapFrameDecode *frame = NULL;
    IWICFormatConverter *conv = NULL;
    HBITMAP bmp = NULL;
    BYTE *bits = NULL;

    HRESULT hr = CoCreateInstance(&CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER,
                                  &IID_IWICImagingFactory, (void **)&fac);
    if (SUCCEEDED(hr))
        hr = fac->lpVtbl->CreateDecoderFromFilename(fac, wpath, NULL, GENERIC_READ,
                                                    WICDecodeMetadataCacheOnDemand, &dec);
    if (SUCCEEDED(hr))
        hr = dec->lpVtbl->GetFrame(dec, 0, &frame);
    if (SUCCEEDED(hr))
        hr = fac->lpVtbl->CreateFormatConverter(fac, &conv);
    if (SUCCEEDED(hr))
        hr = conv->lpVtbl->Initialize(conv, (IWICBitmapSource *)frame,
                                      &GUID_WICPixelFormat32bppBGRA,
                                      WICBitmapDitherTypeNone, NULL, 0.0,
                                      WICBitmapPaletteTypeCustom);
    if (SUCCEEDED(hr))
        hr = conv->lpVtbl->GetSize(conv, (UINT *)&g_bgW, (UINT *)&g_bgH);
    if (SUCCEEDED(hr) && g_bgW > 0 && g_bgH > 0 && g_bgW <= 10000 && g_bgH <= 10000) {
        BITMAPINFO bmi;
        memset(&bmi, 0, sizeof(bmi));
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = g_bgW;
        bmi.bmiHeader.biHeight = -g_bgH;
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        bmp = CreateDIBSection(NULL, &bmi, DIB_RGB_COLORS, (void **)&bits, NULL, 0);
        if (bmp && bits) {
            DWORD stride = (DWORD)((g_bgW * 4 + 3) & ~3);
            WICRect rc;
            rc.X = 0; rc.Y = 0; rc.Width = (INT)g_bgW; rc.Height = (INT)g_bgH;
            hr = conv->lpVtbl->CopyPixels(conv, &rc, stride,
                                          (UINT)stride * (UINT)g_bgH, bits);
            if (SUCCEEDED(hr)) {
                DWORD total = (DWORD)g_bgW * (DWORD)g_bgH;
                DWORD i;
                for (i = 0; i < total; i++) {
                    BYTE *px = bits + i * 4;
                    UINT a = px[3];
                    if (a < 255) {
                        px[0] = (BYTE)((px[0] * a + 255 * (255 - a)) / 255);
                        px[1] = (BYTE)((px[1] * a + 255 * (255 - a)) / 255);
                        px[2] = (BYTE)((px[2] * a + 255 * (255 - a)) / 255);
                        px[3] = 255;
                    }
                }
                HDC mdc = CreateCompatibleDC(NULL);
                if (mdc) {
                    HGDIOBJ old = SelectObject(mdc, bmp);
                    if (old) {
                        g_bgMemDC = mdc;
                        g_bgBmp = bmp;
                        ok = TRUE;
                    } else {
                        DeleteDC(mdc);
                    }
                }
            }
        }
    }

    if (conv) conv->lpVtbl->Release(conv);
    if (frame) frame->lpVtbl->Release(frame);
    if (dec) dec->lpVtbl->Release(dec);
    if (fac) fac->lpVtbl->Release(fac);
    if (!ok && bmp) DeleteObject(bmp);
    free(wpath);
    return ok;
}

static void PaintImagePortion(HDC dst, int dx, int dy, int dw, int dh,
                              int wx, int wy, int ww, int wh)
{
    if (!g_bgMemDC || !g_bgBmp || ww <= 0 || wh <= 0 || dw <= 0 || dh <= 0) return;
    int sx = (int)((long long)wx * g_bgW / ww);
    int sy = (int)((long long)wy * g_bgH / wh);
    int sw = (int)((long long)(wx + dw) * g_bgW / ww) - sx;
    int sh = (int)((long long)(wy + dh) * g_bgH / wh) - sy;
    if (sw < 1) sw = 1;
    if (sh < 1) sh = 1;
    StretchBlt(dst, dx, dy, dw, dh, g_bgMemDC, sx, sy, sw, sh, SRCCOPY);
}

/* ------------------------------------------------------------------ */
/* settings.dat                                                        */
/* ------------------------------------------------------------------ */
static void SaveSettings(void)
{
    if (!g_settingsPath[0]) return;
    FILE *f = apk_fopen_utf8(g_settingsPath, "wb");
    if (!f) return;
    fprintf(f, "theme=%d\n", g_themeId);
    fprintf(f, "image=%s\n", g_imagePath);
    fprintf(f, "color=%02X%02X%02X\n",
            (unsigned)GetRValue(g_customColor),
            (unsigned)GetGValue(g_customColor),
            (unsigned)GetBValue(g_customColor));
    fprintf(f, "ram=%d\n", g_ramPct);
    fprintf(f, "prio=%d\n", g_prioSel);
    fprintf(f, "gpu=%d\n", g_gpuOn ? 1 : 0);
    fclose(f);
}

static void LoadSettings(void)
{
    FILE *f = apk_fopen_utf8(g_settingsPath, "rb");
    if (!f) return;
    char line[APK_PATH_LEN + 64];
    while (fgets(line, sizeof(line), f)) {
        size_t L = strlen(line);
        while (L > 0 && (line[L-1] == '\n' || line[L-1] == '\r')) line[--L] = 0;
        unsigned r, g, b;
        int t;
        if (sscanf(line, "theme=%d", &t) == 1) {
            if (t >= THEME_LIGHT && t <= THEME_COLOR) g_themeId = t;
        } else if (sscanf(line, "color=%2x%2x%2x", &r, &g, &b) == 3) {
            g_customColor = RGB((int)r, (int)g, (int)b);
        } else if (strncmp(line, "image=", 6) == 0) {
            snprintf(g_imagePath, sizeof(g_imagePath), "%s", line + 6);
        } else if (sscanf(line, "ram=%d", &t) == 1) {
            if (t < 10) t = 10;
            if (t > 100) t = 100;
            g_ramPct = t;
        } else if (sscanf(line, "prio=%d", &t) == 1) {
            if (t >= 0 && t <= 2) g_prioSel = t;
        } else if (sscanf(line, "gpu=%d", &t) == 1) {
            g_gpuOn = t != 0;
        }
    }
    fclose(f);
}

/* ------------------------------------------------------------------ */
/* pastas de dados                                                     */
/* ------------------------------------------------------------------ */
static void BuildPaths(void)
{
    char base[APK_PATH_LEN] = { 0 };
    wchar_t wlocal[512] = { 0 };

    if (GetEnvironmentVariableW(L"LOCALAPPDATA", wlocal, 512) && wlocal[0]) {
        char *u8 = apk_wide_to_utf8(wlocal);
        if (u8) { snprintf(base, sizeof(base), "%s", u8); free(u8); }
    }
    if (!base[0]) {
        PWSTR p = NULL;
        if (SUCCEEDED(SHGetKnownFolderPath(&FOLDERID_LocalAppData, 0, NULL, &p))) {
            char *u8 = apk_wide_to_utf8(p);
            if (u8) { snprintf(base, sizeof(base), "%s", u8); free(u8); }
            CoTaskMemFree(p);
        }
    }
    if (!base[0]) {
        wchar_t wexe[MAX_PATH];
        GetModuleFileNameW(NULL, wexe, MAX_PATH);
        char *u8 = apk_wide_to_utf8(wexe);
        if (u8) {
            char *slash = NULL, *q;
            for (q = u8; *q; q++) if (*q == '/' || *q == '\\') slash = q;
            if (slash) *slash = 0;
            snprintf(base, sizeof(base), "%s", u8);
            free(u8);
        }
    }

    snprintf(g_dataDir,      sizeof(g_dataDir),      "%s/APKQuickTester", base);
    snprintf(g_appsDir,      sizeof(g_appsDir),      "%s/apps",  g_dataDir);
    snprintf(g_savesDir,     sizeof(g_savesDir),     "%s/saves", g_dataDir);
    snprintf(g_datPath,      sizeof(g_datPath),      "%s/apps.dat", g_dataDir);
    snprintf(g_settingsPath, sizeof(g_settingsPath), "%s/settings.dat", g_dataDir);
    snprintf(g_logPath,      sizeof(g_logPath),      "%s/log.txt", g_dataDir);
    apk_mkdirs(g_appsDir);
    apk_mkdirs(g_savesDir);
}

/* ------------------------------------------------------------------ */
/* hardware: CPU / RAM / GPU (dedicada?)                               */
/* ------------------------------------------------------------------ */
static void FormatGB(uint64_t bytes, char *out, size_t sz)   /* "16,0" */
{
    double gb = bytes / (1024.0 * 1024.0 * 1024.0);
    snprintf(out, sz, "%.1f", gb);
    {
        char *p = strchr(out, '.');
        if (p) *p = ',';
    }
}

/* IID próprio (não depende do uuid lib para DXGI em modo C) */
static const IID APK_IID_IDXGIFactory1 =
    { 0x770aae78, 0x3265, 0x4dcb, { 0xB9, 0x44, 0xF6, 0x1C, 0xF5, 0xC5, 0xD6, 0xAF } };

static BOOL NameIsIntegratedGpu(const char *name)
{
    return strstr(name, "UHD") != NULL || strstr(name, "Iris") != NULL ||
           strstr(name, "HD Graphics") != NULL;
}

static void DetectHardware(void)
{
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    g_hwThreads = si.dwNumberOfProcessors;

    MEMORYSTATUSEX ms;
    memset(&ms, 0, sizeof(ms));
    ms.dwLength = sizeof(ms);
    if (GlobalMemoryStatusEx(&ms))
        g_hwRamBytes = ms.ullTotalPhys;

    /* nome do processador (registro do Windows) */
    g_hwCpuName[0] = 0;
    {
        HKEY k;
        if (RegOpenKeyExW(HKEY_LOCAL_MACHINE,
                          L"HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0",
                          0, KEY_READ, &k) == ERROR_SUCCESS) {
            wchar_t wn[160];
            DWORD sz = sizeof(wn), type = 0;
            if (RegQueryValueExW(k, L"ProcessorNameString", NULL, &type,
                                 (LPBYTE)wn, &sz) == ERROR_SUCCESS && type == REG_SZ) {
                char *u8 = apk_wide_to_utf8(wn);
                if (u8) { snprintf(g_hwCpuName, sizeof(g_hwCpuName), "%s", u8); free(u8); }
            }
            RegCloseKey(k);
        }
    }
    if (!g_hwCpuName[0])
        snprintf(g_hwCpuName, sizeof(g_hwCpuName), "Processador (%u threads)",
                 (unsigned)g_hwThreads);

    /* GPU: dedicada = memória própria >= 512 MB */
    g_hwGpuDedicated = FALSE;
    g_hwGpuName[0] = 0;
    g_hwGpuMemMB = 0;
    g_hwIgpuName[0] = 0;
    {
        IDXGIFactory1 *fac = NULL;
        HRESULT hr = CreateDXGIFactory1(&APK_IID_IDXGIFactory1, (void **)&fac);
        if (SUCCEEDED(hr) && fac) {
            SIZE_T bestDed = 0, bestIsh = 0;
            UINT i;
            for (i = 0; i < 16; i++) {
                IDXGIAdapter1 *ad = NULL;
                if (fac->lpVtbl->EnumAdapters1(fac, i, &ad) != S_OK) break;
                DXGI_ADAPTER_DESC1 d;
                if (SUCCEEDED(ad->lpVtbl->GetDesc1(ad, &d))) {
                    if (!(d.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) &&
                        !wcsstr(d.Description, L"Basic")) {
                        char *u8 = apk_wide_to_utf8(d.Description);
                        BOOL intelInteg = u8 && NameIsIntegratedGpu(u8);
                        if (!intelInteg &&
                            d.DedicatedVideoMemory >= 512ULL * 1024 * 1024 &&
                            d.DedicatedVideoMemory > bestDed) {
                            bestDed = d.DedicatedVideoMemory;
                            if (u8) {
                                snprintf(g_hwGpuName, sizeof(g_hwGpuName), "%s", u8);
                                g_hwGpuMemMB = (unsigned)(bestDed / (1024 * 1024));
                                g_hwGpuDedicated = TRUE;
                            }
                        } else if (!g_hwGpuDedicated && d.DedicatedVideoMemory > bestIsh) {
                            bestIsh = d.DedicatedVideoMemory;
                            if (u8)
                                snprintf(g_hwIgpuName, sizeof(g_hwIgpuName), "%s", u8);
                        }
                    }
                }
                ad->lpVtbl->Release(ad);
            }
            fac->lpVtbl->Release(fac);
        }
    }
}

static void RefreshHwLabels(void)
{
    char b[420], gb[32];

    snprintf(b, sizeof(b), "Processador: %s (%u threads)",
             g_hwCpuName, (unsigned)g_hwThreads);
    SetUtf8Text(g_lblHwCpu, b);

    FormatGB(g_hwRamBytes, gb, sizeof(gb));
    snprintf(b, sizeof(b), "Memória RAM: %s GB", gb);
    SetUtf8Text(g_lblHwRam, b);

    if (g_hwGpuDedicated) {
        snprintf(b, sizeof(b), "Placa de vídeo: %s — dedicada (%u MB)",
                 g_hwGpuName, g_hwGpuMemMB);
        SetUtf8Text(g_lblHwGpu, b);
    } else if (g_hwIgpuName[0]) {
        snprintf(b, sizeof(b), "Placa de vídeo: %s (integrada)", g_hwIgpuName);
        SetUtf8Text(g_lblHwGpu, b);
    } else {
        SetUtf8Text(g_lblHwGpu, "Placa de vídeo: não detectada (adaptador básico)");
    }
}

static void RefreshRamLabel(void)
{
    char total[32], use[32];
    FormatGB(g_hwRamBytes, total, sizeof(total));
    FormatGB(g_hwRamBytes * (uint64_t)g_ramPct / 100, use, sizeof(use));
    {
        wchar_t w[220];
        _snwprintf(w, 219,
            L"Usar até %d%% da RAM (%hs GB, de um total de %hs GB)",
            g_ramPct, use, total);
        w[219] = 0;
        SetWindowTextW(g_lblRamVal, w);
    }
}

static void RefreshPrioButtons(void)
{
    InvalidateRect(g_btnPrio0, NULL, TRUE);
    InvalidateRect(g_btnPrio1, NULL, TRUE);
    InvalidateRect(g_btnPrio2, NULL, TRUE);
}

static void RefreshGpuButton(void)
{
    EnableWindow(g_btnGpu, g_hwGpuDedicated);
    if (g_hwGpuDedicated) {
        SetWindowTextW(g_btnGpu,
            g_gpuOn ? L"\xD83C\xDFAE  Aceleração por GPU: Ativada"
                    : L"\xD83C\xDFAE  Aceleração por GPU: Desativada");
        SetWindowTextW(g_lblGpuNote,
            g_gpuOn ? L"A GPU dedicada detectada será usada na execução dos aplicativos."
                    : L"A GPU dedicada pode ser ativada para acelerar a execução.");
    } else {
        SetWindowTextW(g_btnGpu, L"\xD83C\xDFAE  Aceleração por GPU: Indisponível");
        /* mensagem exigida quando NÃO há GPU dedicada */
        SetWindowTextW(g_lblGpuNote,
                       L"O dispositivo atual não possui uma GPU dedicada");
    }
    InvalidateRect(g_btnGpu, NULL, TRUE);
    InvalidateRect(g_lblGpuNote, NULL, TRUE);
}

/* ------------------------------------------------------------------ */
/* ABA 2: listas                                                       */
/* ------------------------------------------------------------------ */
static void AddAppRow(int idx)
{
    const SavedApp *a = &g_apps[idx];

    wchar_t *wn = apk_utf8_to_wide(a->name);
    if (!wn) return;
    LVITEMW it;
    memset(&it, 0, sizeof(it));
    it.mask = LVIF_TEXT;
    it.iItem = ListView_GetItemCount(g_listApps);
    it.pszText = wn;
    int row = ListView_InsertItem(g_listApps, &it);
    free(wn);
    if (row < 0) return;

    char sb[80];
    apk_format_size(a->apk_size, sb, sizeof(sb));
    wchar_t *ws = apk_utf8_to_wide(sb);
    if (ws) { ListView_SetItemText(g_listApps, row, 1, ws); free(ws); }

    char tb[80];
    apk_format_time(a->extracted_at, tb, sizeof(tb));
    wchar_t *wt = apk_utf8_to_wide(tb);
    if (wt) { ListView_SetItemText(g_listApps, row, 2, wt); free(wt); }

    wchar_t *wp = apk_utf8_to_wide(a->apk_path);
    if (wp) { ListView_SetItemText(g_listApps, row, 3, wp); free(wp); }
}

static void RefreshAppsList(void)
{
    ListView_DeleteAllItems(g_listApps);
    g_count = apk_store_load(g_datPath, g_apps, APK_MAX_APPS);
    int i;
    for (i = 0; i < g_count; i++) AddAppRow(i);
    ShowWindow(g_lblEmpty, g_count == 0 ? SW_SHOW : SW_HIDE);
}

static void RefreshSavesList(void)
{
    SendMessageW(g_listSaves, LB_RESETCONTENT, 0, 0);
    char names[APK_MAX_LISTDIR][APK_NAME_LEN];
    int isdir[APK_MAX_LISTDIR];
    int n = apk_list_dir(g_savesDir, names, isdir, APK_MAX_LISTDIR);
    if (n == 0) {
        SendMessageW(g_listSaves, LB_ADDSTRING, 0,
                     (LPARAM)L"(nenhum save ainda - os saves aparecem quando um aplicativo for executado)");
        return;
    }
    int i;
    for (i = 0; i < n; i++) {
        wchar_t line[APK_NAME_LEN + 16];
        wchar_t *wn = apk_utf8_to_wide(names[i]);
        if (!wn) continue;
        _snwprintf(line, APK_NAME_LEN + 15, isdir[i] ? L"[pasta] %s" : L"%s", wn);
        line[APK_NAME_LEN + 15] = 0;
        SendMessageW(g_listSaves, LB_ADDSTRING, 0, (LPARAM)line);
        free(wn);
    }
}

/* ------------------------------------------------------------------ */
/* extração (thread de fundo)                                          */
/* ------------------------------------------------------------------ */
static void ThreadProgress(uint64_t done, uint64_t total, void *user)
{
    (void)user;
    int pct = total ? (int)(done * 100 / total) : 0;
    if (pct > 100) pct = 100;
    if (pct != g_lastPct) {
        g_lastPct = pct;
        PostMessageW(g_hwnd, WM_APP_PROGRESS, (WPARAM)pct, 0);
    }
}

static DWORD WINAPI ExtractThread(LPVOID p)
{
    /* prioridade de CPU escolhida nas opções de desempenho */
    SetThreadPriority(GetCurrentThread(),
                      g_prioSel == 0 ? THREAD_PRIORITY_BELOW_NORMAL :
                      g_prioSel == 2 ? THREAD_PRIORITY_ABOVE_NORMAL :
                                       THREAD_PRIORITY_NORMAL);
    ExtractJob *j = (ExtractJob *)p;
    char folder[APK_NAME_LEN + 32], apkCopy[APK_PATH_LEN];
    uint64_t extracted = 0, apkSize = 0;

    apk_file_size(j->apk, &apkSize);
    int rc = apk_extract(j->apk, g_appsDir, j->name,
                         folder, sizeof(folder), apkCopy, sizeof(apkCopy),
                         &extracted, ThreadProgress, NULL);
    if (rc == APK_OK) {
        SavedApp *a = (SavedApp *)malloc(sizeof(SavedApp));
        if (a) {
            memset(a, 0, sizeof(*a));
            snprintf(a->name,     sizeof(a->name),     "%s", j->name);
            snprintf(a->folder,   sizeof(a->folder),   "%s", folder);
            snprintf(a->apk_path, sizeof(a->apk_path), "%s", apkCopy);
            a->apk_size        = apkSize;
            a->extracted_bytes = extracted;
            a->extracted_at    = (int64_t)time(NULL);
            apk_store_add(g_datPath, a);
            PostMessageW(g_hwnd, WM_APP_EXTRACT_OK, 0, (LPARAM)a);
        } else {
            PostMessageW(g_hwnd, WM_APP_EXTRACT_FAIL, (WPARAM)APK_ERR_IO, 0);
        }
    } else {
        PostMessageW(g_hwnd, WM_APP_EXTRACT_FAIL, (WPARAM)rc, 0);
    }
    free(j);
    return 0;
}

/* ------------------------------------------------------------------ */
/* drag & drop                                                         */
/* ------------------------------------------------------------------ */
static int ExtIsApk(const char *s)
{
    const char *dot = NULL, *p;
    for (p = s; *p; p++)
        if (*p == '.') dot = p;
    if (!dot) return 0;
    return _stricmp(dot, ".apk") == 0;
}

static void BaseFileName(const char *path, char *out, size_t sz)
{
    const char *fn = path + strlen(path);
    while (fn > path && fn[-1] != '/' && fn[-1] != '\\') fn--;
    size_t L = strlen(fn);
    const char *dot = NULL, *p;
    for (p = fn; *p; p++) if (*p == '.') dot = p;
    if (dot && dot > fn) L = (size_t)(dot - fn);
    if (L >= sz) L = sz - 1;
    memcpy(out, fn, L);
    out[L] = 0;
}

static void HandleDrop(HDROP hd)
{
    UINT n = DragQueryFileW(hd, 0xFFFFFFFF, NULL, 0);
    UINT i;
    for (i = 0; i < n; i++) {
        wchar_t wpath[1024];
        if (!DragQueryFileW(hd, i, wpath, 1024)) continue;
        char *u8 = apk_wide_to_utf8(wpath);
        if (!u8) continue;

        if (!ExtIsApk(u8)) {
            wchar_t msg[1300];
            _snwprintf(msg, 1299, L"Arquivo solto, mas não é um .APK:\n%s", wpath);
            msg[1299] = 0;
            MessageBoxW(g_hwnd, msg, L"APK Quick Tester", MB_ICONWARNING | MB_OK);
            SetTextF(g_lblStatus, L"Arquivo solto, mas não é um .APK. Solte um arquivo .apk válido.");
            SetTextF(g_lblInfo, L"");
            free(u8);
            continue;
        }

        uint64_t sz = 0;
        int rc = apk_validate(u8, &sz);
        if (rc != APK_OK) {
            wchar_t msg[1300];
            if (rc == APK_ERR_NO_MANIFEST)
                _snwprintf(msg, 1299, L"Este arquivo não é um APK válido (é um zip, mas não tem AndroidManifest.xml):\n%s", wpath);
            else
                _snwprintf(msg, 1299, L"Este arquivo não é um APK válido (corrompido ou incompleto):\n%s", wpath);
            msg[1299] = 0;
            MessageBoxW(g_hwnd, msg, L"APK Quick Tester", MB_ICONWARNING | MB_OK);
            SetTextF(g_lblStatus, L"Este arquivo não é um APK válido. Solte um arquivo .apk válido.");
            SetTextF(g_lblInfo, L"");
            free(u8);
            continue;
        }

        if (InterlockedCompareExchange(&g_busy, 1, 0) != 0) {
            MessageBoxW(g_hwnd,
                        L"Aguarde: já existe uma extração em andamento.",
                        L"APK Quick Tester", MB_ICONINFORMATION | MB_OK);
            free(u8);
            continue;
        }

        char disp[APK_NAME_LEN], folderBase[APK_NAME_LEN];
        BaseFileName(u8, disp, sizeof(disp));
        apk_sanitize_name(disp, folderBase, sizeof(folderBase));

        char szs[80];
        apk_format_size(sz, szs, sizeof(szs));
        {
            wchar_t *wn  = apk_utf8_to_wide(disp);
            wchar_t *wst = apk_utf8_to_wide(szs);
            SetTextF(g_lblInfo, L"Arquivo detectado: %s  (%s)", wn ? wn : L"?", wst ? wst : L"?");
            free(wn);
            free(wst);
        }
        SetTextF(g_lblStatus, L"Extraindo APK... aguarde.");
        SendMessageW(g_prog, PBM_SETRANGE, 0, MAKELPARAM(0, 100));
        SendMessageW(g_prog, PBM_SETPOS, 0, 0);
        ShowWindow(g_prog, SW_SHOW);
        EnableWindow(g_btnIniciar, FALSE);

        ExtractJob *job = (ExtractJob *)malloc(sizeof(ExtractJob));
        if (!job) { g_busy = 0; free(u8); continue; }
        memset(job, 0, sizeof(*job));
        snprintf(job->apk,  sizeof(job->apk),  "%s", u8);
        snprintf(job->name, sizeof(job->name), "%s", folderBase);
        free(u8);

        g_lastPct = -1;
        HANDLE th = CreateThread(NULL, 0, ExtractThread, job, 0, NULL);
        if (th) CloseHandle(th);
        else { free(job); g_busy = 0; ShowWindow(g_prog, SW_HIDE); }
    }
    DragFinish(hd);
}

/* ------------------------------------------------------------------ */
/* área de arrastar                                                    */
/* ------------------------------------------------------------------ */
static LRESULT CALLBACK DropAreaProc(HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT rc;
        GetClientRect(h, &rc);
        FillRect(dc, &rc, g_panelBrush);
        SetBkMode(dc, TRANSPARENT);

        RECT rb = rc;
        InflateRect(&rb, -DPI(9), -DPI(9));
        HPEN pen = CreatePen(PS_DASH, 1, g_dropLoaded ? g_c.go : g_c.border);
        HPEN oldPen = (HPEN)SelectObject(dc, pen);
        HBRUSH oldBr = (HBRUSH)SelectObject(dc, GetStockObject(NULL_BRUSH));
        Rectangle(dc, rb.left, rb.top, rb.right, rb.bottom);
        SelectObject(dc, oldPen);
        SelectObject(dc, oldBr);
        DeleteObject(pen);

        int cy = (rc.bottom - rc.top) / 2;
        int cx = (rc.right - rc.left) / 2;
        SetTextAlign(dc, TA_CENTER);
        HFONT of = (HFONT)SelectObject(dc, g_fontDrop);
        SetTextColor(dc, g_c.text);
        {
            const wchar_t *s1 = L"Arraste o seu arquivo APK para aqui";
            TextOutW(dc, cx, cy - DPI(46), s1, (int)lstrlenW(s1));
        }
        SelectObject(dc, g_fontDrop2);
        if (g_dropLoaded) {
            SetTextColor(dc, g_c.go);
            const wchar_t *s2 = L"APK carregado e extraído com sucesso - o botão Iniciar está ativo";
            TextOutW(dc, cx, cy + DPI(6), s2, (int)lstrlenW(s2));
        } else {
            SetTextColor(dc, g_c.subtext);
            const wchar_t *s2 = L"Solte o arquivo para detectar e extrair automaticamente";
            TextOutW(dc, cx, cy + DPI(6), s2, (int)lstrlenW(s2));
        }
        SelectObject(dc, of);
        SetTextAlign(dc, TA_LEFT);
        EndPaint(h, &ps);
        return 0;
    }
    case WM_ERASEBKGND:
        return 1;
    case WM_DROPFILES:
        HandleDrop((HDROP)wp);
        return 0;
    }
    return DefWindowProcW(h, msg, wp, lp);
}

/* ------------------------------------------------------------------ */
/* botões (owner-draw)                                                 */
/* ------------------------------------------------------------------ */
static void PaintOwnerButton(const DRAWITEMSTRUCT *d)
{
    RECT r = d->rcItem;
    int id = (int)d->CtlID;
    BOOL dis = (d->itemState & ODS_DISABLED) != 0;
    BOOL hot = (d->itemState & ODS_HOTLIGHT) != 0;
    BOOL sel = (d->itemState & ODS_SELECTED) != 0;

    BOOL active = FALSE;
    if (id == IDC_BTN_PRIO0 && g_prioSel == 0) active = TRUE;
    if (id == IDC_BTN_PRIO1 && g_prioSel == 1) active = TRUE;
    if (id == IDC_BTN_PRIO2 && g_prioSel == 2) active = TRUE;
    if (id == IDC_BTN_GPU && !dis && g_gpuOn)  active = TRUE;

    COLORREF face, txt, border;
    if (id == IDC_BTN_INICIAR && !dis) {
        face = g_c.go;
        txt = g_c.goText;
        border = ShiftColor(g_c.go, -40);
    } else if (active) {
        face = g_c.accent;
        txt = RGB(255, 255, 255);
        border = ShiftColor(g_c.accent, -55);
    } else {
        face = dis ? g_c.btnDisFace : g_c.btnFace;
        txt = dis ? g_c.btnDisText : g_c.btnText;
        border = g_c.border;
    }
    if (!dis && hot && !sel) face = ShiftColor(face, g_c.isDark ? 14 : -12);
    if (!dis && sel)          face = ShiftColor(face, g_c.isDark ? 24 : -28);

    HBRUSH b = CreateSolidBrush(face);
    FillRect(d->hDC, &r, b);
    DeleteObject(b);
    b = CreateSolidBrush(border);
    FrameRect(d->hDC, &r, b);
    DeleteObject(b);

    SetBkMode(d->hDC, TRANSPARENT);
    SetTextColor(d->hDC, txt);
    SelectObject(d->hDC, id == IDC_BTN_INICIAR ? g_fontBtn : g_font);
    InflateRect(&r, -DPI(4), 0);
    wchar_t buf[128];
    int n = GetWindowTextW(d->hwndItem, buf, 128);
    DrawTextW(d->hDC, buf, n, &r,
              DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
}

/* ------------------------------------------------------------------ */
/* cabeçalho da lista (owner-draw refletido)                           */
/* ------------------------------------------------------------------ */
static BOOL PaintHeaderItem(const DRAWITEMSTRUCT *d)
{
    if (d->CtlType != ODT_HEADER) return FALSE;
    wchar_t buf[128];
    HDITEMW it;
    memset(&it, 0, sizeof(it));
    it.mask = HDI_TEXT;
    it.pszText = buf;
    it.cchTextMax = 128;
    if (!Header_GetItem(d->hwndItem, d->itemID, &it)) return FALSE;
    RECT r = d->rcItem;
    FillRect(d->hDC, &r, g_panelBrush);
    SetBkMode(d->hDC, TRANSPARENT);
    SetTextColor(d->hDC, g_c.text);
    SelectObject(d->hDC, g_font);
    RECT rt = r;
    rt.left += DPI(6);
    rt.right -= DPI(6);
    DrawTextW(d->hDC, buf, -1, &rt,
              DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
    RECT sep = r;
    sep.left = sep.right - DPI(1);
    HBRUSH b = CreateSolidBrush(g_c.border);
    FillRect(d->hDC, &sep, b);
    DeleteObject(b);
    return TRUE;
}

/* ------------------------------------------------------------------ */
/* aplicação do tema                                                   */
/* ------------------------------------------------------------------ */
static void ApplyThemeToLists(void)
{
    ListView_SetTextColor(g_listApps, g_c.text);
    ListView_SetTextBkColor(g_listApps, g_c.panel);
    ListView_SetBkColor(g_listApps, g_c.panel);
    InvalidateRect(g_listApps, NULL, TRUE);
    InvalidateRect(g_listSaves, NULL, TRUE);
    SendMessageW(g_prog, PBM_SETBARCOLOR, 0, (LPARAM)g_c.accent);
    SendMessageW(g_prog, PBM_SETBKCOLOR, 0, (LPARAM)g_c.panel);
}

static void UpdateThemeLabels(void)
{
    {
        char disp[200];
        if (g_imagePath[0]) {
            if (strlen(g_imagePath) > 180)
                snprintf(disp, sizeof(disp), "%s...", g_imagePath);
            else
                snprintf(disp, sizeof(disp), "%s", g_imagePath);
        } else {
            snprintf(disp, sizeof(disp), "(nenhuma imagem selecionada)");
        }
        SetUtf8Text(g_lblImgPath, disp);
    }
    SetTextF(g_lblColorVal, L"Cor atual: #%02X%02X%02X",
             (unsigned)GetRValue(g_customColor),
             (unsigned)GetGValue(g_customColor),
             (unsigned)GetBValue(g_customColor));
    static const wchar_t *names[4] = {
        L"Tema atual: Light (claro)", L"Tema atual: Dark (escuro)",
        L"Tema atual: Imagem personalizada", L"Tema atual: Cor personalizada"
    };
    SetWindowTextW(g_lblTemaAtual, names[g_themeId & 3]);
}

static void ApplyTheme(int id)
{
    g_themeId = id;
    ComputeThemeColors(id);
    BuildThemeBrushes();
    ApplyThemeToLists();
    UpdateThemeLabels();
    SaveSettings();
    if (g_hwnd)
        RedrawWindow(g_hwnd, NULL, NULL,
                     RDW_ERASE | RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME);
}

/* ------------------------------------------------------------------ */
/* aba de Temas: ações                                                 */
/* ------------------------------------------------------------------ */
static void PickBackgroundImage(void)
{
    wchar_t file[1024];
    file[0] = 0;
    OPENFILENAMEW o;
    memset(&o, 0, sizeof(o));
    o.lStructSize = sizeof(o);
    o.hwndOwner = g_hwnd;
    o.lpstrFilter = L"Imagens (bmp, jpg, png, gif)\0*.bmp;*.jpg;*.jpeg;*.png;*.gif\0Todos os arquivos\0*.*\0";
    o.lpstrFile = file;
    o.nMaxFile = 1024;
    o.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_HIDEREADONLY;
    if (!GetOpenFileNameW(&o)) return;

    char *u8 = apk_wide_to_utf8(file);
    if (!u8) return;
    snprintf(g_imagePath, sizeof(g_imagePath), "%s", u8);
    free(u8);

    if (LoadBackgroundImageFromPath()) {
        ApplyTheme(THEME_IMAGE);
        SetTextF(g_lblStatus, L"Imagem de fundo aplicada: %hs", g_imagePath);
    } else {
        g_imagePath[0] = 0;
        SaveSettings();
        UpdateThemeLabels();
        MessageBoxW(g_hwnd,
                    L"Não foi possível carregar essa imagem.\n"
                    L"Formatos suportados: bmp, jpg, jpeg, png, gif.",
                    L"APK Quick Tester", MB_ICONWARNING | MB_OK);
    }
}

static void ClearBackgroundImage(void)
{
    DestroyBackgroundImage();
    g_imagePath[0] = 0;
    if (g_themeId == THEME_IMAGE) {
        ApplyTheme(THEME_LIGHT);
    } else {
        SaveSettings();
        UpdateThemeLabels();
        RedrawWindow(g_hwnd, NULL, NULL,
                     RDW_ERASE | RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME);
    }
    SetTextF(g_lblStatus, L"Imagem de fundo removida.");
}

static void PickCustomColor(void)
{
    static COLORREF cust[16];
    static int init = 0;
    if (!init) {
        int i;
        for (i = 0; i < 16; i++) cust[i] = RGB(255, 255, 255);
        init = 1;
    }
    CHOOSECOLORW cc;
    memset(&cc, 0, sizeof(cc));
    cc.lStructSize = sizeof(cc);
    cc.hwndOwner = g_hwnd;
    cc.rgbResult = g_customColor;
    cc.lpCustColors = cust;
    cc.Flags = CC_FULLOPEN | CC_ANYCOLOR;
    if (ChooseColorW(&cc)) {
        g_customColor = cc.rgbResult;
        ApplyTheme(THEME_COLOR);
        SetTextF(g_lblStatus, L"Cor de fundo aplicada: #%02X%02X%02X",
                 (unsigned)GetRValue(g_customColor),
                 (unsigned)GetGValue(g_customColor),
                 (unsigned)GetBValue(g_customColor));
    }
}

/* ------------------------------------------------------------------ */
/* layout                                                              */
/* ------------------------------------------------------------------ */
static void LayoutAll(void)
{
    MoveCtrl(g_tab, 10, 34, 930, 614);

    RECT rt;
    GetClientRect(g_tab, &rt);
    TabCtrl_AdjustRect(g_tab, FALSE, &rt);
    int x0 = rt.left + DPI(6);
    int y0 = rt.top + DPI(8);
    int W  = rt.right - rt.left - DPI(12);

    /* ---- ABA 1: Carregar APK ---- */
    MoveCtrl(g_lblParte, x0, y0 + DPI(2), W, DPI(20));
    MoveCtrl(g_drop,     x0, y0 + DPI(26), W, DPI(210));
    int bw = DPI(260);
    MoveCtrl(g_btnIniciar, x0 + (W - bw) / 2, y0 + DPI(26) + DPI(210) + DPI(14), bw, DPI(46));
    MoveCtrl(g_lblStatus, x0, y0 + DPI(296), W, DPI(22));
    MoveCtrl(g_lblInfo,   x0, y0 + DPI(320), W, DPI(20));
    MoveCtrl(g_prog,      x0, y0 + DPI(344), W, DPI(22));

    /* ---- ABA 2: Saves & Aplicativos Salvos ---- */
    int bh = DPI(30);
    MoveCtrl(g_lblAppsTitle, x0, y0 + DPI(2), W, DPI(22));
    MoveCtrl(g_listApps, x0, y0 + DPI(26), W, DPI(200));
    MoveCtrl(g_lblEmpty, x0 + DPI(10), y0 + DPI(110), W - DPI(20), DPI(20));
    int by = y0 + DPI(232);
    MoveCtrl(g_btnRefresh, x0,            by, DPI(160), bh);
    MoveCtrl(g_btnOpen,    x0 + DPI(168), by, DPI(190), bh);
    MoveCtrl(g_btnRemove,  x0 + DPI(366), by, DPI(190), bh);
    MoveCtrl(g_lblSavesTitle, x0, by + DPI(40), W, DPI(22));
    MoveCtrl(g_listSaves, x0, by + DPI(64), W, DPI(120));
    MoveCtrl(g_lblSavesNote, x0, by + DPI(190), W, DPI(20));

    /* ---- ABA 3: Temas ---- */
    MoveCtrl(g_lblTemaTitle, x0, y0 + DPI(2), W, DPI(22));
    MoveCtrl(g_lblTemaHint,  x0, y0 + DPI(26), W, DPI(18));
    MoveCtrl(g_btnLight,     x0,             y0 + DPI(52),  DPI(190), DPI(36));
    MoveCtrl(g_btnDark,      x0 + DPI(198),  y0 + DPI(52),  DPI(190), DPI(36));
    MoveCtrl(g_btnImg,       x0,             y0 + DPI(102), DPI(230), DPI(34));
    MoveCtrl(g_btnImgClear,  x0 + DPI(238),  y0 + DPI(102), DPI(170), DPI(34));
    MoveCtrl(g_lblImgPath,   x0,             y0 + DPI(142), W - DPI(10), DPI(18));
    MoveCtrl(g_btnColor,     x0,             y0 + DPI(172), DPI(230), DPI(34));
    MoveCtrl(g_lblColorVal,  x0 + DPI(238),  y0 + DPI(180), DPI(300), DPI(18));
    MoveCtrl(g_lblTemaAtual, x0,             y0 + DPI(220), W - DPI(10), DPI(20));

    /* ---- ABA 4: Opções & Desempenho ---- */
    MoveCtrl(g_lblHwTitle,  x0, y0 + DPI(2),   W, DPI(22));
    MoveCtrl(g_lblHwCpu,    x0, y0 + DPI(26),  W, DPI(18));
    MoveCtrl(g_lblHwRam,    x0, y0 + DPI(48),  W, DPI(18));
    MoveCtrl(g_lblHwGpu,    x0, y0 + DPI(70),  W, DPI(18));
    MoveCtrl(g_btnRescan,   x0, y0 + DPI(94),  DPI(170), DPI(28));
    MoveCtrl(g_lblRamTitle, x0, y0 + DPI(140), W, DPI(22));
    MoveCtrl(g_sliderRam,   x0, y0 + DPI(166), W, DPI(34));
    MoveCtrl(g_lblRamVal,   x0, y0 + DPI(204), W, DPI(18));
    MoveCtrl(g_lblPrioTitle, x0, y0 + DPI(236), W, DPI(22));
    MoveCtrl(g_btnPrio0,    x0,             y0 + DPI(262), DPI(150), DPI(32));
    MoveCtrl(g_btnPrio1,    x0 + DPI(158),  y0 + DPI(262), DPI(150), DPI(32));
    MoveCtrl(g_btnPrio2,    x0 + DPI(316),  y0 + DPI(262), DPI(150), DPI(32));
    MoveCtrl(g_lblGpuTitle, x0, y0 + DPI(312), W, DPI(22));
    MoveCtrl(g_btnGpu,      x0, y0 + DPI(338), DPI(320), DPI(36));
    MoveCtrl(g_lblGpuNote,  x0, y0 + DPI(380), W, DPI(18));
    MoveCtrl(g_lblOpNote,   x0, y0 + DPI(412), W, DPI(18));
}

static void ShowTab(int idx)
{
    BOOL p0 = idx == 0, p1 = idx == 1, p2 = idx == 2, p3 = idx == 3;
    ShowWindow(g_lblParte,   p0 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_drop,       p0 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnIniciar, p0 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblStatus,  p0 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblInfo,    p0 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_prog,       (p0 && g_busy) ? SW_SHOW : SW_HIDE);

    ShowWindow(g_lblAppsTitle, p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_listApps,     p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblEmpty,     (p1 && g_count == 0) ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnRefresh,   p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnOpen,      p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnRemove,    p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblSavesTitle, p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_listSaves,     p1 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblSavesNote,  p1 ? SW_SHOW : SW_HIDE);

    ShowWindow(g_lblTemaTitle, p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblTemaHint,  p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnLight,     p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnDark,      p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnImg,       p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnImgClear,  p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblImgPath,   p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnColor,     p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblColorVal,  p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblTemaAtual, p2 ? SW_SHOW : SW_HIDE);

    ShowWindow(g_lblHwTitle, p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblHwCpu,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblHwRam,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblHwGpu,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnRescan,  p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblRamTitle, p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_sliderRam,  p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblRamVal,  p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblPrioTitle, p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnPrio0,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnPrio1,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnPrio2,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblGpuTitle, p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_btnGpu,     p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblGpuNote, p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblOpNote,  p3 ? SW_SHOW : SW_HIDE);
}

/* ------------------------------------------------------------------ */
/* abas (subclasse: pinta TUDO conforme o tema)                        */
/* ------------------------------------------------------------------ */
static LRESULT CALLBACK TabProc(HWND h, UINT msg, WPARAM wp, LPARAM lp,
                                UINT_PTR uId, DWORD_PTR ref)
{
    (void)uId; (void)ref;
    switch (msg) {
    case WM_ERASEBKGND: {
        HDC dc = (HDC)wp;
        RECT rc;
        GetClientRect(h, &rc);
        if (g_themeId == THEME_IMAGE && g_bgMemDC) {
            POINT pt = { 0, 0 };
            MapWindowPoints(h, g_hwnd, &pt, 1);
            PaintImagePortion(dc, rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top,
                              pt.x, pt.y, rc.right - rc.left, rc.bottom - rc.top);
        } else {
            FillRect(dc, &rc, g_panelBrush);
        }
        return 1;
    }
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT rc;
        GetClientRect(h, &rc);

        if (g_themeId == THEME_IMAGE && g_bgMemDC)
            PaintImagePortion(dc, 0, 0, rc.right - rc.left, rc.bottom - rc.top,
                              0, 0, rc.right - rc.left, rc.bottom - rc.top);
        else
            FillRect(dc, &rc, g_panelBrush);

        RECT disp = rc;
        TabCtrl_AdjustRect(h, FALSE, &disp);
        if (disp.right > disp.left && disp.bottom > disp.top) {
            if (g_themeId == THEME_IMAGE && g_bgMemDC) {
                POINT pt;
                pt.x = disp.left; pt.y = disp.top;
                MapWindowPoints(h, g_hwnd, &pt, 1);
                PaintImagePortion(dc, disp.left, disp.top,
                                  disp.right - disp.left, disp.bottom - disp.top,
                                  pt.x, pt.y, disp.right - disp.left, disp.bottom - disp.top);
            } else {
                FillRect(dc, &disp, g_panelBrush);
            }
            HBRUSH bb = CreateSolidBrush(g_c.border);
            FrameRect(dc, &disp, bb);
            DeleteObject(bb);
        }

        {
            int n = TabCtrl_GetItemCount(h);
            int cur = TabCtrl_GetCurSel(h);
            int i;
            for (i = 0; i < n && i < 8; i++) {
                RECT tr;
                if (!TabCtrl_GetItemRect(h, i, &tr)) continue;
                BOOL sel = (i == cur);
                HBRUSH b = CreateSolidBrush(sel ? g_c.panel : g_c.btnFace);
                FillRect(dc, &tr, b);
                DeleteObject(b);
                if (sel) {
                    RECT top = tr;
                    top.bottom = top.top + DPI(3);
                    b = CreateSolidBrush(g_c.accent);
                    FillRect(dc, &top, b);
                    DeleteObject(b);
                } else {
                    RECT bot = tr;
                    bot.top = bot.bottom - DPI(1);
                    b = CreateSolidBrush(g_c.border);
                    FillRect(dc, &bot, b);
                    DeleteObject(b);
                }
                SetBkMode(dc, TRANSPARENT);
                SetTextColor(dc, sel ? g_c.accent : g_c.text);
                SelectObject(dc, sel ? g_fontTabSel : g_font);
                RECT tx = tr;
                InflateRect(&tx, -DPI(6), -DPI(2));
                if (tx.right > tx.left && tx.bottom > tx.top)
                    DrawTextW(dc, g_tabNames[i & 3], -1, &tx,
                              DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
            }
        }
        EndPaint(h, &ps);
        return 0;
    }
    }
    return DefSubclassProc(h, msg, wp, lp);
}

/* ==================================================================== */
/* PARTE 5 — EXECUÇÃO DO APK                                            */
/*                                                                      */
/* Um .EXE nativo não contém o Android dentro dele. Para RODAR o APK    */
/* de verdade, o programa usa o ambiente Android disponível no PC:      */
/*   1) adb (Android platform-tools) + dispositivo: celular conectado   */
/*      com Depuração USB, WSA ou qualquer emulador já aberto           */
/*   2) Emulador instalado (BlueStacks, LDPlayer, Nox, MEmu, MuMu) —    */
/*      iniciado já com o APK, com limite de RAM/prioridade aplicados   */
/* O aplicativo é aberto DIRETO (monkey/LAUNCHER): sem Play Store, sem  */
/* tela inicial do Android. APKs ARM são executados pela camada de      */
/* tradução ARM→x86 do próprio ambiente.                                */
/* ==================================================================== */

static void RunLogF(const wchar_t *fmt, ...)
{
    wchar_t buf[600];
    va_list ap;
    va_start(ap, fmt);
    _vsnwprintf(buf, 599, fmt, ap);
    va_end(ap);
    buf[599] = 0;
    LogFW(L"%s", buf);
    if (g_hwnd) {
        size_t n = lstrlenW(buf) + 1;
        wchar_t *heap = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (heap) {
            memcpy(heap, buf, n * sizeof(wchar_t));
            PostMessageW(g_hwnd, WM_APP_RUN_LOG, 0, (LPARAM)heap);
        }
    }
}

/* ---- executa um processo capturando a saída ---- */
typedef struct { HANDLE hRead; HANDLE hProc; } ChildOut;

static BOOL StartCapture(const wchar_t *cmdline, ChildOut *co, DWORD priorityClass)
{
    SECURITY_ATTRIBUTES sa;
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    sa.lpSecurityDescriptor = NULL;
    HANDLE outR = NULL, outW = NULL;
    if (!CreatePipe(&outR, &outW, &sa, 0)) return FALSE;
    SetHandleInformation(outR, HANDLE_FLAG_INHERIT, 0);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof(si));
    memset(&pi, 0, sizeof(pi));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdOutput = outW;
    si.hStdError  = outW;

    wchar_t cmd[2800];
    lstrcpynW(cmd, cmdline, 2800);
    if (!CreateProcessW(NULL, cmd, NULL, NULL, TRUE,
                        CREATE_NO_WINDOW | priorityClass, NULL, NULL, &si, &pi)) {
        CloseHandle(outR);
        CloseHandle(outW);
        return FALSE;
    }
    CloseHandle(pi.hThread);
    CloseHandle(outW);
    co->hRead = outR;
    co->hProc = pi.hProcess;
    return TRUE;
}

/* lê toda a saída até o fim (malloc UTF-8; caller libera); exitCode opcional */
static char *RunCapture(const wchar_t *cmdline, DWORD *exitCode,
                        DWORD priorityClass, DWORD waitMs)
{
    ChildOut co;
    memset(&co, 0, sizeof(co));
    if (!StartCapture(cmdline, &co, priorityClass)) return NULL;

    char *buf = NULL;
    size_t len = 0, cap = 0;
    char tmp[4096];
    DWORD n = 0;
    for (;;) {
        if (!ReadFile(co.hRead, tmp, sizeof(tmp), &n, NULL) || n == 0) break;
        if (len + n + 1 > cap) {
            cap = (len + (size_t)n + 1) * 2;
            char *nb = (char *)realloc(buf, cap);
            if (!nb) break;
            buf = nb;
        }
        memcpy(buf + len, tmp, n);
        len += (size_t)n;
        buf[len] = 0;
    }
    WaitForSingleObject(co.hProc, waitMs);
    if (exitCode) {
        DWORD ec = 0;
        GetExitCodeProcess(co.hProc, &ec);
        *exitCode = ec;
    }
    CloseHandle(co.hRead);
    CloseHandle(co.hProc);
    if (!buf) { buf = (char *)malloc(1); if (buf) buf[0] = 0; }
    return buf;
}

/* ---- adb (Android platform-tools) ---- */
static BOOL FindAdb(char *out, size_t sz)
{
    wchar_t found[MAX_PATH];
    if (SearchPathW(NULL, L"adb.exe", NULL, MAX_PATH, found, NULL)) {
        char *u8 = apk_wide_to_utf8(found);
        if (u8) { snprintf(out, sz, "%s", u8); free(u8); return TRUE; }
    }
    wchar_t base[512];
    static const struct { const wchar_t *env; const wchar_t *sub; } cands[] = {
        { L"LOCALAPPDATA",  L"\\Android\\Sdk\\platform-tools\\adb.exe" },
        { L"ANDROID_HOME",  L"\\platform-tools\\adb.exe" },
        { L"ANDROID_SDK_ROOT", L"\\platform-tools\\adb.exe" },
        { L"ProgramData",   L"\\Android\\Sdk\\platform-tools\\adb.exe" },
    };
    int i;
    for (i = 0; i < 4; i++) {
        if (!GetEnvironmentVariableW(cands[i].env, base, 512)) continue;
        wchar_t full[1024];
        lstrcpynW(full, base, 1024);
        lstrcatW(full, cands[i].sub);
        char *u8 = apk_wide_to_utf8(full);
        if (u8) {
            if (apk_path_exists(u8)) { snprintf(out, sz, "%s", u8); free(u8); return TRUE; }
            free(u8);
        }
    }
    static const char *hard[] = {
        "C:/Android/platform-tools/adb.exe",
        "C:/platform-tools/adb.exe",
        "C:/adb/adb.exe"
    };
    int h;
    for (h = 0; h < 3; h++)
        if (apk_path_exists(hard[h])) { snprintf(out, sz, "%s", hard[h]); return TRUE; }
    return FALSE;
}

static BOOL AdbDevices(const char *adb, char *serialOut, size_t sz)
{
    wchar_t *wa = apk_utf8_to_wide(adb);
    if (!wa) return FALSE;
    wchar_t cmd[APK_PATH_LEN + 64];
    _snwprintf(cmd, APK_PATH_LEN + 63, L"\"%s\" devices", wa);
    free(wa);
    char *out = RunCapture(cmd, NULL, NORMAL_PRIORITY_CLASS, 30000);
    if (!out) return FALSE;
    BOOL ok = FALSE;
    char *line = strtok(out, "\r\n");
    while (line) {
        char *tab = strstr(line, "\tdevice");
        if (tab && tab != line) {
            *tab = 0;
            snprintf(serialOut, sz, "%s", line);
            ok = TRUE;
            break;
        }
        line = strtok(NULL, "\r\n");
    }
    free(out);
    return ok;
}

static void AdbConnect(const char *adb, int port)
{
    wchar_t *wa = apk_utf8_to_wide(adb);
    if (!wa) return;
    wchar_t cmd[APK_PATH_LEN + 96];
    _snwprintf(cmd, APK_PATH_LEN + 95, L"\"%s\" connect 127.0.0.1:%d", wa, port);
    free(wa);
    char *out = RunCapture(cmd, NULL, NORMAL_PRIORITY_CLASS, 20000);
    free(out);
}

/* ---- nome do pacote dentro do APK (AndroidManifest.xml binário) ---- */
static unsigned ax16(const unsigned char *p) { return (unsigned)p[0] | ((unsigned)p[1] << 8); }
static unsigned ax32(const unsigned char *p)
{
    return (unsigned)p[0] | ((unsigned)p[1] << 8) | ((unsigned)p[2] << 16) | ((unsigned)p[3] << 24);
}

typedef struct { wchar_t **ws; int n; } AxPool;

static void AxPoolFree(AxPool *p)
{
    int i;
    for (i = 0; i < p->n; i++) free(p->ws[i]);
    free(p->ws);
    p->ws = NULL;
    p->n = 0;
}

static BOOL AxPoolParse(const unsigned char *c, unsigned csize, AxPool *pp)
{
    unsigned hdrSize = ax16(c + 2);
    unsigned count = ax32(c + 8);
    unsigned flags = ax32(c + 16);
    unsigned stringsStart = ax32(c + 20);
    int utf8 = (flags & 0x100) != 0;
    if (hdrSize < 28 || stringsStart >= csize || csize < hdrSize) return FALSE;

    pp->ws = (wchar_t **)calloc(count ? count : 1, sizeof(wchar_t *));
    if (!pp->ws) return FALSE;
    pp->n = (int)count;

    const unsigned char *offs = c + hdrSize;
    const unsigned char *data = c + stringsStart;
    unsigned i;
    for (i = 0; i < count; i++) {
        pp->ws[i] = NULL;
        if (hdrSize + 4 * (i + 1) > csize) continue;
        const unsigned char *s = data + ax32(offs + 4 * i);
        if (s < data || s >= c + csize) continue;
        if (utf8) {
            unsigned dl = s[0];
            if (dl & 0x80) { dl = ((dl & 0x7f) << 8) | s[1]; s += 1; }
            s += 1;
            unsigned bl = s[0];
            if (bl & 0x80) { bl = ((bl & 0x7f) << 8) | s[1]; s += 1; }
            s += 1;
            if (s + bl > c + csize) continue;
            int wn = MultiByteToWideChar(CP_UTF8, 0, (const char *)s, (int)bl, NULL, 0);
            if (wn > 0) {
                wchar_t *w = (wchar_t *)malloc((wn + 1) * sizeof(wchar_t));
                if (w) {
                    MultiByteToWideChar(CP_UTF8, 0, (const char *)s, (int)bl, w, wn);
                    w[wn] = 0;
                    pp->ws[i] = w;
                }
            }
        } else {
            unsigned len = ax16(s);
            s += 2;
            if (len & 0x8000) { len = ((len & 0x7fff) << 16) | ax16(s); s += 2; }
            if (s + 2 * len > c + csize) continue;
            wchar_t *w = (wchar_t *)malloc(((size_t)len + 1) * sizeof(wchar_t));
            if (w) {
                memcpy(w, s, 2 * (size_t)len);
                w[len] = 0;
                pp->ws[i] = w;
            }
        }
    }
    return TRUE;
}

static BOOL AxmlPackageName(const unsigned char *buf, size_t bsz, char *out, size_t osz)
{
    if (bsz < 16 || ax16(buf) != 0x0003) return FALSE;   /* RES_XML_TYPE */
    unsigned off = 8;
    AxPool pool;
    memset(&pool, 0, sizeof(pool));
    BOOL found = FALSE;

    if (off + 8 > bsz) return FALSE;
    unsigned ctype = ax16(buf + off);
    unsigned csize = ax32(buf + off + 4);
    if (ctype == 0x0001 && csize >= 28 && off + csize <= bsz &&
        AxPoolParse(buf + off, csize, &pool)) {
        unsigned p = off + csize;
        while (p + 8 <= bsz) {
            unsigned t = ax16(buf + p);
            unsigned s = ax32(buf + p + 4);
            if (s < 8 || p + s > bsz) break;
            if (t == 0x0102) {                      /* START_ELEMENT (manifest) */
                const unsigned char *node = buf + p;
                if (p + 36 <= bsz) {
                    unsigned hdrSize2 = ax16(node + 2);      /* 16 */
                    unsigned attrStart = ax16(node + 24);    /* relativo ao fim do header */
                    unsigned attrSize  = ax16(node + 26);
                    unsigned attrCount = ax16(node + 28);
                    unsigned a;
                    for (a = 0; a < attrCount && !found; a++) {
                        const unsigned char *at = node + hdrSize2
                                                  + (size_t)attrStart + (size_t)a * attrSize;
                        if (at + 20 > buf + bsz) break;
                        unsigned nameIdx = ax32(at + 4);
                        unsigned valType = at[15];
                        unsigned valData = ax32(at + 16);
                        if (nameIdx < (unsigned)pool.n && pool.ws[nameIdx] &&
                            wcscmp(pool.ws[nameIdx], L"package") == 0 &&
                            valType == 3 /* STRING */ &&
                            valData < (unsigned)pool.n && pool.ws[valData]) {
                            char *u8 = apk_wide_to_utf8(pool.ws[valData]);
                            if (u8) {
                                snprintf(out, osz, "%s", u8);
                                free(u8);
                                found = TRUE;
                            }
                        }
                    }
                }
                break;                               /* só o primeiro elemento interessa */
            }
            p += s;
        }
    }
    AxPoolFree(&pool);
    return found;
}

static BOOL ApkGetPackageName(const char *apkPath, char *pkgOut, size_t sz)
{
    mz_zip_archive z;
    memset(&z, 0, sizeof(z));
    if (!mz_zip_reader_init_file(&z, apkPath, 0)) return FALSE;
    int idx = mz_zip_reader_locate_file(&z, "AndroidManifest.xml", NULL, 0);
    if (idx < 0) { mz_zip_reader_end(&z); return FALSE; }
    size_t msz = 0;
    void *m = mz_zip_reader_extract_to_heap(&z, (mz_uint)idx, &msz, 0);
    mz_zip_reader_end(&z);
    if (!m) return FALSE;
    BOOL ok = AxmlPackageName((const unsigned char *)m, msz, pkgOut, sz);
    mz_free(m);
    return ok;
}

/* ---- emuladores Android conhecidos ---- */
typedef struct { char exe[APK_PATH_LEN]; char name[64]; } EmuInfo;

static BOOL FindEmulator(EmuInfo *e)
{
    static const struct { const wchar_t *sub; const char *name; } tabs[] = {
        { L"\\BlueStacks_nxt\\HD-Player.exe",                              "BlueStacks 5" },
        { L"\\BlueStacks\\HD-Player.exe",                                  "BlueStacks 5" },
        { L"\\leidian\\LDPlayer9\\dnplayer.exe",                           "LDPlayer 9" },
        { L"\\LDPlayer\\LDPlayer9\\dnplayer.exe",                          "LDPlayer 9" },
        { L"\\leidian\\LDPlayer4\\dnplayer.exe",                           "LDPlayer 4" },
        { L"\\Nox\\bin\\Nox.exe",                                          "NoxPlayer" },
        { L"\\Microvirt\\MEmu\\Memu.exe",                                  "MEmu" },
        { L"\\Netease\\MuMuPlayer-12.0\\shell\\MuMuPlayer.exe",            "MuMu Player 12" },
        { L"\\Netease\\MuMu\\emulator\\nemu\\EmulatorShell\\MuMuPlayer.exe","MuMu Player" }
    };
    wchar_t pf[512] = { 0 }, pf86[512] = { 0 };
    GetEnvironmentVariableW(L"ProgramFiles", pf, 512);
    GetEnvironmentVariableW(L"ProgramFiles(x86)", pf86, 512);
    int i;
    for (i = 0; i < 9; i++) {
        if (pf[0]) {
            wchar_t full[1024];
            lstrcpynW(full, pf, 1024);
            lstrcatW(full, tabs[i].sub);
            char *u8 = apk_wide_to_utf8(full);
            if (u8) {
                if (apk_path_exists(u8)) {
                    snprintf(e->exe, sizeof(e->exe), "%s", u8);
                    snprintf(e->name, sizeof(e->name), "%s", tabs[i].name);
                    free(u8);
                    return TRUE;
                }
                free(u8);
            }
        }
        if (pf86[0]) {
            wchar_t full[1024];
            lstrcpynW(full, pf86, 1024);
            lstrcatW(full, tabs[i].sub);
            char *u8 = apk_wide_to_utf8(full);
            if (u8) {
                if (apk_path_exists(u8)) {
                    snprintf(e->exe, sizeof(e->exe), "%s", u8);
                    snprintf(e->name, sizeof(e->name), "%s", tabs[i].name);
                    free(u8);
                    return TRUE;
                }
                free(u8);
            }
        }
    }
    return FALSE;
}

/* ---- aplica limite de RAM (Job Object) + prioridade de CPU ---- */
static void ApplyPerfToProcess(HANDLE hProc)
{
    DWORD prio = g_prioSel == 0 ? IDLE_PRIORITY_CLASS :
                 g_prioSel == 2 ? HIGH_PRIORITY_CLASS : NORMAL_PRIORITY_CLASS;
    SetPriorityClass(hProc, prio);

    HANDLE job = CreateJobObjectW(NULL, NULL);
    if (job) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION ji;
        memset(&ji, 0, sizeof(ji));
        uint64_t lim = g_hwRamBytes * (uint64_t)g_ramPct / 100;
        if (lim < 256ULL * 1024 * 1024) lim = 256ULL * 1024 * 1024;  /* mínimo seguro */
        ji.ProcessMemoryLimit = (SIZE_T)lim;
        ji.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY;
        if (SetInformationJobObject(job, JobObjectExtendedLimitInformation, &ji, sizeof(ji)))
            AssignProcessToJobObject(job, hProc);
        /* o handle do job permanece aberto de propósito: a associação
           dura enquanto o programa estiver rodando */
    }
}

static void LaunchEmulatorWithApk(const EmuInfo *emu, const char *apk)
{
    wchar_t *wexe = apk_utf8_to_wide(emu->exe);
    wchar_t *wapk = apk_utf8_to_wide(apk);
    if (!wexe || !wapk) { free(wexe); free(wapk); return; }

    wchar_t cmd[APK_PATH_LEN * 2 + 64];
    _snwprintf(cmd, APK_PATH_LEN * 2 + 63, L"\"%s\" \"%s\"", wexe, wapk);
    free(wexe);
    free(wapk);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof(si));
    memset(&pi, 0, sizeof(pi));
    si.cb = sizeof(si);
    if (CreateProcessW(NULL, cmd, NULL, NULL, FALSE,
                       CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
        ApplyPerfToProcess(pi.hProcess);
        RunLogF(L"Limite de RAM (%d%%) e prioridade de CPU aplicados ao %hs.",
                g_ramPct, emu->name);
        CloseHandle(pi.hThread);
        ResumeThread(pi.hThread);
        CloseHandle(pi.hProcess);
    }
}

static void RunAdbInstallAndLaunch(const char *adb, const char *dev,
                                   const char *apk, BOOL havePkg)
{
    wchar_t *wa = apk_utf8_to_wide(adb);
    wchar_t *wd = apk_utf8_to_wide(dev);
    wchar_t *wk = apk_utf8_to_wide(apk);
    if (!wa || !wd || !wk) { free(wa); free(wd); free(wk); return; }

    wchar_t cmd[APK_PATH_LEN * 2 + 256];
    DWORD ec;
    RunLogF(L"Instalando o APK no dispositivo %hs (pode levar alguns minutos)...", dev);
    _snwprintf(cmd, APK_PATH_LEN * 2 + 255,
               L"\"%s\" -s \"%s\" install -r \"%s\"", wa, wd, wk);
    char *out = RunCapture(cmd, &ec, NORMAL_PRIORITY_CLASS, 900000);
    if (!out || !strstr(out, "Success")) {
        RunLogF(L"Falha ao instalar o APK via adb.");
        if (out && out[0]) {
            char tail[300];
            snprintf(tail, sizeof(tail), "%s",
                     strlen(out) > 280 ? out + strlen(out) - 280 : out);
            char *nl;
            for (nl = tail; *nl; nl++) if (*nl == '\r' || *nl == '\n') *nl = ' ';
            RunLogF(L"Detalhe: %hs", tail);
        }
        free(out);
        free(wa); free(wd); free(wk);
        PostMessageW(g_hwnd, WM_APP_RUN_FAIL, 0, 0);
        return;
    }
    free(out);
    RunLogF(L"APK instalado com sucesso no dispositivo!");

    if (havePkg && g_runPkg[0]) {
        RunLogF(L"Iniciando o aplicativo direto na tela do app (sem menu do Android)...");
        _snwprintf(cmd, APK_PATH_LEN * 2 + 255,
                   L"\"%s\" -s \"%s\" shell monkey -p %hs -c android.intent.category.LAUNCHER 1",
                   wa, wd, g_runPkg);
        out = RunCapture(cmd, &ec, NORMAL_PRIORITY_CLASS, 60000);
        BOOL ok = out && strstr(out, "Events injected: 1") != NULL;
        free(out);
        if (ok) {
            snprintf(g_runEnv, sizeof(g_runEnv), "adb (%s)", dev);
            RunLogF(L"Aplicativo Android em execução! Você já pode testá-lo.");
            free(wa); free(wd); free(wk);
            PostMessageW(g_hwnd, WM_APP_RUN_OK, 1, 0);
            return;
        }
        RunLogF(L"O app foi instalado, mas não abri sozinho. Abra-o no dispositivo.");
        snprintf(g_runEnv, sizeof(g_runEnv), "adb (%s)", dev);
        free(wa); free(wd); free(wk);
        PostMessageW(g_hwnd, WM_APP_RUN_OK, 0, 0);
        return;
    }

    snprintf(g_runEnv, sizeof(g_runEnv), "adb (%s)", dev);
    RunLogF(L"App instalado — abra-o no dispositivo para testar.");
    free(wa); free(wd); free(wk);
    PostMessageW(g_hwnd, WM_APP_RUN_OK, 0, 0);
}

/* ==================================================================== */
/* PARTE 5 v2 — RUNTIME ANDROID GERENCIADO                              */
/*                                                                      */
/* O programa prepara sozinho um ambiente Android completo:             */
/*   1) components oficiais do Google (emulador + imagem de sistema     */
/*      com tradução ARM→x86 nativa + platform-tools + scrcpy)          */
/*      baixados AUTOMATICAMENTE na primeira execução (~1,7 GB);        */
/*   2) uma máquina virtual Android (AVD) criada sem ferramentas extras;*/
/*   3) o emulador roda INVISÍVEL (sem interface do Android) e o        */
/*      aplicativo aparece numa JANELA PRÓPRIA no PC, só com o app;     */
/*   4) RAM/prioridade/GPU da ABA 4 aplicados ao emulador (Job Object). */
/* ==================================================================== */

static void MbStr(uint64_t bytes, char *out, size_t sz)
{
    snprintf(out, sz, "%.0f MB", bytes / 1048576.0);
}

/* baixa um arquivo para memória (XML pequenos) */
static char *HttpGetToMemory(const wchar_t *url, DWORD *sizeOut)
{
    char *buf = NULL;
    size_t len = 0, cap = 0;
    HINTERNET hInet = InternetOpenW(L"APKQuickTester", INTERNET_OPEN_TYPE_PRECONFIG,
                                    NULL, NULL, 0);
    if (!hInet) return NULL;
    HINTERNET hUrl = InternetOpenUrlW(hInet, url, NULL, 0,
                                      INTERNET_FLAG_RELOAD | INTERNET_FLAG_NO_CACHE_WRITE, 0);
    if (!hUrl) { InternetCloseHandle(hInet); return NULL; }
    for (;;) {
        char tmp[65536];
        DWORD n = 0;
        if (!InternetReadFile(hUrl, tmp, sizeof(tmp), &n) || n == 0) break;
        if (len + (size_t)n + 1 > cap) {
            cap = (len + (size_t)n + 1) * 2;
            char *nb = (char *)realloc(buf, cap);
            if (!nb) break;
            buf = nb;
        }
        memcpy(buf + len, tmp, n);
        len += (size_t)n;
    }
    InternetCloseHandle(hUrl);
    InternetCloseHandle(hInet);
    if (buf) buf[len] = 0;
    if (sizeOut) *sizeOut = (DWORD)len;
    return buf;
}

/* baixa um arquivo grande para disco, com progresso na interface */
static BOOL DownloadToFile(const wchar_t *url, const char *destUtf8, const char *label)
{
    BOOL ok = FALSE;
    HINTERNET hInet = InternetOpenW(L"APKQuickTester", INTERNET_OPEN_TYPE_PRECONFIG,
                                    NULL, NULL, 0);
    if (!hInet) return FALSE;
    DWORD t = 120000;
    InternetSetOptionW(hInet, INTERNET_OPTION_CONNECT_TIMEOUT, &t, sizeof(t));
    InternetSetOptionW(hInet, INTERNET_OPTION_RECEIVE_TIMEOUT, &t, sizeof(t));

    HINTERNET hUrl = InternetOpenUrlW(hInet, url, NULL, 0,
                                      INTERNET_FLAG_RELOAD | INTERNET_FLAG_NO_CACHE_WRITE, 0);
    if (!hUrl) { InternetCloseHandle(hInet); return FALSE; }

    DWORD code = 0, cbsz = sizeof(code);
    if (HttpQueryInfoW(hUrl, HTTP_QUERY_STATUS_CODE | HTTP_QUERY_FLAG_NUMBER,
                       &code, &cbsz, NULL) && code != 200) {
        InternetCloseHandle(hUrl);
        InternetCloseHandle(hInet);
        return FALSE;
    }

    uint64_t total = 0;
    wchar_t hdr[64];
    DWORD hl = sizeof(hdr);
    if (HttpQueryInfoW(hUrl, HTTP_QUERY_CONTENT_LENGTH, hdr, &hl, NULL))
        total = (uint64_t)_wtoi64(hdr);
    /* content-length pode vir como string em outro header; tentar flag number */
    if (!total) {
        ULONGLONG v = 0;
        DWORD vs = sizeof(v);
        if (HttpQueryInfoW(hUrl, HTTP_QUERY_CONTENT_LENGTH | HTTP_QUERY_FLAG_NUMBER64,
                           &v, &vs, NULL))
            total = (uint64_t)v;
    }

    FILE *f = apk_fopen_utf8(destUtf8, "wb");
    if (!f) { InternetCloseHandle(hUrl); InternetCloseHandle(hInet); return FALSE; }

    uint64_t done = 0;
    DWORD lastPct = 0xFFFF;
    BOOL err = FALSE;
    for (;;) {
        BYTE chunk[262144];
        DWORD n = 0;
        if (!InternetReadFile(hUrl, chunk, sizeof(chunk), &n)) { err = TRUE; break; }
        if (n == 0) break;
        if (fwrite(chunk, 1, n, f) != n) { err = TRUE; break; }
        done += n;
        if (total) {
            DWORD pct = (DWORD)(done * 100 / total);
            if (pct != lastPct && (pct % 2) == 0) {
                lastPct = pct;
                char mbt[32];
                MbStr(total, mbt, sizeof(mbt));
                RunLogF(L"%hs: %d%% (%hs)", label, pct, mbt);
            }
        }
    }
    fclose(f);
    InternetCloseHandle(hUrl);
    InternetCloseHandle(hInet);
    ok = !err && (!total || done >= total * 95 / 100);
    if (!ok) DeleteFileA(destUtf8);
    return ok;
}

/* callback de escrita do miniz (C puro, sem lambda) */
static size_t ZipWriteCb(void *handle, mz_uint64 ofs, const void *buf, size_t n)
{
    (void)ofs;
    return fwrite(buf, 1, n, (FILE *)handle) == n ? n : 0;
}

/* extrai um zip para uma pasta (cada entrada validada) */
static BOOL ExtractZipDir(const char *zipUtf8, const char *destDir)
{
    mz_zip_archive z;
    memset(&z, 0, sizeof(z));
    if (!mz_zip_reader_init_file(&z, zipUtf8, 0)) return FALSE;

    mz_uint count = mz_zip_reader_get_num_files(&z);
    mz_uint i;
    BOOL ok = TRUE;
    for (i = 0; i < count && ok; i++) {
        mz_zip_archive_file_stat st;
        if (!mz_zip_reader_file_stat(&z, i, &st)) continue;

        /* segurança: sem "..", sem caminho absoluto */
        if (strstr(st.m_filename, "..") || st.m_filename[0] == '/' ||
            st.m_filename[0] == '\\' || strchr(st.m_filename, ':')) continue;

        char dest[APK_PATH_LEN];
        snprintf(dest, sizeof(dest), "%s/%s", destDir, st.m_filename);
        {
            char *p;
            for (p = dest; *p; p++) if (*p == '\\') *p = '/';
        }
        if (st.m_is_directory) {
            apk_mkdirs(dest);
            continue;
        }
        {
            char parent[APK_PATH_LEN];
            snprintf(parent, sizeof(parent), "%s", dest);
            char *slash = strrchr(parent, '/');
            if (slash) { *slash = 0; apk_mkdirs(parent); }
        }
        FILE *out = apk_fopen_utf8(dest, "wb");
        if (!out) { ok = FALSE; break; }
        if (!mz_zip_reader_extract_to_callback(&z, i, ZipWriteCb, out, 0)) {
            ok = FALSE;
        }
        fclose(out);
        if (!ok) break;
    }
    mz_zip_reader_end(&z);
    return ok;
}

/* copia uma pasta recursivamente (fallback quando a movimentação falha) */
static BOOL CopyDirRec(const char *from, const char *to)
{
    apk_mkdirs(to);
    char (*names)[APK_NAME_LEN] = (char (*)[APK_NAME_LEN])
        malloc(APK_MAX_LISTDIR * APK_NAME_LEN);
    int *isdir = (int *)malloc(APK_MAX_LISTDIR * sizeof(int));
    if (!names || !isdir) { free(names); free(isdir); return FALSE; }
    int n = apk_list_dir(from, names, isdir, APK_MAX_LISTDIR);
    int i;
    BOOL ok = TRUE;
    for (i = 0; i < n && ok; i++) {
        char src[APK_PATH_LEN], dst[APK_PATH_LEN];
        snprintf(src, sizeof(src), "%s/%s", from, names[i]);
        snprintf(dst, sizeof(dst), "%s/%s", to, names[i]);
        if (isdir[i]) {
            ok = CopyDirRec(src, dst);
        } else {
            wchar_t *ws = apk_utf8_to_wide(src);
            wchar_t *wd = apk_utf8_to_wide(dst);
            ok = ws && wd && CopyFileW(ws, wd, FALSE);
            free(ws);
            free(wd);
        }
    }
    free(names);
    free(isdir);
    return ok;
}

/* procura um arquivo por nome dentro de uma pasta (recursivo)
   listagens no HEAP para não estourar a pilha em árvores profundas */
static BOOL FindFileRec(const char *dir, const char *name, char *out, size_t sz, int depth)
{
    if (depth > 8) return FALSE;
    char (*names)[APK_NAME_LEN] = (char (*)[APK_NAME_LEN])
        malloc(APK_MAX_LISTDIR * APK_NAME_LEN);
    int *isdir = (int *)malloc(APK_MAX_LISTDIR * sizeof(int));
    if (!names || !isdir) { free(names); free(isdir); return FALSE; }
    int n = apk_list_dir(dir, names, isdir, APK_MAX_LISTDIR);
    int i;
    BOOL found = FALSE;
    for (i = 0; i < n && !found; i++) {
        char full[APK_PATH_LEN];
        snprintf(full, sizeof(full), "%s/%s", dir, names[i]);
        if (isdir[i]) {
            found = FindFileRec(full, name, out, sz, depth + 1);
        } else if (_stricmp(names[i], name) == 0) {
            snprintf(out, sz, "%s", full);
            found = TRUE;
        }
    }
    free(names);
    free(isdir);
    return found;
}

/* procura o arquivo zip mais recente do emulador no XML do repositório */
static BOOL ResolveLatestEmulatorUrl(char *outUrl, size_t sz)
{
    char *xml = HttpGetToMemory(
        L"https://dl.google.com/android/repository/repository2-3.xml", NULL);
    if (!xml) return FALSE;
    const char *best = NULL;
    unsigned bestNum = 0;
    const char *p = xml;
    while ((p = strstr(p, "emulator-windows_x64-")) != NULL) {
        unsigned num = 0;
        const char *q = p + strlen("emulator-windows_x64-");
        BOOL any = FALSE;
        while (*q >= '0' && *q <= '9') { num = num * 10 + (unsigned)(*q - '0'); q++; any = TRUE; }
        if (any && strncmp(q, ".zip", 4) == 0 && num > bestNum) {
            bestNum = num;
            best = p;
        }
        p = q;
    }
    if (best) {
        unsigned len = 0;
        const char *q = best;
        while (*q && *q != '"' && *q != '<' && *q != '\'' && len < 127) { q++; len++; }
        if (len < 120 && snprintf(outUrl, sz, "%.*s", (int)len, best) > 0) {
            free(xml);
            return TRUE;
        }
    }
    free(xml);
    return FALSE;
}

/* resolve a URL da imagem de sistema (marcador parametrizável) */
static BOOL ResolveSysImgUrl(const char *marker, char *outUrl, size_t sz)
{
    char *xml = HttpGetToMemory(
        L"https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml", NULL);
    if (!xml) return FALSE;
    BOOL ok = FALSE;
    const char *p = strstr(xml, marker);
    if (p) {
        const char *u = strstr(p, "<url>");
        if (u && u < p + 20000) {
            u += 5;
            const char *e = strchr(u, '<');
            if (e && e > u && (size_t)(e - u) < 128) {
                snprintf(outUrl, sz,
                         "https://dl.google.com/android/repository/sys-img/google_apis/%.*s",
                         (int)(e - u), u);
                ok = TRUE;
            }
        }
    }
    free(xml);
    return ok;
}

static void DelFile(const char *p)
{
    wchar_t *w = apk_utf8_to_wide(p);
    if (w) { DeleteFileW(w); free(w); }
}

static BOOL MoveDirTo(const char *from, const char *to)
{
    wchar_t *wf = apk_utf8_to_wide(from);
    wchar_t *wt = apk_utf8_to_wide(to);
    BOOL ok = FALSE;
    if (wf && wt) {
        ok = MoveFileExW(wf, wt, MOVEFILE_WRITE_THROUGH);
        if (!ok) { if (apk_path_exists(to)) ok = TRUE; }
    }
    free(wf);
    free(wt);
    return ok;
}

/* garante os componentes do runtime; full=FALSE baixa só o adb */
static BOOL EnsureRuntime(BOOL full)
{
    char zPath[APK_PATH_LEN];
    char tmpDir[APK_PATH_LEN];
    wchar_t wUrl[768];

    snprintf(g_rtRoot, sizeof(g_rtRoot), "%s/runtime", g_dataDir);
    apk_mkdirs(g_rtRoot);

    /* --- platform-tools (adb) --- */
    snprintf(g_rtAdb, sizeof(g_rtAdb), "%s/platform-tools/adb.exe", g_rtRoot);
    if (!apk_path_exists(g_rtAdb)) {
        RunLogF(L"Baixando componentes de execução (platform-tools, ~8 MB)...");
        snprintf(zPath, sizeof(zPath), "%s/platform-tools.zip", g_rtRoot);
        wcscpy(wUrl, L"https://dl.google.com/android/repository/platform-tools-latest-windows.zip");
        if (!DownloadToFile(wUrl, zPath, "platform-tools")) {
            RunLogF(L"Falha ao baixar os componentes de execução.");
            return FALSE;
        }
        RunLogF(L"Preparando componentes...");
        if (!ExtractZipDir(zPath, g_rtRoot)) { DelFile(zPath); return FALSE; }
        DelFile(zPath);
    }
    if (!apk_path_exists(g_rtAdb)) {
        char found[APK_PATH_LEN];
        if (FindFileRec(g_rtRoot, "adb.exe", found, sizeof(found), 0))
            snprintf(g_rtAdb, sizeof(g_rtAdb), "%s", found);
        else { RunLogF(L"Componentes de execução incompletos."); return FALSE; }
    }
    if (!full) return TRUE;

    /* --- emulador --- */
    RunLogF(L"Verificando emulador Android integrado...");
    if (!FindFileRec(g_rtRoot, "emulator.exe", g_rtEmu, sizeof(g_rtEmu), 0)) {
        char emuUrl[256];
        RunLogF(L"Consultando a versão mais recente do emulador...");
        if (!ResolveLatestEmulatorUrl(emuUrl, sizeof(emuUrl))) {
            /* fallback estático */
            snprintf(emuUrl, sizeof(emuUrl), "emulator-windows_x64-17187113.zip");
        }
        RunLogF(L"Baixando emulador Android (~270 MB) — apenas na primeira vez...");
        snprintf(zPath, sizeof(zPath), "%s/emulator.zip", g_rtRoot);
        _snwprintf(wUrl, 767,
                   L"https://dl.google.com/android/repository/%hs", emuUrl);
        wUrl[767] = 0;
        if (!DownloadToFile(wUrl, zPath, "emulador")) {
            RunLogF(L"Falha ao baixar o emulador.");
            return FALSE;
        }
        snprintf(tmpDir, sizeof(tmpDir), "%s/emulator", g_rtRoot);
        apk_mkdirs(tmpDir);
        RunLogF(L"Preparando emulador (pode levar alguns minutos)...");
        if (!ExtractZipDir(zPath, tmpDir)) { DelFile(zPath); return FALSE; }
        DelFile(zPath);
        if (!FindFileRec(tmpDir, "emulator.exe", g_rtEmu, sizeof(g_rtEmu), 0)) {
            RunLogF(L"Emulador inválido após a preparação.");
            return FALSE;
        }
    }

    /* --- imagem de sistema: escolhida no início da execução
           (x86_64 com aceleração, ARM sem aceleração) — ver EnsureSysImg --- */

    /* --- scrcpy (janela do aplicativo) --- */
    RunLogF(L"Verificando o espelhador de tela...");
    if (!FindFileRec(g_rtRoot, "scrcpy.exe", g_rtScr, sizeof(g_rtScr), 0)) {
        RunLogF(L"Baixando espelhador de tela (~35 MB)...");
        snprintf(zPath, sizeof(zPath), "%s/scrcpy.zip", g_rtRoot);
        wcscpy(wUrl, L"https://github.com/Genymobile/scrcpy/releases/download/v2.7/scrcpy-win64-v2.7.zip");
        if (!DownloadToFile(wUrl, zPath, "espelhador")) {
            RunLogF(L"Falha ao baixar o espelhador de tela.");
            return FALSE;
        }
        snprintf(tmpDir, sizeof(tmpDir), "%s/scrcpy", g_rtRoot);
        apk_mkdirs(tmpDir);
        if (!ExtractZipDir(zPath, tmpDir)) { DelFile(zPath); return FALSE; }
        DelFile(zPath);
        if (!FindFileRec(tmpDir, "scrcpy.exe", g_rtScr, sizeof(g_rtScr), 0)) {
            RunLogF(L"Espelhador inválido após a preparação.");
            return FALSE;
        }
    }
    return TRUE;
}

/* garante uma imagem de sistema (api/abi) no lugar certo;
   marker = caminho do pacote nos metadados oficiais do Google        */
static BOOL EnsureSysImg(const char *api, const char *abi, const char *marker)
{
    (void)marker;
    char zPath[APK_PATH_LEN];
    char tmpDir[APK_PATH_LEN];
    wchar_t wUrl[768];

    snprintf(g_rtImgDir, sizeof(g_rtImgDir),
             "%s/system-images/android-%hs/google_apis/%hs", g_rtRoot, api, abi);
    {
        char check[APK_PATH_LEN];
        snprintf(check, sizeof(check), "%s/system.img", g_rtImgDir);
        if (apk_path_exists(check)) return TRUE;      /* já preparada */
    }

    char foundSys[APK_PATH_LEN] = { 0 };
    snprintf(tmpDir, sizeof(tmpDir), "%s/sysimg_extract", g_rtRoot);

    /* 1) aproveita extração de tentativa anterior (economiza ~1,4 GB) */
    if (apk_path_exists(tmpDir) &&
        FindFileRec(tmpDir, "system.img", foundSys, sizeof(foundSys), 0)) {
        RunLogF(L"Imagem de sistema já extraída de uma tentativa anterior — aproveitando...");
    } else {
        char imgUrl[512];
        char mk[128];
        snprintf(mk, sizeof(mk), "system-images;android-%hs;google_apis;%hs", api, abi);
        RunLogF(L"Consultando a imagem de sistema Android %hs (%hs)...", api, abi);
        if (!ResolveSysImgUrl(mk, imgUrl, sizeof(imgUrl))) {
            /* fallbacks estáticos validados */
            if (strcmp(abi, "x86_64") == 0)
                snprintf(imgUrl, sizeof(imgUrl), "https://dl.google.com/android/repository/sys-img/google_apis/x86_64-31_r14.zip");
            else
                snprintf(imgUrl, sizeof(imgUrl), "https://dl.google.com/android/repository/sys-img/google_apis/arm64-v8a-30_r16.zip");
        }
        RunLogF(L"Baixando imagem de sistema Android %hs — apenas na primeira vez, aguarde...", api);
        snprintf(zPath, sizeof(zPath), "%s/sysimg.zip", g_rtRoot);
        _snwprintf(wUrl, 767, L"%hs", imgUrl);
        wUrl[767] = 0;
        if (!DownloadToFile(wUrl, zPath, "imagem de sistema")) {
            RunLogF(L"Falha ao baixar a imagem de sistema.");
            SetFailReason("Download da imagem de sistema Android %hs falhou (URL: %hs).", api, imgUrl);
            return FALSE;
        }
        RunLogF(L"Preparando imagem de sistema (pode levar alguns minutos)...");
        apk_rmtree(tmpDir);
        apk_mkdirs(tmpDir);
        if (!ExtractZipDir(zPath, tmpDir)) {
            DelFile(zPath);
            SetFailReason("Extração da imagem de sistema falhou (arquivo corrompido?).");
            return FALSE;
        }
        DelFile(zPath);
        if (!FindFileRec(tmpDir, "system.img", foundSys, sizeof(foundSys), 0)) {
            SetFailReason("Imagem de sistema não contém system.img (pacote inválido).");
            RunLogF(L"Imagem de sistema inválida após a preparação.");
            return FALSE;
        }
    }

    /* 2) organiza na estrutura esperada pelo emulador
          (o zip traz <abi>/ na raiz; MoveFileEx NÃO cria pastas
           intermediárias — criamos todas antes)                    */
    {
        char parent[APK_PATH_LEN];
        snprintf(parent, sizeof(parent), "%s", foundSys);
        {
            char *slash = strrchr(parent, '/');
            if (slash) *slash = 0;
        }
        if (_stricmp(parent, g_rtImgDir) != 0) {
            char targetParent[APK_PATH_LEN];
            snprintf(targetParent, sizeof(targetParent), "%s", g_rtImgDir);
            {
                char *slash = strrchr(targetParent, '/');
                if (slash) *slash = 0;
            }
            apk_mkdirs(targetParent);
            if (apk_path_exists(g_rtImgDir))
                apk_rmtree(g_rtImgDir);
            if (!MoveDirTo(parent, g_rtImgDir)) {
                LogFW(L"EnsureSysImg: MoveFileEx falhou; tentando cópia recursiva...");
                if (!CopyDirRec(parent, g_rtImgDir)) {
                    RunLogF(L"Não consegui organizar a imagem de sistema.");
                    SetFailReason("Não consegui mover/copiar a imagem (%hs -> %hs). Verifique permissões/antivírus.",
                                  parent, g_rtImgDir);
                    return FALSE;
                }
                apk_rmtree(parent);
            }
        }
        apk_rmtree(tmpDir);
        RunLogF(L"Imagem de sistema Android %hs (%hs) organizada com sucesso!", api, abi);
    }
    return TRUE;
}

static void DelFile2(const char *dir, const char *name)
{
    char full[APK_PATH_LEN];
    snprintf(full, sizeof(full), "%s/%s", dir, name);
    DelFile(full);
}

/* cria os arquivos do AVD (máquina virtual Android) sem ferramentas extras */
static BOOL WriteAvdFiles(int memMB, int cores, const char *gpuMode,
                          const char *api, const char *abi)
{
    char avdHome[APK_PATH_LEN], avdDir[APK_PATH_LEN];
    snprintf(avdHome, sizeof(avdHome), "%s/avd", g_rtRoot);
    snprintf(avdDir,  sizeof(avdDir),  "%s/APKQT.avd", avdHome);
    apk_mkdirs(avdDir);

    /* remove travas de execuções anteriores */
    {
        char names[APK_MAX_LISTDIR][APK_NAME_LEN];
        int isdir[APK_MAX_LISTDIR];
        int n = apk_list_dir(avdDir, names, isdir, APK_MAX_LISTDIR);
        int i;
        for (i = 0; i < n; i++)
            if (!isdir[i] && strstr(names[i], ".lock"))
                DelFile2(avdDir, names[i]);
    }

    char path[APK_PATH_LEN];
    FILE *f;

    snprintf(path, sizeof(path), "%s/config.ini", avdDir);
    f = apk_fopen_utf8(path, "w");
    if (!f) return FALSE;
    fprintf(f,
        "avd.ini.encoding=UTF-8\n"
        "image.sysdir.1=system-images\\android-%hs\\google_apis\\%hs\\\n"
        "image.tagId=google_apis\n"
        "hw.cpu.arch=%hs\n"
        "hw.cpu.ncore=%d\n"
        "hw.ramSize=%d\n"
        "disk.dataPartition.size=4G\n"
        "hw.gpu.enabled=yes\n"
        "hw.gpu.mode=%s\n"
        "hw.keyboard=yes\n"
        "hw.audioInput=no\n"
        "fastboot.forceColdBoot=yes\n",
        api, abi, abi, cores, memMB, gpuMode);
    fclose(f);

    snprintf(path, sizeof(path), "%s/APKQT.ini", avdHome);
    f = apk_fopen_utf8(path, "w");
    if (!f) return FALSE;
    {
        char abs[APK_PATH_LEN];
        snprintf(abs, sizeof(abs), "%s", avdDir);
        {
            char *p;
            for (p = abs; *p; p++) if (*p == '/') *p = '\\';
        }
        fprintf(f,
            "avd.ini.encoding=UTF-8\n"
            "path=%s\n"
            "path.rel=avd\\APKQT.avd\n"
            "target=android-%hs\n",
            abs, api);
    }
    fclose(f);
    return TRUE;
}

/* inicia o emulador invisível e abre a JANELA DO APLICATIVO no PC
   com detecção de aceleração e captura da saída do emulador        */
static HANDLE g_emuProc = NULL;
static HANDLE g_emuRead = NULL;
static char   g_emuTail[8192];
static DWORD  g_emuTailLen = 0;

static void PumpEmuOut(void)
{
    if (!g_emuRead) return;
    DWORD avail = 0;
    while (PeekNamedPipe(g_emuRead, NULL, 0, NULL, &avail, NULL) && avail > 0) {
        char tmp[2048];
        DWORD n = 0;
        if (!ReadFile(g_emuRead, tmp, sizeof(tmp) - 1, &n, NULL) || n == 0) break;
        tmp[n] = 0;
        /* guarda o final (mais recente) */
        DWORD keep = n;
        if (keep > sizeof(g_emuTail) - 1 - g_emuTailLen) {
            /* compacta: mantém as últimas 4096 bytes */
            DWORD tailKeep = 4096;
            if (g_emuTailLen > tailKeep) {
                memmove(g_emuTail, g_emuTail + g_emuTailLen - tailKeep, tailKeep);
                g_emuTailLen = tailKeep;
            }
        }
        if (g_emuTailLen + keep > sizeof(g_emuTail) - 1)
            keep = sizeof(g_emuTail) - 1 - g_emuTailLen;
        memcpy(g_emuTail + g_emuTailLen, tmp, keep);
        g_emuTailLen += keep;
        g_emuTail[g_emuTailLen] = 0;
    }
}

static DWORD WINAPI DrainEmuThread(LPVOID p)
{
    (void)p;
    for (;;) {
        DWORD n = 0;
        char tmp[4096];
        if (!g_emuRead) break;
        if (!ReadFile(g_emuRead, tmp, sizeof(tmp), &n, NULL) || n == 0) break;
    }
    return 0;
}

static BOOL EmuAlive(void)
{
    if (!g_emuProc) return FALSE;
    DWORD ec = 0;
    if (GetExitCodeProcess(g_emuProc, &ec) && ec != STILL_ACTIVE) return FALSE;
    return TRUE;
}

static BOOL RunManagedRuntime(const char *apk, const char *pkg, const char *appName)
{
    /* --- aceleração de hardware disponível? --- */
    BOOL accel = FALSE;
    {
        wchar_t wEmu[APK_PATH_LEN];
        wchar_t *w = apk_utf8_to_wide(g_rtEmu);
        if (!w) { SetFailReason("Memória insuficiente."); return FALSE; }
        lstrcpynW(wEmu, w, APK_PATH_LEN);
        free(w);
        wchar_t cmd[APK_PATH_LEN + 64];
        _snwprintf(cmd, APK_PATH_LEN + 63, L"\"%s\" -accel-check", wEmu);
        DWORD ec = 0;
        char *o = RunCapture(cmd, &ec, NORMAL_PRIORITY_CLASS, 90000);
        RunLogF(L"Verificando a aceleração de hardware do processador...");
        LogFW(L"accel-check (exit=%u): %hs", (unsigned)ec, o ? o : "(sem saída)");
        accel = (o != NULL && ec == 0);
        free(o);
    }
    const char *api = accel ? "31" : "30";
    const char *abi = accel ? "x86_64" : "arm64-v8a";

    if (accel) {
        RunLogF(L"Virtualização de hardware DISPONÍVEL — usando Android 12 (x86_64, rápido).");
    } else {
        RunLogF(L"Virtualização de hardware NÃO DISPONÍVEL neste PC (VT-x/VT-d desativada na BIOS ou ausente).");
        RunLogF(L"Usando Android 10 (ARM) por emulação de software — funciona em qualquer PC, só é mais lento.");
    }

    int memMB = 2048;
    if (g_hwRamBytes) {
        uint64_t mb = g_hwRamBytes * (uint64_t)g_ramPct / 100 / (1024 * 1024);
        mb /= 2;
        if (mb < 1024) mb = 1024;
        if (mb > 4096) mb = 4096;
        memMB = (int)mb;
    }
    int cores = (int)(g_hwThreads ? g_hwThreads / 2 : 2);
    if (cores < 2) cores = 2;
    if (cores > (accel ? 4 : 2)) cores = accel ? 4 : 2;
    const char *gpuMode = (accel && g_hwGpuDedicated && g_gpuOn) ? "host" : "swiftshader_indirect";

    RunLogF(L"Configurando a máquina virtual Android (RAM %d MB, %d núcleos, GPU %hs)...",
            memMB, cores,
            strcmp(gpuMode, "host") == 0 ? "dedicada" : "compatível");
    if (!WriteAvdFiles(memMB, cores, gpuMode, api, abi)) {
        SetFailReason("Falha ao gravar os arquivos da máquina virtual (disco/permissão).");
        RunLogF(L"Falha ao configurar a máquina virtual.");
        return FALSE;
    }
    LogFW(L"RunManagedRuntime: AVD criado (android-%hs %hs), configurando variáveis...", api, abi);

    {
        wchar_t wRt[APK_PATH_LEN], wAvd[APK_PATH_LEN], wAd[APK_PATH_LEN];
        wchar_t *w = apk_utf8_to_wide(g_rtRoot);
        if (!w) return FALSE;
        lstrcpynW(wRt, w, APK_PATH_LEN);
        free(w);
        w = apk_utf8_to_wide(avdHomeStr());
        if (!w) return FALSE;
        lstrcpynW(wAvd, w, APK_PATH_LEN);
        free(w);
        w = apk_utf8_to_wide(g_rtAdb);
        if (!w) return FALSE;
        lstrcpynW(wAd, w, APK_PATH_LEN);
        free(w);
        SetEnvironmentVariableW(L"ANDROID_AVD_HOME", wAvd);
        SetEnvironmentVariableW(L"ANDROID_SDK_ROOT", wRt);
        SetEnvironmentVariableW(L"ADB", wAd);
    }

    /* garante a imagem de sistema escolhida */
    {
        char marker[128];
        snprintf(marker, sizeof(marker), "system-images;android-%hs;google_apis;%hs", api, abi);
        if (!EnsureSysImg(api, abi, marker)) return FALSE;   /* motivo já definido */
    }

    /* emulador invisível com captura de saída */
    RunLogF(L"Iniciando o ambiente Android (a primeira vez pode levar alguns minutos)...");
    {
        wchar_t wEmu[APK_PATH_LEN], cmd[APK_PATH_LEN + 384];
        wchar_t *w = apk_utf8_to_wide(g_rtEmu);
        if (!w) return FALSE;
        lstrcpynW(wEmu, w, APK_PATH_LEN);
        free(w);

        SECURITY_ATTRIBUTES sa;
        sa.nLength = sizeof(sa);
        sa.bInheritHandle = TRUE;
        sa.lpSecurityDescriptor = NULL;
        HANDLE outR = NULL, outW = NULL;
        if (!CreatePipe(&outR, &outW, &sa, 0)) {
            SetFailReason("Falha ao criar pipe de captura do emulador (erro %u).", (unsigned)GetLastError());
            return FALSE;
        }
        SetHandleInformation(outR, HANDLE_FLAG_INHERIT, 0);

        STARTUPINFOW si;
        PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof(si));
        memset(&pi, 0, sizeof(pi));
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;
        si.hStdOutput = outW;
        si.hStdError  = outW;
        _snwprintf(cmd, APK_PATH_LEN + 383,
                   L"\"%s\" -avd APKQT -no-window -no-audio -no-boot-anim -no-snapshot "
                   L"-gpu %hs -memory %d -cores %d",
                   wEmu, gpuMode, memMB, cores);
        cmd[APK_PATH_LEN + 383] = 0;
        if (!CreateProcessW(NULL, cmd, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
            LogFW(L"RunManagedRuntime: CreateProcessW do emulador falhou (erro %u)",
                  (unsigned)GetLastError());
            SetFailReason("Não consegui iniciar o emulador (erro %u).", (unsigned)GetLastError());
            CloseHandle(outR);
            CloseHandle(outW);
            RunLogF(L"Falha ao iniciar o ambiente Android.");
            return FALSE;
        }
        CloseHandle(pi.hThread);
        CloseHandle(outW);
        g_emuProc = pi.hProcess;
        g_emuRead = outR;
        g_emuTailLen = 0;
        g_emuTail[0] = 0;
        ApplyPerfToProcess(pi.hProcess);
        LogFW(L"RunManagedRuntime: emulador iniciado (PID %u)", (unsigned)pi.dwProcessId);
        {
            HANDLE dth = CreateThread(NULL, 0, DrainEmuThread, NULL, 0, NULL);
            if (dth) CloseHandle(dth);
        }
    }
    snprintf(g_runEnv, sizeof(g_runEnv), "Runtime Android integrado");

    /* aguarda o Android subir (fail-fast se o emulador morrer) */
    wchar_t adbBase[APK_PATH_LEN + 32];
    {
        wchar_t *w = apk_utf8_to_wide(g_rtAdb);
        if (!w) return FALSE;
        lstrcpynW(adbBase, w, APK_PATH_LEN + 31);
        free(w);
    }
    RunLogF(L"Aguardando o Android iniciar...");
    wchar_t cmd[APK_PATH_LEN + 384];
    _snwprintf(cmd, APK_PATH_LEN + 383, L"%s start-server", adbBase);
    {
        char *o = RunCapture(cmd, NULL, NORMAL_PRIORITY_CLASS, 60000);
        free(o);
    }
    _snwprintf(cmd, APK_PATH_LEN + 383, L"%s wait-for-device", adbBase);
    {
        char *o = RunCapture(cmd, NULL, NORMAL_PRIORITY_CLASS,
                             strcmp(abi, "arm64-v8a") == 0 ? 1500000 : 400000);
        free(o);
    }
    BOOL booted = FALSE;
    int tent, maxTent = strcmp(abi, "arm64-v8a") == 0 ? 300 : 70;
    for (tent = 0; tent < maxTent && !booted; tent++) {
        Sleep(strcmp(abi, "arm64-v8a") == 0 ? 10000 : 5000);
        PumpEmuOut();
        if (!EmuAlive()) {
            SetFailReason("O emulador fechou sozinho. Saída dele:\n%hs", g_emuTail);
            RunLogF(L"O ambiente Android fechou inesperadamente.");
            RunLogF(L"%hs", g_emuTail);
            return FALSE;
        }
        _snwprintf(cmd, APK_PATH_LEN + 383, L"%s shell getprop sys.boot_completed", adbBase);
        char *o = RunCapture(cmd, NULL, NORMAL_PRIORITY_CLASS, 20000);
        if (o && strstr(o, "1")) booted = TRUE;
        free(o);
        if (tent == 6)  RunLogF(L"Preparando o Android pela primeira vez... quase lá.");
        if (tent == 14) RunLogF(L"Otimizando aplicativos do sistema (só na primeira vez)...");
        if (strcmp(abi, "arm64-v8a") == 0 && (tent % 18) == 12) {
            int mins = tent * 10 / 60;
            RunLogF(L"Emulando ARM por software (sem virtualização)... %d min decorridos. "
                    L"A primeira inicialização é a mais lenta.", mins);
        }
    }
    if (!booted) {
        PumpEmuOut();
        if (!EmuAlive())
            SetFailReason("O emulador fechou sozinho. Saída dele:\n%hs", g_emuTail);
        else
            SetFailReason("O Android não terminou de iniciar em %d minutos.\nÚltima saída do emulador:\n%hs",
                          strcmp(abi, "arm64-v8a") == 0 ? 50 : 6, g_emuTail);
        RunLogF(L"O ambiente Android não terminou de iniciar.");
        return FALSE;
    }
    RunLogF(L"Android iniciado! Instalando o aplicativo...");
    LogFW(L"RunManagedRuntime: Android bootado, instalando APK...");

    /* descobre o serial do ambiente para o espelhador */
    char dev[96] = { 0 };
    AdbDevices(g_rtAdb, dev, sizeof(dev));

    /* instala o APK */
    {
        wchar_t *w = apk_utf8_to_wide(apk);
        if (!w) return FALSE;
        _snwprintf(cmd, APK_PATH_LEN + 383, L"%s install -r \"%s\"", adbBase, w);
        free(w);
    }
    DWORD ec = 0;
    char *out = RunCapture(cmd, &ec, NORMAL_PRIORITY_CLASS, 900000);
    BOOL instOk = out && strstr(out, "Success");
    free(out);
    if (!instOk) {
        RunLogF(L"Falha ao instalar o aplicativo no Android.");
        LogFW(L"RunManagedRuntime: instalação falhou (exit=%u)", (unsigned)ec);
        SetFailReason("O Android recusou a instalação do APK (exit %u). APKs ARM64 "
                      "precisam do Android 5+; verifique se o arquivo é válido.", (unsigned)ec);
        return FALSE;
    }
    RunLogF(L"Aplicativo instalado! Abrindo a janela do aplicativo...");
    LogFW(L"RunManagedRuntime: APK instalado, iniciando janela do app (scrcpy)...");

    /* janela do aplicativo (scrcpy: mostra SOMENTE o app) */
    {
        wchar_t wScr[APK_PATH_LEN];
        wchar_t *w = apk_utf8_to_wide(g_rtScr);
        if (!w) return FALSE;
        lstrcpynW(wScr, w, APK_PATH_LEN);
        free(w);
        {
            char sel[128];
            if (dev[0])
                snprintf(sel, sizeof(sel), "--serial=%hs ", dev);
            else
                sel[0] = 0;
            _snwprintf(cmd, APK_PATH_LEN + 383,
                       L"\"%s\" %hs--start-app=%hs --window-title \"%hs (APK Quick Tester)\" "
                       L"--max-size 1280 --video-bit-rate 8M --max-fps 60",
                       wScr, sel, pkg, appName);
        }
        cmd[APK_PATH_LEN + 383] = 0;
        STARTUPINFOW si;
        PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof(si));
        memset(&pi, 0, sizeof(pi));
        si.cb = sizeof(si);
        if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
            LogFW(L"RunManagedRuntime: scrcpy CreateProcessW falhou (erro %u)",
                  (unsigned)GetLastError());
            SetFailReason("Não consegui abrir a janela do aplicativo (erro %u).", (unsigned)GetLastError());
            RunLogF(L"Não consegui abrir a janela do aplicativo.");
            return FALSE;
        }
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        LogFW(L"RunManagedRuntime: janela do app aberta (PID %u)", (unsigned)pi.dwProcessId);
    }
    return TRUE;
}

/* pasta dos AVDs (usada também pelo RunManagedRuntime) */
static const char *avdHomeStr(void)
{
    static char s[APK_PATH_LEN];
    snprintf(s, sizeof(s), "%s/avd", g_rtRoot);
    return s;
}

/* ------------------------------------------------------------------ */
/* thread principal de execução (Parte 5 v2)                           */
/* ------------------------------------------------------------------ */
static DWORD WINAPI RunThread(LPVOID p)
{
    char *apk = (char *)p;                    /* alocado no WM_COMMAND; liberado aqui */
    char pkg[APK_NAME_LEN] = { 0 };
    char appName[APK_NAME_LEN] = { 0 };
    BaseFileName(apk, appName, sizeof(appName));

    RunLogF(L"Preparando a execução de \"%hs\"...", appName);
    BOOL havePkg = ApkGetPackageName(apk, pkg, sizeof(pkg));
    if (havePkg) {
        snprintf(g_runPkg, sizeof(g_runPkg), "%s", pkg);
        RunLogF(L"Pacote do aplicativo: %hs", pkg);
    } else {
        g_runPkg[0] = 0;
        snprintf(pkg, sizeof(pkg), "br.apkqt.desconhecido");
        RunLogF(L"Não li o nome do pacote (o APK será instalado mesmo assim).");
    }
    RunLogF(L"Preferências da ABA 4 aplicadas: RAM %d%%, prioridade de CPU %hs, GPU %hs.",
            g_ramPct,
            g_prioSel == 0 ? "baixa" : g_prioSel == 2 ? "alta" : "normal",
            g_gpuOn ? "ativada" : "desativada");

    /* 1) emulador Android já instalado no PC? (sem download) */
    EmuInfo emu;
    if (FindEmulator(&emu)) {
        RunLogF(L"Ambiente Android encontrado: %hs — iniciando com o APK...", emu.name);
        LaunchEmulatorWithApk(&emu, apk);
        snprintf(g_runEnv, sizeof(g_runEnv), "%s", emu.name);

        /* tenta instalar/abrir direto se tivermos o componente de execução */
        BOOL haveAdb = apk_path_exists(g_rtAdb) || FindAdb(g_rtAdb, sizeof(g_rtAdb));
        if (!haveAdb) {
            RunLogF(L"Baixando componentes de execução (~8 MB) para abrir o app direto...");
            haveAdb = EnsureRuntime(FALSE);
        }
        if (haveAdb) {
            char dev[96] = { 0 };
            BOOL haveDev = FALSE;
            RunLogF(L"Aguardando o ambiente ficar pronto...");
            static const int ports[] = { 5555, 5556, 62001, 62025, 21503, 7555, 16384, 5855 };
            int tent, i;
            for (tent = 0; tent < 16 && !haveDev; tent++) {
                Sleep(2500);
                for (i = 0; i < 8 && !haveDev; i++) {
                    AdbConnect(g_rtAdb, ports[i]);
                    haveDev = AdbDevices(g_rtAdb, dev, sizeof(dev));
                }
            }
            if (haveDev) {
                RunAdbInstallAndLaunch(g_rtAdb, dev, apk, havePkg);
                free(apk);
                return 0;
            }
        }
        RunLogF(L"APK entregue ao %hs — se ele não abrir sozinho, o APK já está instalado.",
                emu.name);
        PostMessageW(g_hwnd, WM_APP_RUN_OK, 0, 0);
        free(apk);
        return 0;
    }

    /* 2) runtime Android integrado: baixado e gerenciado pelo programa */
    RunLogF(L"Nenhum ambiente Android instalado. Preparando o runtime integrado...");
    RunLogF(L"(o download de ~1,7 GB acontece apenas na primeira vez)");
    if (!EnsureRuntime(TRUE)) {
        PostMessageW(g_hwnd, WM_APP_RUN_FAIL, 1, 0);
        free(apk);
        return 0;
    }
    RunLogF(L"Runtime Android pronto!");

    LogFW(L"RunThread: criando máquina virtual...");
    if (RunManagedRuntime(apk, pkg, appName)) {
        RunLogF(L"Aplicativo Android em execução numa janela própria do Windows!");
        PostMessageW(g_hwnd, WM_APP_RUN_OK, 1, 0);
    } else {
        PostMessageW(g_hwnd, WM_APP_RUN_FAIL, 1, 0);   /* wp=1: mostra o motivo real */
    }
    free(apk);
    return 0;
}

/* ------------------------------------------------------------------ */
/* janela principal                                                    */
/* ------------------------------------------------------------------ */
static LRESULT CALLBACK MainProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_CREATE: {
        g_hwnd = hwnd;
        g_font      = MakeFont(13, FW_NORMAL,   FALSE);
        g_fontSmall = MakeFont(11, FW_NORMAL,   FALSE);
        g_fontH     = MakeFont(15, FW_SEMIBOLD, FALSE);
        g_fontBtn   = MakeFont(14, FW_SEMIBOLD, FALSE);
        g_fontDrop  = MakeFont(16, FW_SEMIBOLD, FALSE);
        g_fontDrop2 = MakeFont(11, FW_NORMAL,   FALSE);
        g_fontTabSel= MakeFont(13, FW_SEMIBOLD, FALSE);

        BuildPaths();
        LogFW(L"Pasta de dados: %hs", g_dataDir);
        LoadSettings();
        LogFW(L"Configurações: tema=%d ram=%d%% prio=%d gpu=%d",
              g_themeId, g_ramPct, g_prioSel, g_gpuOn ? 1 : 0);
        if (g_themeId == THEME_IMAGE && !LoadBackgroundImageFromPath())
            g_themeId = THEME_LIGHT;
        DetectHardware();
        if (!g_hwGpuDedicated) g_gpuOn = FALSE;
        LogFW(L"Hardware: %hs (%u threads) | RAM %llu MB | GPU dedicada: %hs%hs",
              g_hwCpuName, (unsigned)g_hwThreads,
              (unsigned long long)(g_hwRamBytes / (1024 * 1024)),
              g_hwGpuDedicated ? "sim" : "não",
              g_hwGpuDedicated ? g_hwGpuName : "");
        ComputeThemeColors(g_themeId);
        BuildThemeBrushes();

        g_tab = CreateWindowW(WC_TABCONTROLW, NULL,
                              WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS,
                              0, 0, 10, 10, hwnd, (HMENU)0, NULL, NULL);
        SendMessageW(g_tab, WM_SETFONT, (WPARAM)g_font, TRUE);
        SetWindowSubclass(g_tab, TabProc, 1, 0);

        {
            int i;
            for (i = 0; i < 4; i++) {
                TCITEMW ti;
                memset(&ti, 0, sizeof(ti));
                ti.mask = TCIF_TEXT;
                ti.pszText = (LPWSTR)g_tabNames[i];
                TabCtrl_InsertItem(g_tab, i, &ti);
            }
        }

        /* ABA 1 */
        g_lblParte = MkStatic(hwnd, IDC_LBL_PARTE,
            L"Parte 5 de 5 — versão final: extrai, executa APKs, temas e desempenho", g_fontSmall);
        g_drop = CreateWindowW(L"APKQuickTesterDropArea", NULL,
                               WS_CHILD | WS_VISIBLE, 0, 0, 10, 10,
                               hwnd, (HMENU)(INT_PTR)IDC_DROP, NULL, NULL);
        DragAcceptFiles(g_drop, TRUE);
        DragAcceptFiles(hwnd, TRUE);
        g_btnIniciar = MkButton(hwnd, IDC_BTN_INICIAR, L"Iniciar", g_fontBtn);
        EnableWindow(g_btnIniciar, FALSE);
        g_lblStatus = MkStatic(hwnd, IDC_LBL_STATUS,
            L"Nenhum arquivo solto ainda. Arraste um APK para a área acima.", g_fontH);
        g_lblInfo = MkStatic(hwnd, IDC_LBL_INFO,
            L"Arraste um APK, aguarde a extração e clique em Iniciar — o app abre numa janela própria.", g_fontSmall);
        g_prog = CreateWindowW(PROGRESS_CLASSW, NULL,
                               WS_CHILD | PBS_SMOOTH, 0, 0, 10, 10,
                               hwnd, (HMENU)(INT_PTR)IDC_PROGRESS, NULL, NULL);

        /* ABA 2 */
        g_lblAppsTitle = MkStatic(hwnd, IDC_LBL_APPS_TITLE,
            L"Aplicativos Salvos (APKs já extraídos e guardados neste computador)", g_fontH);
        g_listApps = CreateWindowExW(0, WC_LISTVIEWW, NULL,
            WS_CHILD | WS_VISIBLE | LVS_REPORT | LVS_SINGLESEL | LVS_SHOWSELALWAYS | LVS_NOSORTHEADER,
            0, 0, 10, 10, hwnd, (HMENU)(INT_PTR)IDC_LIST_APPS, NULL, NULL);
        ListView_SetExtendedListViewStyle(g_listApps, LVS_EX_FULLROWSELECT | LVS_EX_GRIDLINES);
        SendMessageW(g_listApps, WM_SETFONT, (WPARAM)g_font, TRUE);
        g_lblEmpty = MkStatic(hwnd, IDC_LBL_EMPTY,
            L"Nenhum aplicativo salvo ainda.", g_font);
        g_btnRefresh = MkButton(hwnd, IDC_BTN_REFRESH, L"Atualizar lista", g_font);
        g_btnOpen    = MkButton(hwnd, IDC_BTN_OPEN,    L"Abrir pasta de dados", g_font);
        g_btnRemove  = MkButton(hwnd, IDC_BTN_REMOVE,  L"Remover selecionado", g_font);
        g_lblSavesTitle = MkStatic(hwnd, IDC_LBL_SAVES_TITLE,
            L"Saves de jogos/aplicativos", g_fontH);
        g_listSaves = CreateWindowW(L"ListBox", NULL,
            WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL | LBS_HASSTRINGS | LBS_NOINTEGRALHEIGHT,
            0, 0, 10, 10, hwnd, (HMENU)(INT_PTR)IDC_LIST_SAVES, NULL, NULL);
        SendMessageW(g_listSaves, WM_SETFONT, (WPARAM)g_font, TRUE);
        g_lblSavesNote = MkStatic(hwnd, IDC_LBL_SAVES_NOTE,
            L"Área reservada. Os saves aparecem aqui nas próximas partes.",
            g_fontSmall);

        /* ABA 3: Temas */
        g_lblTemaTitle = MkStatic(hwnd, IDC_LBL_TEMA_TITLE, L"Temas", g_fontH);
        g_lblTemaHint = MkStatic(hwnd, IDC_LBL_TEMA_HINT,
            L"Escolha a aparência do programa. A opção fica salva para as próximas vezes.",
            g_fontSmall);
        g_btnLight = MkButton(hwnd, IDC_BTN_LIGHT, L"\x2600  Tema Light (claro)", g_font);
        g_btnDark  = MkButton(hwnd, IDC_BTN_DARK,  L"\xD83C\xDF19  Tema Dark (escuro)", g_font);
        g_btnImg   = MkButton(hwnd, IDC_BTN_IMG,   L"\xD83D\xDFBC  Escolher imagem...", g_font);
        g_btnImgClear = MkButton(hwnd, IDC_BTN_IMGCLEAR, L"Remover imagem", g_font);
        g_lblImgPath = MkStatic(hwnd, IDC_LBL_IMGPATH,
            L"(nenhuma imagem selecionada)", g_fontSmall);
        g_btnColor = MkButton(hwnd, IDC_BTN_COLOR, L"\xD83C\xDFA8  Escolher cor...", g_font);
        g_lblColorVal = MkStatic(hwnd, IDC_LBL_COLORVAL, L"Cor atual:", g_fontSmall);
        g_lblTemaAtual = MkStatic(hwnd, IDC_LBL_TEMA_ATUAL, L"Tema atual:", g_font);

        /* ABA 4: Opções & Desempenho */
        g_lblHwTitle = MkStatic(hwnd, IDC_LBL_HW_TITLE,
            L"Hardware detectado neste computador", g_fontH);
        g_lblHwCpu = MkStatic(hwnd, IDC_LBL_HW_CPU, L"Processador: detectando...", g_font);
        g_lblHwRam = MkStatic(hwnd, IDC_LBL_HW_RAM, L"Memória RAM: detectando...", g_font);
        g_lblHwGpu = MkStatic(hwnd, IDC_LBL_HW_GPU, L"Placa de vídeo: detectando...", g_font);
        g_btnRescan = MkButton(hwnd, IDC_BTN_HW_RESCAN, L"Detectar novamente", g_font);

        g_lblRamTitle = MkStatic(hwnd, IDC_LBL_RAM_TITLE,
            L"\xD83E\xDDE0  Limite de consumo de memória RAM", g_fontH);
        g_sliderRam = CreateWindowW(TRACKBAR_CLASSW, NULL,
            WS_CHILD | WS_VISIBLE | TBS_HORZ | TBS_AUTOTICKS,
            0, 0, 10, 10, hwnd, (HMENU)(INT_PTR)IDC_SLIDER_RAM, NULL, NULL);
        SendMessageW(g_sliderRam, TBM_SETRANGEMIN, TRUE, 10);
        SendMessageW(g_sliderRam, TBM_SETRANGEMAX, TRUE, 100);
        SendMessageW(g_sliderRam, TBM_SETPAGESIZE, 0, 5);
        SendMessageW(g_sliderRam, TBM_SETLINESIZE, 0, 1);
        SendMessageW(g_sliderRam, TBM_SETPOS, TRUE, g_ramPct);
        g_lblRamVal = MkStatic(hwnd, IDC_LBL_RAM_VAL, L"", g_fontSmall);

        g_lblPrioTitle = MkStatic(hwnd, IDC_LBL_PRIO_TITLE,
            L"\x26A1  Prioridade de uso do processador", g_fontH);
        g_btnPrio0 = MkButton(hwnd, IDC_BTN_PRIO0, L"Baixa", g_font);
        g_btnPrio1 = MkButton(hwnd, IDC_BTN_PRIO1, L"Normal", g_font);
        g_btnPrio2 = MkButton(hwnd, IDC_BTN_PRIO2, L"Alta", g_font);

        g_lblGpuTitle = MkStatic(hwnd, IDC_LBL_GPU_TITLE,
            L"\xD83C\xDFAE  Aceleração por GPU", g_fontH);
        g_btnGpu = MkButton(hwnd, IDC_BTN_GPU, L"\xD83C\xDFAE  Aceleração por GPU", g_font);
        g_lblGpuNote = MkStatic(hwnd, IDC_LBL_GPU_NOTE, L"", g_font);
        g_lblOpNote = MkStatic(hwnd, IDC_LBL_OP_NOTE,
            L"As configurações de desempenho são salvas automaticamente.",
            g_fontSmall);

        LayoutAll();

        /* colunas da lista */
        {
            LVCOLUMNW c;
            memset(&c, 0, sizeof(c));
            c.mask = LVCF_TEXT | LVCF_WIDTH;
            c.cx = DPI(200); c.pszText = (LPWSTR)L"Nome";
            ListView_InsertColumn(g_listApps, 0, &c);
            c.cx = DPI(110); c.pszText = (LPWSTR)L"Tamanho";
            ListView_InsertColumn(g_listApps, 1, &c);
            c.cx = DPI(150); c.pszText = (LPWSTR)L"Extraído em";
            ListView_InsertColumn(g_listApps, 2, &c);
            c.cx = DPI(320); c.pszText = (LPWSTR)L"Caminho";
            ListView_InsertColumn(g_listApps, 3, &c);
        }
        {
            HWND hdr = ListView_GetHeader(g_listApps);
            int k;
            for (k = 0; k < 4; k++) {
                HDITEMW it;
                memset(&it, 0, sizeof(it));
                it.mask = HDI_FORMAT;
                Header_GetItem(hdr, k, &it);
                it.fmt |= HDF_OWNERDRAW;
                Header_SetItem(hdr, k, &it);
            }
        }
        SendMessageW(g_tab, TCM_SETCURSEL, 0, 0);

        RefreshHwLabels();
        RefreshRamLabel();
        RefreshPrioButtons();
        RefreshGpuButton();

        ApplyThemeToLists();
        UpdateThemeLabels();

        RefreshAppsList();
        RefreshSavesList();
        LogFW(L"Inicialização completa: %d aplicativo(s) salvo(s)", g_count);
        ShowTab(0);
        return 0;
    }

    case WM_NOTIFY: {
        NMHDR *nm = (NMHDR *)lp;
        if (nm->hwndFrom == g_tab && nm->code == TCN_SELCHANGE) {
            int idx = TabCtrl_GetCurSel(g_tab);
            ShowTab(idx);
            InvalidateRect(g_tab, NULL, TRUE);
        }
        break;
    }

    case WM_DROPFILES:
        HandleDrop((HDROP)wp);
        return 0;

    case WM_DRAWITEM: {
        const DRAWITEMSTRUCT *d = (const DRAWITEMSTRUCT *)lp;
        if (d->CtlType == ODT_BUTTON)    { PaintOwnerButton(d); return TRUE; }
        break;
    }

    case OCM_DRAWITEM:
        return PaintHeaderItem((const DRAWITEMSTRUCT *)lp) ? TRUE : 0;

    case WM_ERASEBKGND: {
        HDC dc = (HDC)wp;
        RECT rc;
        GetClientRect(hwnd, &rc);
        if (g_themeId == THEME_IMAGE && g_bgMemDC)
            PaintImagePortion(dc, 0, 0, rc.right, rc.bottom, 0, 0, rc.right, rc.bottom);
        else
            FillRect(dc, &rc, g_bgBrush);
        return 1;
    }

    case WM_HSCROLL:
        if ((HWND)lp == g_sliderRam) {
            int pos = (int)SendMessageW(g_sliderRam, TBM_GETPOS, 0, 0);
            if (pos < 10) pos = 10;
            if (pos > 100) pos = 100;
            g_ramPct = pos;
            RefreshRamLabel();
            SaveSettings();
        }
        return 0;

    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case IDC_BTN_INICIAR:
            if (!IsWindowEnabled(g_btnIniciar)) break;
            {
                /* caminho do APK salvo referente ao último extraído */
                char apkPath[APK_PATH_LEN] = { 0 };
                int i;
                for (i = 0; i < g_count; i++) {
                    if (strcmp(g_apps[i].folder, g_lastFolder) == 0) {
                        snprintf(apkPath, sizeof(apkPath), "%s", g_apps[i].apk_path);
                        break;
                    }
                }
                if (!apkPath[0] || !apk_path_exists(apkPath)) {
                    LogFW(L"Iniciar clicado sem APK válido (caminho vazio ou inexistente)");
                    MessageBoxW(hwnd,
                        L"Nenhum APK carregado nesta sessão.\n\n"
                        L"Arraste um APK para a área da ABA 1 e aguarde a extração "
                        L"para habilitar o botão Iniciar.",
                        L"APK Quick Tester", MB_ICONINFORMATION | MB_OK);
                    break;
                }
                LogFW(L"Iniciar clicado — APK: %hs", apkPath);
                if (InterlockedCompareExchange(&g_running, 1, 0) != 0) {
                    MessageBoxW(hwnd, L"Já existe uma execução em andamento.",
                                L"APK Quick Tester", MB_ICONINFORMATION | MB_OK);
                    break;
                }
                EnableWindow(g_btnIniciar, FALSE);
                SetTextF(g_lblStatus, L"Iniciando execução do APK...");
                SetTextF(g_lblInfo, L"Acompanhe o progresso nas mensagens abaixo.");
                char *copy = (char *)malloc(APK_PATH_LEN);
                if (!copy) { g_running = 0; EnableWindow(g_btnIniciar, TRUE); break; }
                memcpy(copy, apkPath, APK_PATH_LEN);
                /* stack de 16 MB: a execução usa rotinas recursivas de
                   pastas (emulador tem árvore profunda); o padrão de
                   1 MB provocava morte instantânea do processo         */
                HANDLE th = CreateThread(NULL, 16 * 1024 * 1024, RunThread, copy,
                                         STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
                if (th) {
                    CloseHandle(th);
                } else {
                    free(copy);
                    g_running = 0;
                    EnableWindow(g_btnIniciar, TRUE);
                    InvalidateRect(g_btnIniciar, NULL, TRUE);
                    MessageBoxW(hwnd, L"Não foi possível iniciar a execução.",
                                L"APK Quick Tester", MB_ICONERROR | MB_OK);
                }
            }
            break;
        case IDC_BTN_REFRESH:
            RefreshAppsList();
            RefreshSavesList();
            SetTextF(g_lblStatus, L"Lista atualizada: %d aplicativo(s) salvo(s).", g_count);
            break;
        case IDC_BTN_OPEN:
            {
                wchar_t *wd = apk_utf8_to_wide(g_dataDir);
                if (wd) {
                    HINSTANCE r = ShellExecuteW(hwnd, L"open", wd, NULL, NULL, SW_SHOWNORMAL);
                    if ((INT_PTR)r <= 32)
                        ShellExecuteW(hwnd, L"explore", wd, NULL, NULL, SW_SHOWNORMAL);
                    free(wd);
                }
            }
            break;
        case IDC_BTN_REMOVE:
            {
                int sel = (int)SendMessageW(g_listApps, LVM_GETNEXTITEM, (WPARAM)-1,
                                            MAKELPARAM(LVNI_SELECTED, 0));
                if (sel < 0 || sel >= g_count) {
                    MessageBoxW(hwnd, L"Selecione um aplicativo na lista primeiro.",
                                L"APK Quick Tester", MB_ICONINFORMATION | MB_OK);
                    break;
                }
                {
                    SavedApp *a = &g_apps[sel];
                    if (!apk_name_is_safe(a->folder)) break;
                    wchar_t msg[1000];
                    _snwprintf(msg, 999,
                        L"Remover \"%hs\" da lista e apagar TODOS os arquivos extraídos?\n\n"
                        L"Esta ação não pode ser desfeita.", a->name);
                    msg[999] = 0;
                    if (MessageBoxW(hwnd, msg, L"Remover aplicativo",
                                    MB_ICONWARNING | MB_YESNO | MB_DEFBUTTON2) != IDYES)
                        break;
                    char dir[APK_PATH_LEN];
                    snprintf(dir, sizeof(dir), "%s/%s", g_appsDir, a->folder);
                    apk_rmtree(dir);
                    apk_store_remove(g_datPath, a->folder);
                    if (g_lastFolder[0] && strcmp(g_lastFolder, a->folder) == 0) {
                        g_lastFolder[0] = 0;
                        g_lastName[0]   = 0;
                        EnableWindow(g_btnIniciar, FALSE);
                        InvalidateRect(g_btnIniciar, NULL, TRUE);
                        g_dropLoaded = 0;
                        InvalidateRect(g_drop, NULL, TRUE);
                        SetTextF(g_lblStatus, L"Nenhum arquivo carregado. Arraste um APK para a área acima.");
                        SetTextF(g_lblInfo, L"");
                    }
                    RefreshAppsList();
                    RefreshSavesList();
                    SetTextF(g_lblStatus, L"Aplicativo removido: %hs", a->name);
                }
            }
            break;
        case IDC_BTN_LIGHT:
            ApplyTheme(THEME_LIGHT);
            SetTextF(g_lblStatus, L"Tema aplicado: Light (claro).");
            break;
        case IDC_BTN_DARK:
            ApplyTheme(THEME_DARK);
            SetTextF(g_lblStatus, L"Tema aplicado: Dark (escuro).");
            break;
        case IDC_BTN_IMG:
            PickBackgroundImage();
            break;
        case IDC_BTN_IMGCLEAR:
            ClearBackgroundImage();
            break;
        case IDC_BTN_COLOR:
            PickCustomColor();
            break;
        case IDC_BTN_HW_RESCAN:
            DetectHardware();
            if (!g_hwGpuDedicated) g_gpuOn = FALSE;
            RefreshHwLabels();
            RefreshRamLabel();
            RefreshGpuButton();
            SetTextF(g_lblStatus, L"Hardware detectado novamente.");
            break;
        case IDC_BTN_PRIO0:
        case IDC_BTN_PRIO1:
        case IDC_BTN_PRIO2:
            g_prioSel = LOWORD(wp) - IDC_BTN_PRIO0;
            RefreshPrioButtons();
            SaveSettings();
            SetTextF(g_lblStatus,
                g_prioSel == 0 ? L"Prioridade de CPU: Baixa." :
                g_prioSel == 2 ? L"Prioridade de CPU: Alta." :
                                 L"Prioridade de CPU: Normal.");
            break;
        case IDC_BTN_GPU:
            if (!g_hwGpuDedicated) break;
            g_gpuOn = !g_gpuOn;
            RefreshGpuButton();
            SaveSettings();
            SetTextF(g_lblStatus,
                g_gpuOn ? L"Aceleração por GPU ativada." : L"Aceleração por GPU desativada.");
            break;
        }
        return 0;

    case WM_APP_PROGRESS: {
        int pct = (int)wp;
        SendMessageW(g_prog, PBM_SETPOS, pct, 0);
        SetTextF(g_lblStatus, L"Extraindo APK... %d%%", pct);
        return 0;
    }

    case WM_APP_EXTRACT_OK: {
        SavedApp *a = (SavedApp *)lp;
        if (a) {
            snprintf(g_lastFolder, sizeof(g_lastFolder), "%s", a->folder);
            snprintf(g_lastName,   sizeof(g_lastName),   "%s", a->name);
            if (g_count < APK_MAX_APPS) {
                g_apps[g_count] = *a;
                AddAppRow(g_count);
                g_count++;
            }
            ShowWindow(g_lblEmpty, SW_HIDE);
            free(a);
        }
        ShowWindow(g_prog, SW_HIDE);
        g_busy = 0;
        g_lastPct = -1;
        g_dropLoaded = 1;
        InvalidateRect(g_drop, NULL, TRUE);
        EnableWindow(g_btnIniciar, TRUE);
        InvalidateRect(g_btnIniciar, NULL, TRUE);
        SetTextF(g_lblStatus,
            L"APK extraído com sucesso! Clique em Iniciar — o app abre numa janela própria no PC.");
        {
            char full[APK_PATH_LEN];
            snprintf(full, sizeof(full), "%s/%s", g_appsDir, g_lastFolder);
            wchar_t *w = apk_utf8_to_wide(full);
            SetTextF(g_lblInfo, L"Salvo em: %s", w ? w : L"?");
            free(w);
        }
        RefreshSavesList();
        FlashWindow(hwnd, TRUE);
        return 0;
    }

    case WM_APP_EXTRACT_FAIL:
        ShowWindow(g_prog, SW_HIDE);
        g_busy = 0;
        g_lastPct = -1;
        SetTextF(g_lblStatus, L"Não foi possível extrair o APK (erro %d).", (int)wp);
        SetTextF(g_lblInfo, L"");
        MessageBoxW(hwnd,
            L"Falha ao extrair o APK.\nVerifique se o arquivo está íntegro e tente novamente.",
            L"APK Quick Tester", MB_ICONERROR | MB_OK);
        return 0;

    case WM_CTLCOLORSTATIC: {
        HDC dc = (HDC)wp;
        int id = GetDlgCtrlID((HWND)lp);
        SetBkMode(dc, TRANSPARENT);
        if (id == IDC_LBL_GPU_NOTE) {
            SetTextColor(dc, g_hwGpuDedicated ? g_c.subtext : RGB(205, 96, 41));
        } else if (id == IDC_LBL_PARTE || id == IDC_LBL_INFO || id == IDC_LBL_TEMA_HINT ||
                   id == IDC_LBL_SAVES_NOTE || id == IDC_LBL_EMPTY ||
                   id == IDC_LBL_IMGPATH || id == IDC_LBL_COLORVAL ||
                   id == IDC_LBL_RAM_VAL || id == IDC_LBL_OP_NOTE)
            SetTextColor(dc, g_c.subtext);
        else
            SetTextColor(dc, g_c.text);
        if (g_themeId == THEME_IMAGE && g_bgMemDC)
            return (LRESULT)GetStockObject(NULL_BRUSH);
        return (LRESULT)g_panelBrush;
    }

    case WM_CTLCOLORLISTBOX:
        SetBkMode((HDC)wp, TRANSPARENT);
        SetTextColor((HDC)wp, g_c.text);
        return (LRESULT)g_panelBrush;

    case WM_APP_RUN_LOG:
        if (lp) {
            SetTextF(g_lblStatus, L"%s", (const wchar_t *)lp);
            free((void *)lp);
        }
        return 0;

    case WM_APP_RUN_OK:
        g_running = 0;
        EnableWindow(g_btnIniciar, TRUE);
        InvalidateRect(g_btnIniciar, NULL, TRUE);
        LogFW(L"Execução concluída (ambiente: %hs, pacote: %hs)", g_runEnv, g_runPkg);
        {
            /* registro de execução na ABA 2 (lista de saves) */
            char dir[APK_PATH_LEN];
            snprintf(dir, sizeof(dir), "%s/%s", g_savesDir, g_lastFolder);
            apk_mkdirs(dir);
            char rec[APK_PATH_LEN];
            snprintf(rec, sizeof(rec), "%s/execucao.txt", dir);
            FILE *f = apk_fopen_utf8(rec, "a");
            if (f) {
                time_t now = time(NULL);
                char ts[64];
                strftime(ts, sizeof(ts), "%d/%m/%Y %H:%M:%S", localtime(&now));
                fprintf(f, "[%s] APK %hs executado via %hs (pacote: %hs)\n",
                        ts, g_lastName, g_runEnv, g_runPkg);
                fclose(f);
            }
        }
        RefreshSavesList();
        if (wp == 1) {
            SetTextF(g_lblStatus, L"Aplicativo Android em execução! Teste-o agora e procure bugs.");
            SetTextF(g_lblInfo, L"Pacote: %hs — ambiente: %hs", g_runPkg, g_runEnv);
        } else {
            SetTextF(g_lblStatus, L"APK instalado no ambiente Android (%hs).", g_runEnv);
            SetTextF(g_lblInfo, L"Abra o aplicativo no dispositivo/emulador para testar.");
        }
        FlashWindow(hwnd, TRUE);
        return 0;

    case WM_APP_RUN_FAIL:
        g_running = 0;
        EnableWindow(g_btnIniciar, TRUE);
        InvalidateRect(g_btnIniciar, NULL, TRUE);
        LogFW(L"Execução falhou (wp=%u)", (unsigned)wp);
        if (wp == 1) {
            wchar_t reason[1400];
            wchar_t *wr = apk_utf8_to_wide(g_lastFailReason);
            _snwprintf(reason, 1399,
                    L"Não foi possível preparar/rodar o ambiente Android.\n\n%hs\n\n"
                    L"Dicas:\n"
                    L"• Sem virtualização: o programa usa emulação ARM por software "
                    L"(funciona, mas a primeira inicialização é lenta)\n"
                    L"• Verifique o arquivo de log em %%LOCALAPPDATA%%\\APKQuickTester\\log.txt\n"
                    L"• Alternativa sem download: instale qualquer emulador Android "
                    L"(BlueStacks, LDPlayer, Nox, MEmu, MuMu) e o programa usará ele",
                    wr ? wr : L"(sem detalhes)");
            reason[1399] = 0;
            free(wr);
            MessageBoxW(hwnd, reason, L"APK Quick Tester", MB_ICONWARNING | MB_OK);
            SetTextF(g_lblStatus,
                L"Não foi possível rodar o ambiente Android — veja o motivo na janela anterior.");
        } else {
            SetTextF(g_lblStatus, L"A execução falhou. Veja a mensagem anterior.");
        }
        return 0;

    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

/* ------------------------------------------------------------------ */
int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, PWSTR cmd, int show);

static int AppMain(HINSTANCE hInst, int show)
{
    HRESULT hrc = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    LogFW(L"=== APK Quick Tester iniciado ===");
    LogWindowsVersion();
    LogFW(L"COM inicializado (0x%08X)", (unsigned)hrc);

    SetProcessDPIAware();
    InitCommonControls();
    LogFW(L"Controles comuns inicializados");

    {
        HDC sdc = GetDC(NULL);
        g_dpi = (UINT)GetDeviceCaps(sdc, LOGPIXELSX);
        ReleaseDC(NULL, sdc);
        if (g_dpi < 96) g_dpi = 96;
    }
    LogFW(L"DPI da tela: %u", (unsigned)g_dpi);

    WNDCLASSW wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc   = MainProc;
    wc.hInstance     = hInst;
    wc.hCursor       = LoadCursor(NULL, IDC_ARROW);
    wc.hIcon         = LoadIcon(NULL, IDI_APPLICATION);
    wc.hbrBackground = CreateSolidBrush(RGB(243, 244, 247));
    wc.lpszClassName = L"APKQuickTesterMain";
    if (!RegisterClassW(&wc)) {
        LogFW(L"ERRO GRAVE: falha ao registrar a janela (erro %u)", (unsigned)GetLastError());
        MessageBoxW(NULL, L"Falha ao inicializar o programa (janela).",
                    L"APK Quick Tester", MB_ICONERROR);
        return 1;
    }

    WNDCLASSW wd;
    memset(&wd, 0, sizeof(wd));
    wd.lpfnWndProc   = DropAreaProc;
    wd.hInstance     = hInst;
    wd.hCursor       = LoadCursor(NULL, IDC_ARROW);
    wd.hbrBackground = NULL;
    wd.lpszClassName = L"APKQuickTesterDropArea";
    RegisterClassW(&wd);
    LogFW(L"Classes de janela registradas");

    {
        DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
        RECT wr;
        wr.left = 0; wr.top = 0;
        wr.right = DPI(950); wr.bottom = DPI(660);
        AdjustWindowRect(&wr, style, FALSE);

        g_hwnd = CreateWindowW(L"APKQuickTesterMain", L"APK Quick Tester",
                               style, CW_USEDEFAULT, CW_USEDEFAULT,
                               wr.right - wr.left, wr.bottom - wr.top,
                               NULL, NULL, hInst, NULL);
    }
    if (!g_hwnd) {
        LogFW(L"ERRO GRAVE: falha ao criar a janela (erro %u)", (unsigned)GetLastError());
        MessageBoxW(NULL, L"Falha ao criar a janela do programa.",
                    L"APK Quick Tester", MB_ICONERROR);
        return 1;
    }
    LogFW(L"Janela criada com sucesso");

    {
        RECT wa;
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &wa, 0);
        RECT rw;
        GetWindowRect(g_hwnd, &rw);
        int ww = rw.right - rw.left, wh = rw.bottom - rw.top;
        SetWindowPos(g_hwnd, NULL,
                     wa.left + ((wa.right - wa.left) - ww) / 2,
                     wa.top  + ((wa.bottom - wa.top) - wh) / 2,
                     0, 0, SWP_NOSIZE | SWP_NOZORDER);
    }

    ShowWindow(g_hwnd, show);
    UpdateWindow(g_hwnd);
    LogFW(L"Janela exibida — entrando no loop de mensagens");

    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    LogFW(L"Programa encerrado normalmente");
    CoUninitialize();
    return 0;
}

#ifdef APKQT_DIAG
/* versão de diagnóstico: mostra na tela qualquer crash e aguarda ENTER */
static int DiagCrash(DWORD code)
{
    fwprintf(stdout,
             L"\n*** O PROGRAMA SOFREU UM ERRO INTERNO (codigo 0x%08X) ***\n"
             L"Envie uma foto desta janela para o suporte.\n"
             L"O log completo esta em:\n"
             L"  %%LOCALAPPDATA%%\\APKQuickTester\\log.txt\n"
             L"\nPressione ENTER para fechar...",
             (unsigned)code);
    fflush(stdout);
    getchar();
    return EXCEPTION_EXECUTE_HANDLER;
}
#endif

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, PWSTR cmd, int show)
{
    (void)hPrev; (void)cmd;
#ifdef APKQT_DIAG
    __try {
        return AppMain(hInst, show);
    } __except (DiagCrash(GetExceptionCode())) {
        return 1;
    }
#else
    return AppMain(hInst, show);
#endif
}
