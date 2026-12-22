/* =====================================================================
   APK Quick Tester — PARTE 2/5
   main.c — interface Win32 (C puro, mingw-w64)

   PARTE 1 (mantida): janela "APK Quick Tester", 4 abas
     (Carregar APK / Saves & Aplicativos Salvos / Temas / Opções & Desempenho),
     área de arrastar (drag & drop), mensagens de aviso.
   PARTE 2 (nova):
     - botão "Iniciar" abaixo da área de arrastar (começa CINZA/DESATIVADO)
     - detecção e EXTRAÇÃO do APK solto (com barra de progresso)
     - Iniciar fica ATIVO quando a extração termina com sucesso
     - ABA 2 lista os APKs já extraídos/salvos + saves
       (persistente: aparece de novo ao reabrir o programa)
     - aviso quando o arquivo solto não é um APK
     - a execução do APK fica para a Parte 3
   ===================================================================== */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define _CRT_SECURE_NO_WARNINGS

#include <windows.h>
#include <windowsx.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "apk_core.h"

/* bibliotecas são informadas na linha de link do build.sh */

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

#define IDC_LBL_TEMA1       301
#define IDC_LBL_TEMA2       302
#define IDC_LBL_OP1         401
#define IDC_LBL_OP2         402

/* mensagens da thread de extração -> UI */
#define WM_APP_PROGRESS     (WM_APP + 1)
#define WM_APP_EXTRACT_OK   (WM_APP + 2)
#define WM_APP_EXTRACT_FAIL (WM_APP + 3)

typedef struct {
    char apk[APK_PATH_LEN];
    char name[APK_NAME_LEN];
} ExtractJob;

/* ------------------------------------------------------------------ */
/* estado global                                                       */
/* ------------------------------------------------------------------ */
static HWND  g_hwnd, g_tab, g_drop, g_btnIniciar, g_lblStatus, g_lblInfo, g_prog;
static HWND  g_lblAppsTitle, g_listApps, g_lblEmpty, g_btnRefresh, g_btnOpen, g_btnRemove;
static HWND  g_lblSavesTitle, g_listSaves, g_lblSavesNote;
static HWND  g_lblTema1, g_lblTema2, g_lblOp1, g_lblOp2, g_lblParte;
static HFONT g_font, g_fontSmall, g_fontH, g_fontBtn, g_fontDrop, g_fontDrop2;
static HBRUSH g_bgBrush, g_whiteBrush;

static UINT  g_dpi = 96;
static int   DPI(int v) { return v * (int)g_dpi / 96; }
static HFONT MakeFont(int h, int weight, BOOL italic)
{
    return CreateFontW(-DPI(h), 0, 0, 0, weight, italic, FALSE, FALSE,
                       DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                       CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
}

static char    g_dataDir[APK_PATH_LEN], g_appsDir[APK_PATH_LEN], g_savesDir[APK_PATH_LEN], g_datPath[APK_PATH_LEN];
static SavedApp g_apps[APK_MAX_APPS];
static int      g_count = 0;
static volatile LONG g_busy = 0;
static int           g_lastPct = -1;
static char     g_lastFolder[APK_NAME_LEN] = { 0 };
static char     g_lastName[APK_NAME_LEN]   = { 0 };
static int      g_dropLoaded = 0;   /* muda o texto secundário da área de arrastar */

/* ------------------------------------------------------------------ */
/* helpers de UI                                                       */
/* ------------------------------------------------------------------ */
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
                           WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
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
/* pastas de dados:  %LOCALAPPDATA%\APKQuickTester                     */
/*   apps\  (APKs extraídos)   saves\  (saves dos apps)   apps.dat     */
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
    if (!base[0]) {                            /* último recurso: pasta do .exe */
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

    snprintf(g_dataDir,  sizeof(g_dataDir),  "%s/APKQuickTester", base);
    snprintf(g_appsDir,  sizeof(g_appsDir),  "%s/apps",  g_dataDir);
    snprintf(g_savesDir, sizeof(g_savesDir), "%s/saves", g_dataDir);
    snprintf(g_datPath,  sizeof(g_datPath),  "%s/apps.dat", g_dataDir);
    apk_mkdirs(g_appsDir);
    apk_mkdirs(g_savesDir);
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
    if (_stricmp(dot, ".apk") != 0) return 0;
    return 1;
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

        /* 1) precisa ter extensão .apk */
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

        /* 2) precisa ser um APK de verdade (zip + AndroidManifest.xml) */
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

        /* 3) uma extração por vez */
        if (InterlockedCompareExchange(&g_busy, 1, 0) != 0) {
            MessageBoxW(g_hwnd,
                        L"Aguarde: já existe uma extração em andamento.",
                        L"APK Quick Tester", MB_ICONINFORMATION | MB_OK);
            free(u8);
            continue;
        }

        /* 4) começa a extração */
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

        g_lastPct = -1;                          /* reinicia o progresso */
        HANDLE th = CreateThread(NULL, 0, ExtractThread, job, 0, NULL);
        if (th) CloseHandle(th);
        else { free(job); g_busy = 0; ShowWindow(g_prog, SW_HIDE); }
    }
    DragFinish(hd);
}

/* ------------------------------------------------------------------ */
/* área de arrastar (classe APKQuickTesterDropArea — fiel à Parte 1)   */
/* ------------------------------------------------------------------ */
static LRESULT CALLBACK DropAreaProc(HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT rc;
        GetClientRect(h, &rc);
        FillRect(dc, &rc, g_whiteBrush);
        SetBkMode(dc, TRANSPARENT);

        RECT rb = rc;
        InflateRect(&rb, -DPI(9), -DPI(9));
        HPEN pen = CreatePen(PS_DASH, 1, g_dropLoaded ? RGB(90, 160, 90) : RGB(135, 138, 146));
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
        SetTextColor(dc, RGB(55, 58, 66));
        {
            const wchar_t *s1 = L"Arraste o seu arquivo APK para aqui";
            TextOutW(dc, cx, cy - DPI(46), s1, (int)lstrlenW(s1));
        }
        SelectObject(dc, g_fontDrop2);
        if (g_dropLoaded) {
            SetTextColor(dc, RGB(70, 140, 70));
            const wchar_t *s2 = L"APK carregado e extraído com sucesso - o botão Iniciar está ativo";
            TextOutW(dc, cx, cy + DPI(6), s2, (int)lstrlenW(s2));
        } else {
            SetTextColor(dc, RGB(120, 123, 130));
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
/* layout fixo (janela não redimensionável)                            */
/* ------------------------------------------------------------------ */
static void LayoutAll(void)
{
    /* posiciona o TabControl ocupando o cliente (abas com tamanho automático) */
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
    MoveCtrl(g_lblTema1, x0, y0 + DPI(4), W, DPI(22));
    MoveCtrl(g_lblTema2, x0, y0 + DPI(30), W, DPI(20));

    /* ---- ABA 4: Opções & Desempenho ---- */
    MoveCtrl(g_lblOp1, x0, y0 + DPI(4), W, DPI(22));
    MoveCtrl(g_lblOp2, x0, y0 + DPI(30), W, DPI(20));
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

    ShowWindow(g_lblTema1, p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblTema2, p2 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblOp1,   p3 ? SW_SHOW : SW_HIDE);
    ShowWindow(g_lblOp2,   p3 ? SW_SHOW : SW_HIDE);
}

/* ------------------------------------------------------------------ */
/* janela principal                                                    */
/* ------------------------------------------------------------------ */
static LRESULT CALLBACK MainProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_CREATE: {
        g_hwnd = hwnd;
        g_bgBrush   = CreateSolidBrush(RGB(243, 244, 247));
        g_whiteBrush= CreateSolidBrush(RGB(255, 255, 255));
        g_font      = MakeFont(13, FW_NORMAL,   FALSE);
        g_fontSmall = MakeFont(11, FW_NORMAL,   FALSE);
        g_fontH     = MakeFont(15, FW_SEMIBOLD, FALSE);
        g_fontBtn   = MakeFont(14, FW_SEMIBOLD, FALSE);
        g_fontDrop  = MakeFont(16, FW_SEMIBOLD, FALSE);
        g_fontDrop2 = MakeFont(11, FW_NORMAL,   FALSE);

        BuildPaths();

        /* controle de abas */
        g_tab = CreateWindowW(WC_TABCONTROLW, NULL,
                              WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS,
                              0, 0, 10, 10, hwnd, (HMENU)0, NULL, NULL);
        SendMessageW(g_tab, WM_SETFONT, (WPARAM)g_font, TRUE);

        static const wchar_t *tabs[4] = {
            L"Carregar APK", L"Saves & Aplicativos Salvos", L"Temas", L"Opções & Desempenho"
        };
        int i;
        for (i = 0; i < 4; i++) {
            TCITEMW ti;
            memset(&ti, 0, sizeof(ti));
            ti.mask = TCIF_TEXT;
            ti.pszText = (LPWSTR)tabs[i];
            TabCtrl_InsertItem(g_tab, i, &ti);
        }

        /* ABA 1 */
        g_lblParte = MkStatic(hwnd, IDC_LBL_PARTE,
            L"Parte 2 de 5 (extrai o APK, salva os aplicativos e ativa o botão Iniciar)",
            g_fontSmall);
        g_drop = CreateWindowW(L"APKQuickTesterDropArea", NULL,
                               WS_CHILD | WS_VISIBLE, 0, 0, 10, 10,
                               hwnd, (HMENU)(INT_PTR)IDC_DROP, NULL, NULL);
        DragAcceptFiles(g_drop, TRUE);
        DragAcceptFiles(hwnd, TRUE);                 /* soltar em qualquer lugar da janela */
        g_btnIniciar = MkButton(hwnd, IDC_BTN_INICIAR, L"Iniciar", g_fontBtn);
        EnableWindow(g_btnIniciar, FALSE);           /* começa CINZA e DESATIVADO */
        g_lblStatus = MkStatic(hwnd, IDC_LBL_STATUS,
            L"Nenhum arquivo solto ainda. Arraste um APK para a área acima.", g_fontH);
        g_lblInfo = MkStatic(hwnd, IDC_LBL_INFO,
            L"Aguardando as próximas etapas (extrair/executar o APK).", g_fontSmall);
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
            L"Área reservada. Os saves aparecem aqui nas próximas partes (extrair/executar o APK).",
            g_fontSmall);

        /* ABA 3 / ABA 4 (fiéis à Parte 1) */
        g_lblTema1 = MkStatic(hwnd, IDC_LBL_TEMA1, L"Nenhum tema aplicado ainda.", g_fontH);
        g_lblTema2 = MkStatic(hwnd, IDC_LBL_TEMA2,
            L"A personalização do visual chega na Parte 3.", g_fontSmall);
        g_lblOp1 = MkStatic(hwnd, IDC_LBL_OP1, L"Nenhuma opção disponível ainda.", g_fontH);
        g_lblOp2 = MkStatic(hwnd, IDC_LBL_OP2,
            L"Os ajustes de desempenho chegam nas próximas etapas.", g_fontSmall);

        LayoutAll();

        /* colunas da lista (depois do layout, com a lista já dimensionada) */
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
            /* garante a fonte do cabeçalho da lista */
            HWND hdr = (HWND)SendMessageW(g_listApps, LVM_GETHEADER, 0, 0);
            if (hdr) SendMessageW(hdr, WM_SETFONT, (WPARAM)g_font, TRUE);
        }
        SendMessageW(g_tab, TCM_SETCURSEL, 0, 0);

        /* carrega o que já estava salvo (abas persistentes entre execuções) */
        RefreshAppsList();
        RefreshSavesList();
        ShowTab(0);
        return 0;
    }

    case WM_NOTIFY: {
        NMHDR *nm = (NMHDR *)lp;
        if (nm->hwndFrom == g_tab && nm->code == TCN_SELCHANGE)
            ShowTab(TabCtrl_GetCurSel(g_tab));
        break;
    }

    case WM_DROPFILES:
        HandleDrop((HDROP)wp);
        return 0;

    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case IDC_BTN_INICIAR:
            if (!IsWindowEnabled(g_btnIniciar)) break;
            SetTextF(g_lblStatus, L"Iniciar: execução do APK chega na Parte 3.");
            {
                wchar_t msg[1400];
                _snwprintf(msg, 1399,
                    L"A execução do APK será implementada na Parte 3.\n\n"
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
                    g_dropLoaded = 0;
                    InvalidateRect(g_drop, NULL, TRUE);
                    SetTextF(g_lblStatus, L"Nenhum arquivo carregado. Arraste um APK para a área acima.");
                    SetTextF(g_lblInfo, L"");
                }
                RefreshAppsList();
                RefreshSavesList();
                SetTextF(g_lblStatus, L"Aplicativo removido: %hs", a->name);
            }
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
                g_apps[g_count] = *a;      /* guarda o novo aplicativo */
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
        EnableWindow(g_btnIniciar, TRUE);            /* ATIVA o botão */
        SetTextF(g_lblStatus,
            L"APK extraído com sucesso! O botão Iniciar está ativo (executar na Parte 3).");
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
        if (id == IDC_LBL_PARTE || id == IDC_LBL_INFO || id == IDC_LBL_TEMA2 ||
            id == IDC_LBL_OP2 || id == IDC_LBL_SAVES_NOTE || id == IDC_LBL_EMPTY)
            SetTextColor(dc, RGB(112, 114, 120));
        else
            SetTextColor(dc, RGB(45, 47, 55));
        return (LRESULT)g_bgBrush;
    }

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

    SetProcessDPIAware();
    InitCommonControls();

    HDC sdc = GetDC(NULL);
    g_dpi = (UINT)GetDeviceCaps(sdc, LOGPIXELSX);
    ReleaseDC(NULL, sdc);
    if (g_dpi < 96) g_dpi = 96;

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

    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    RECT wr = { 0, 0, DPI(950), DPI(660) };
    AdjustWindowRect(&wr, style, FALSE);

    HWND hwnd = CreateWindowW(L"APKQuickTesterMain", L"APK Quick Tester",
                              style, CW_USEDEFAULT, CW_USEDEFAULT,
                              wr.right - wr.left, wr.bottom - wr.top,
                              NULL, NULL, hInst, NULL);

    /* centraliza */
    {
        RECT wa;
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &wa, 0);
        RECT rw;
        GetWindowRect(hwnd, &rw);
        int ww = rw.right - rw.left, wh = rw.bottom - rw.top;
        SetWindowPos(hwnd, NULL,
                     wa.left + ((wa.right - wa.left) - ww) / 2,
                     wa.top  + ((wa.bottom - wa.top) - wh) / 2,
                     0, 0, SWP_NOSIZE | SWP_NOZORDER);
    }

    /* o SDK de janelas padrão; o loop de mensagens roda abaixo */
    ShowWindow(hwnd, show);
    UpdateWindow(hwnd);

    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    return 0;
}
