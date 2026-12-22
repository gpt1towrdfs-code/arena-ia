/* =====================================================================
   APK Quick Tester — Parte 2/5
   apk_core.c — implementação do núcleo portátil (ver apk_core.h)
   ===================================================================== */
#define _FILE_OFFSET_BITS 64
#include "apk_core.h"

#include <string.h>
#include <stdlib.h>
#include <ctype.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/types.h>

#include "miniz.h"

/* ------------------------------------------------------------------ */
/* E/S de arquivos com caminhos UTF-8                                  */
/* ------------------------------------------------------------------ */
static FILE *core_fopen(const char *path, const char *mode);  /* definido abaixo */

FILE *apk_fopen_utf8(const char *path, const char *mode)
{
    return core_fopen(path, mode);
}

#ifdef _WIN32

#include <windows.h>
#include <direct.h>

wchar_t *apk_utf8_to_wide(const char *s)
{
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    if (n <= 0) return NULL;
    wchar_t *w = (wchar_t *)malloc((size_t)n * sizeof(wchar_t));
    if (!w) return NULL;
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
    return w;
}

char *apk_wide_to_utf8(const wchar_t *ws)
{
    int n = WideCharToMultiByte(CP_UTF8, 0, ws, -1, NULL, 0, NULL, NULL);
    if (n <= 0) return NULL;
    char *s = (char *)malloc((size_t)n);
    if (!s) return NULL;
    WideCharToMultiByte(CP_UTF8, 0, ws, -1, s, n, NULL, NULL);
    return s;
}

static FILE *core_fopen(const char *path, const char *mode)
{
    wchar_t *wp = apk_utf8_to_wide(path);
    if (!wp) return NULL;
    wchar_t wm[8] = { 0 };
    size_t i;
    for (i = 0; i < strlen(mode) && i < 7; i++) wm[i] = (wchar_t)mode[i];
    FILE *f = _wfopen(wp, wm);
    free(wp);
    return f;
}

static int core_mkdir1(const char *p)
{
    wchar_t *wp = apk_utf8_to_wide(p);
    if (!wp) return 0;
    int r = _wmkdir(wp);
    free(wp);
    return r == 0;
}

static int core_remove_file(const char *p)
{
    wchar_t *wp = apk_utf8_to_wide(p);
    if (!wp) return 0;
    int r = DeleteFileW(wp);
    free(wp);
    return r;
}

static int core_remove_empty_dir(const char *p)
{
    wchar_t *wp = apk_utf8_to_wide(p);
    if (!wp) return 0;
    int r = RemoveDirectoryW(wp);
    free(wp);
    return r;
}

int apk_path_exists(const char *path)
{
    wchar_t *wp = apk_utf8_to_wide(path);
    if (!wp) return 0;
    DWORD a = GetFileAttributesW(wp);
    free(wp);
    return a != INVALID_FILE_ATTRIBUTES;
}

int apk_file_size(const char *path, uint64_t *size_out)
{
    wchar_t *wp = apk_utf8_to_wide(path);
    if (!wp) return 0;
    WIN32_FILE_ATTRIBUTE_DATA fa;
    int ok = GetFileAttributesExW(wp, GetFileExInfoStandard, &fa);
    free(wp);
    if (!ok) return 0;
    ULARGE_INTEGER li;
    li.HighPart = fa.nFileSizeHigh;
    li.LowPart  = fa.nFileSizeLow;
    *size_out = (uint64_t)li.QuadPart;
    return 1;
}

int apk_list_dir(const char *dir, char names[][APK_NAME_LEN], int *is_dir, int max)
{
    wchar_t *wd = apk_utf8_to_wide(dir);
    if (!wd) return 0;
    wchar_t pattern[APK_PATH_LEN];
    _snwprintf(pattern, APK_PATH_LEN - 1, L"%ls\\*", wd);
    pattern[APK_PATH_LEN - 1] = 0;
    int n = 0;
    WIN32_FIND_DATAW fd;
    HANDLE h = FindFirstFileW(pattern, &fd);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..")) continue;
            if (n >= max) break;
            char *u8 = apk_wide_to_utf8(fd.cFileName);
            if (!u8) continue;
            lstrcpynA(names[n], u8, APK_NAME_LEN);
            free(u8);
            is_dir[n] = (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ? 1 : 0;
            n++;
        } while (FindNextFileW(h, &fd));
        FindClose(h);
    }
    free(wd);
    return n;
}

#else /* Linux (testes) */

#include <dirent.h>
#include <unistd.h>

static FILE *core_fopen(const char *path, const char *mode) { return fopen(path, mode); }
static int core_mkdir1(const char *p) { return mkdir(p, 0755) == 0; }
static int core_remove_file(const char *p) { return remove(p) == 0; }
static int core_remove_empty_dir(const char *p) { return rmdir(p) == 0; }

int apk_path_exists(const char *path)
{
    struct stat st;
    return stat(path, &st) == 0;
}

int apk_file_size(const char *path, uint64_t *size_out)
{
    struct stat st;
    if (stat(path, &st) != 0) return 0;
    *size_out = (uint64_t)st.st_size;
    return 1;
}

int apk_list_dir(const char *dir, char names[][APK_NAME_LEN], int *is_dir, int max)
{
    DIR *d = opendir(dir);
    if (!d) return 0;
    struct dirent *e;
    int n = 0;
    while ((e = readdir(d)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        if (n >= max) break;
        snprintf(names[n], APK_NAME_LEN, "%s", e->d_name);
        char sub[APK_PATH_LEN];
        snprintf(sub, sizeof(sub), "%s/%s", dir, e->d_name);
        struct stat st;
        is_dir[n] = (stat(sub, &st) == 0 && S_ISDIR(st.st_mode)) ? 1 : 0;
        n++;
    }
    closedir(d);
    return n;
}

#endif /* _WIN32 */

/* ------------------------------------------------------------------ */
/* utilidades                                                          */
/* ------------------------------------------------------------------ */
static void core_strcpy(char *dst, size_t sz, const char *src)
{
    if (!sz) return;
    snprintf(dst, sz, "%s", src);
}

int apk_mkdirs(const char *path)
{
    char tmp[APK_PATH_LEN];
    core_strcpy(tmp, sizeof(tmp), path);
    size_t len = strlen(tmp);
    size_t i;
    for (i = 1; i < len; i++) {
        if (tmp[i] == '/' || tmp[i] == '\\') {
            char c = tmp[i];
            tmp[i] = 0;
            if (tmp[0] && !apk_path_exists(tmp)) core_mkdir1(tmp);
            tmp[i] = c;
        }
    }
    if (!apk_path_exists(tmp)) core_mkdir1(tmp);
    return apk_path_exists(path);
}

int apk_rmtree(const char *path)
{
    if (!apk_path_exists(path)) return 1;
    /* listagens vão para o HEAP: 512 entradas x 256 bytes por nível
       estourariam a pilha (1 MB) em pastas com vários níveis            */
    char (*names)[APK_NAME_LEN] = (char (*)[APK_NAME_LEN])
        malloc(APK_MAX_LISTDIR * APK_NAME_LEN);
    int *is_dir = (int *)malloc(APK_MAX_LISTDIR * sizeof(int));
    if (!names || !is_dir) { free(names); free(is_dir); return 0; }
    int n = apk_list_dir(path, names, is_dir, APK_MAX_LISTDIR);
    int i;
    for (i = 0; i < n; i++) {
        char sub[APK_PATH_LEN];
        snprintf(sub, sizeof(sub), "%s/%s", path, names[i]);
        if (is_dir[i]) apk_rmtree(sub);
        else core_remove_file(sub);
    }
    free(names);
    free(is_dir);
    core_remove_empty_dir(path);
    return !apk_path_exists(path);
}

void apk_format_size(uint64_t bytes, char *out, size_t sz)
{
    if (bytes == 0)            snprintf(out, sz, "tamanho desconhecido");
    else if (bytes >= 1024ull * 1024 * 1024) snprintf(out, sz, "%.2f GB", (double)bytes / (1024.0 * 1024.0 * 1024.0));
    else if (bytes >= 1024ull * 1024)        snprintf(out, sz, "%.1f MB", (double)bytes / (1024.0 * 1024.0));
    else if (bytes >= 1024ull)               snprintf(out, sz, "%.1f KB", (double)bytes / 1024.0);
    else                                     snprintf(out, sz, "%llu bytes", (unsigned long long)bytes);
}

void apk_format_time(int64_t epoch, char *out, size_t sz)
{
    time_t t = (time_t)epoch;
    struct tm *tmv = localtime(&t);
    if (!tmv) { snprintf(out, sz, "-"); return; }
    strftime(out, sz, "%d/%m/%Y %H:%M", tmv);
}

void apk_sanitize_name(const char *in, char *out, size_t sz)
{
    size_t j = 0;
    size_t i;
    for (i = 0; in[i] && j + 1 < sz && j < 200; i++) {
        unsigned char c = (unsigned char)in[i];
        if (isalnum(c) || c == '.' || c == '_' || c == '-' || c == ' ' || c == '(' || c == ')')
            out[j++] = (char)c;
        else
            out[j++] = '_';
    }
    out[j] = 0;
    /* sem pontas vazias/pontos */
    j = strlen(out);
    while (j > 0 && (out[j-1] == ' ' || out[j-1] == '.')) out[--j] = 0;
    if (j == 0) core_strcpy(out, sz, "APK");
}

int apk_name_is_safe(const char *s)
{
    if (!s || !s[0]) return 0;
    if (strstr(s, "..")) return 0;
    const char *p;
    for (p = s; *p; p++)
        if (*p == '/' || *p == '\\' || *p == ':') return 0;
    return 1;
}

/* ------------------------------------------------------------------ */
/* validação                                                           */
/* ------------------------------------------------------------------ */
static uint64_t core_fsize(FILE *f)
{
#ifdef _WIN32
    _fseeki64(f, 0, SEEK_END);
    __int64 n = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    return (uint64_t)n;
#else
    fseeko(f, 0, SEEK_END);
    off_t n = ftello(f);
    fseeko(f, 0, SEEK_SET);
    return (uint64_t)n;
#endif
}

int apk_validate(const char *apk_path, uint64_t *size_out)
{
    FILE *f = core_fopen(apk_path, "rb");
    if (!f) return APK_ERR_OPEN;
    uint64_t fsize = core_fsize(f);

    mz_zip_archive zip;
    memset(&zip, 0, sizeof(zip));
    if (!mz_zip_reader_init_cfile(&zip, f, fsize, 0)) {
        fclose(f);
        return APK_ERR_OPEN;               /* não é um zip válido */
    }
    int has_manifest = mz_zip_reader_locate_file(&zip, "AndroidManifest.xml", NULL, 0) >= 0;
    mz_zip_reader_end(&zip);
    fclose(f);

    if (!has_manifest) return APK_ERR_NO_MANIFEST;
    if (size_out) *size_out = fsize;
    return APK_OK;
}

/* ------------------------------------------------------------------ */
/* extração                                                            */
/* ------------------------------------------------------------------ */
typedef struct {
    FILE *out;
    apk_progress_cb cb;
    void *user;
    uint64_t base;      /* bytes já extraídos antes desta entrada */
    uint64_t total;
} WriteCtx;

static size_t write_cb(void *handle, mz_uint64 file_ofs, const void *buf, size_t n)
{
    WriteCtx *ctx = (WriteCtx *)handle;
    if (n && fwrite(buf, 1, n, ctx->out) != n) return 0;
    if (ctx->cb) ctx->cb(ctx->base + file_ofs + (uint64_t)n, ctx->total, ctx->user);
    return n;
}

static void unique_folder(const char *apps_dir, const char *base, char *out, size_t sz)
{
    char cand[APK_NAME_LEN + 32];
    char sub[APK_PATH_LEN];
    core_strcpy(cand, sizeof(cand), base);
    int k = 2;
    for (;;) {
        snprintf(sub, sizeof(sub), "%s/%s", apps_dir, cand);
        if (!apk_path_exists(sub)) break;
        snprintf(cand, sizeof(cand), "%s_%d", base, k++);
    }
    core_strcpy(out, sz, cand);
}

int apk_extract(const char *apk_path, const char *apps_dir, const char *base_name,
                char *folder_out, size_t folder_out_sz,
                char *apk_copy_out, size_t apk_copy_out_sz,
                uint64_t *extracted_out,
                apk_progress_cb cb, void *user)
{
    if (!apk_name_is_safe(base_name)) return APK_ERR_SAFETY;

    FILE *f = core_fopen(apk_path, "rb");
    if (!f) return APK_ERR_OPEN;
    uint64_t fsize = core_fsize(f);

    mz_zip_archive zip;
    memset(&zip, 0, sizeof(zip));
    if (!mz_zip_reader_init_cfile(&zip, f, fsize, 0)) { fclose(f); return APK_ERR_OPEN; }
    if (mz_zip_reader_locate_file(&zip, "AndroidManifest.xml", NULL, 0) < 0) {
        mz_zip_reader_end(&zip); fclose(f);
        return APK_ERR_NO_MANIFEST;
    }

    /* pasta de destino única */
    char folder[APK_NAME_LEN + 32];
    unique_folder(apps_dir, base_name, folder, sizeof(folder));
    char target[APK_PATH_LEN];
    snprintf(target, sizeof(target), "%s/%s", apps_dir, folder);
    if (!apk_mkdirs(target)) { mz_zip_reader_end(&zip); fclose(f); return APK_ERR_IO; }

    /* cópia do APK original dentro da pasta */
    const char *fn = apk_path + strlen(apk_path);
    while (fn > apk_path && fn[-1] != '/' && fn[-1] != '\\') fn--;
    char apk_copy[APK_PATH_LEN];
    snprintf(apk_copy, sizeof(apk_copy), "%s/%s", target, fn);
    fseek(f, 0, SEEK_SET);          /* rebobina: miniz moveu a posição do arquivo */
    FILE *dst = core_fopen(apk_copy, "wb");
    if (!dst) { mz_zip_reader_end(&zip); fclose(f); return APK_ERR_IO; }
    {
        char buf[65536];
        size_t r;
        while ((r = fread(buf, 1, sizeof(buf), f)) > 0) {
            if (fwrite(buf, 1, r, dst) != r) { fclose(dst); mz_zip_reader_end(&zip); fclose(f); return APK_ERR_IO; }
        }
    }
    fclose(dst);
    fseek(f, 0, SEEK_SET);

    /* total descompactado */
    mz_uint i, count = mz_zip_reader_get_num_files(&zip);
    uint64_t total = 0;
    for (i = 0; i < count; i++) {
        mz_zip_archive_file_stat st;
        if (!mz_zip_reader_file_stat(&zip, i, &st)) continue;
        total += st.m_uncomp_size;
    }
    if (total == 0) total = 1;

    /* extrai entrada por entrada */
    uint64_t done = 0;
    for (i = 0; i < count; i++) {
        mz_zip_archive_file_stat st;
        if (!mz_zip_reader_file_stat(&zip, i, &st)) continue;

        char name[APK_NAME_LEN * 2];
        core_strcpy(name, sizeof(name), st.m_filename);
        /* normaliza separadores */
        {
            char *p;
            for (p = name; *p; p++) if (*p == '\\') *p = '/';
        }
        if (st.m_is_directory) {
            if (name[0] == '/' || strstr(name, "..") || strchr(name, ':')) {
                mz_zip_reader_end(&zip); fclose(f); return APK_ERR_SAFETY;
            }
            char full[APK_PATH_LEN];
            snprintf(full, sizeof(full), "%s/%s", target, name);
            apk_mkdirs(full);
            done += st.m_uncomp_size;
            if (cb) cb(done, total, user);
            continue;
        }
        if (name[0] == '/' || strstr(name, "..") || strchr(name, ':')) {
            mz_zip_reader_end(&zip); fclose(f); return APK_ERR_SAFETY;
        }

        /* garante subpastas */
        {
            char full[APK_PATH_LEN];
            char *slash;
            snprintf(full, sizeof(full), "%s/%s", target, name);
            slash = strrchr(full, '/');
            if (slash) {
                *slash = 0;
                apk_mkdirs(full);
                *slash = '/';
            }
            FILE *out = core_fopen(full, "wb");
            if (!out) { mz_zip_reader_end(&zip); fclose(f); return APK_ERR_IO; }
            WriteCtx ctx;
            ctx.out = out; ctx.cb = cb; ctx.user = user;
            ctx.base = done; ctx.total = total;
            if (!mz_zip_reader_extract_to_callback(&zip, i, write_cb, &ctx, 0)) {
                fclose(out); mz_zip_reader_end(&zip); fclose(f); return APK_ERR_IO;
            }
            fclose(out);
        }
        done += st.m_uncomp_size;
        if (cb) cb(done, total, user);
    }

    mz_zip_reader_end(&zip);
    fclose(f);

    if (folder_out) core_strcpy(folder_out, folder_out_sz, folder);
    if (apk_copy_out) core_strcpy(apk_copy_out, apk_copy_out_sz, apk_copy);
    if (extracted_out) *extracted_out = done;
    return APK_OK;
}

/* ------------------------------------------------------------------ */
/* persistência (apps.dat)                                             */
/* ------------------------------------------------------------------ */
int apk_store_load(const char *dat_path, SavedApp *out, int max_count)
{
    FILE *f = core_fopen(dat_path, "rb");
    if (!f) return 0;                       /* arquivo ainda não existe = lista vazia */
    char line[2200];
    int n = 0;
    while (fgets(line, sizeof(line), f) && n < max_count) {
        size_t L = strlen(line);
        while (L > 0 && (line[L-1] == '\n' || line[L-1] == '\r')) line[--L] = 0;
        if (!L) continue;
        /* formato: name \t folder \t apk_size \t extracted_bytes \t extracted_at \t apk_path */
        char *f1 = strtok(line, "\t"); if (!f1) continue;
        char *f2 = strtok(NULL, "\t"); if (!f2) continue;
        char *f3 = strtok(NULL, "\t"); if (!f3) continue;
        char *f4 = strtok(NULL, "\t"); if (!f4) continue;
        char *f5 = strtok(NULL, "\t"); if (!f5) continue;
        char *f6 = strtok(NULL, "");   if (!f6) continue;
        SavedApp *a = &out[n];
        memset(a, 0, sizeof(*a));
        core_strcpy(a->name,     sizeof(a->name),     f1);
        core_strcpy(a->folder,   sizeof(a->folder),   f2);
        a->apk_size        = strtoull(f3, NULL, 10);
        a->extracted_bytes = strtoull(f4, NULL, 10);
        a->extracted_at    = strtoll (f5, NULL, 10);
        core_strcpy(a->apk_path, sizeof(a->apk_path), f6);
        n++;
    }
    fclose(f);
    return n;
}

int apk_store_save(const char *dat_path, const SavedApp *apps, int count)
{
    FILE *f = core_fopen(dat_path, "wb");
    if (!f) return 0;
    int i;
    for (i = 0; i < count; i++) {
        fprintf(f, "%s\t%s\t%llu\t%llu\t%lld\t%s\n",
                apps[i].name, apps[i].folder,
                (unsigned long long)apps[i].apk_size,
                (unsigned long long)apps[i].extracted_bytes,
                (long long)apps[i].extracted_at,
                apps[i].apk_path);
    }
    fclose(f);
    return 1;
}

int apk_store_add(const char *dat_path, const SavedApp *app)
{
    SavedApp tmp[APK_MAX_APPS];
    int n = apk_store_load(dat_path, tmp, APK_MAX_APPS - 1);
    if (n < 0) n = 0;
    if (n >= APK_MAX_APPS - 1) return 0;
    tmp[n] = *app;
    return apk_store_save(dat_path, tmp, n + 1);
}

int apk_store_remove(const char *dat_path, const char *folder)
{
    SavedApp tmp[APK_MAX_APPS];
    int n = apk_store_load(dat_path, tmp, APK_MAX_APPS);
    int w = 0, i;
    for (i = 0; i < n; i++)
        if (strcmp(tmp[i].folder, folder) != 0)
            tmp[w++] = tmp[i];
    if (w == n) return 0;                   /* não encontrou */
    return apk_store_save(dat_path, tmp, w);
}
