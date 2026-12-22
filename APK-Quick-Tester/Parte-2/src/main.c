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
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "apk_core.h"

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

static const wchar_t *g_tabNames[4] = {
    L"Carregar APK", L"Saves & Aplicativos Salvos", L"Temas", L"Opções & Desempenho"
};

/* ------------------------------------------------------------------ */
/* helpers básicos                                                     */
/* ------------------------------------------------------------------ */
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
        LoadSettings();
        if (g_themeId == THEME_IMAGE && !LoadBackgroundImageFromPath())
            g_themeId = THEME_LIGHT;
        DetectHardware();
        if (!g_hwGpuDedicated) g_gpuOn = FALSE;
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
            L"Parte 4 de 5 (temas, extração, saves e desempenho)", g_fontSmall);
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
            L"Aguardando as próximas etapas (executar o APK).", g_fontSmall);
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
            SetTextF(g_lblStatus, L"Iniciar: execução do APK chega nas próximas partes.");
            {
                wchar_t msg[1400];
                _snwprintf(msg, 1399,
                    L"A execução do APK será implementada em uma das próximas partes.\n\n"
                    L"APK carregado: %hs\nPasta extraída: %hs\\%hs\n\n"
                    L"Tudo pronto: o APK já está detectado, extraído e salvo.",
                    g_lastName, g_appsDir, g_lastFolder);
                msg[1399] = 0;
                MessageBoxW(hwnd, msg, L"Iniciar", MB_ICONINFORMATION | MB_OK);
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
            L"APK extraído com sucesso! O botão Iniciar está ativo (executar nas próximas partes).");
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

    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

/* ------------------------------------------------------------------ */
int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, PWSTR cmd, int show)
{
    (void)hPrev; (void)cmd;

    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    SetProcessDPIAware();
    InitCommonControls();

    {
        HDC sdc = GetDC(NULL);
        g_dpi = (UINT)GetDeviceCaps(sdc, LOGPIXELSX);
        ReleaseDC(NULL, sdc);
        if (g_dpi < 96) g_dpi = 96;
    }

    WNDCLASSW wc;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc   = MainProc;
    wc.hInstance     = hInst;
    wc.hCursor       = LoadCursor(NULL, IDC_ARROW);
    wc.hIcon         = LoadIcon(NULL, IDI_APPLICATION);
    wc.hbrBackground = CreateSolidBrush(RGB(243, 244, 247));
    wc.lpszClassName = L"APKQuickTesterMain";
    RegisterClassW(&wc);

    WNDCLASSW wd;
    memset(&wd, 0, sizeof(wd));
    wd.lpfnWndProc   = DropAreaProc;
    wd.hInstance     = hInst;
    wd.hCursor       = LoadCursor(NULL, IDC_ARROW);
    wd.hbrBackground = NULL;
    wd.lpszClassName = L"APKQuickTesterDropArea";
    RegisterClassW(&wd);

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

    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    CoUninitialize();
    return 0;
}
