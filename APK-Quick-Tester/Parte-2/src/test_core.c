/* =====================================================================
   APK Quick Tester — Parte 2/5
   test_core.c — testes do núcleo portátil (compilado p/ Linux)
   Cria APKs falsos (zip com AndroidManifest.xml), extrai, verifica,
   testa persistência e casos inválidos.
   ===================================================================== */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "apk_core.h"
#include "miniz.h"

static int g_fail = 0;

#define CHECK(cond, msg) do { \
    if (cond) { printf("  [OK]   %s\n", msg); } \
    else      { printf("  [FALHOU] %s\n", msg); g_fail++; } \
} while (0)

/* escreve um zip completo de verdade (com várias entradas) */
static void make_full_fake_apk(const char *path, const char *label)
{
    char tmpdata[256];
    snprintf(tmpdata, sizeof(tmpdata), "/tmp/apkqt_test_data_%s.bin", label);
    FILE *f = fopen(tmpdata, "wb");
    fputs(label, f);
    fputs(" | conteudo de teste para verificar a extracao byte a byte", f);
    int i;
    for (i = 0; i < 500; i++) fputc('A' + (i % 26), f);
    fclose(f);

    mz_zip_archive zip;
    memset(&zip, 0, sizeof(zip));
    remove(path);
    if (!mz_zip_writer_init_file(&zip, path, 0)) { printf("!! zip init falhou\n"); exit(1); }
    mz_zip_writer_add_file(&zip, "AndroidManifest.xml", tmpdata, NULL, 0, MZ_DEFAULT_LEVEL);
    mz_zip_writer_add_file(&zip, "classes.dex",        tmpdata, NULL, 0, MZ_DEFAULT_LEVEL);
    mz_zip_writer_add_file(&zip, "res/values/strings.xml", tmpdata, NULL, 0, MZ_DEFAULT_LEVEL);
    mz_zip_writer_add_file(&zip, "assets/pasta/imagem.png", tmpdata, NULL, 0, MZ_DEFAULT_LEVEL);
    mz_zip_writer_finalize_archive(&zip);
    mz_zip_writer_end(&zip);
    remove(tmpdata);
}

static void make_nonzip(const char *path)
{
    FILE *f = fopen(path, "wb");
    fputs("isto definitivamente nao e um arquivo zip apk", f);
    fclose(f);
}

static void make_zip_without_manifest(const char *path)
{
    char tmpdata[256];
    snprintf(tmpdata, sizeof(tmpdata), "/tmp/apkqt_test_data_zip.bin");
    FILE *f = fopen(tmpdata, "wb");
    fputs("arquivo zip sem manifest", f);
    fclose(f);
    mz_zip_archive zip;
    memset(&zip, 0, sizeof(zip));
    remove(path);
    mz_zip_writer_init_file(&zip, path, 0);
    mz_zip_writer_add_file(&zip, "outro.txt", tmpdata, NULL, 0, MZ_DEFAULT_LEVEL);
    mz_zip_writer_finalize_archive(&zip);
    mz_zip_writer_end(&zip);
    remove(tmpdata);
}

static uint64_t g_last_done = 0, g_last_total = 0;
static void progress_cb(uint64_t done, uint64_t total, void *user)
{
    (void)user;
    g_last_done = done;
    g_last_total = total;
}

static int file_has_content(const char *path, const char *needle)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char buf[2048];
    size_t n = fread(buf, 1, sizeof(buf) - 1, f);
    buf[n] = 0;
    fclose(f);
    return strstr(buf, needle) != NULL;
}

int main(void)
{
    system("rm -rf /tmp/apkqt_test && mkdir -p /tmp/apkqt_test/apps /tmp/apkqt_test/saves");
    const char *appsdir = "/tmp/apkqt_test/apps";
    const char *dat     = "/tmp/apkqt_test/apps.dat";
    char apkpath[256];
    snprintf(apkpath, sizeof(apkpath), "/tmp/apkqt_test/jogo_teste.apk");
    make_full_fake_apk(apkpath, "jogoteste");

    printf("== 1. validação ==\n");
    uint64_t sz = 0;
    int rc = apk_validate(apkpath, &sz);
    CHECK(rc == APK_OK, "apk_validate aceita zip com AndroidManifest.xml");
    CHECK(sz > 0, "tamanho do apk reportado");

    printf("== 2. extração ==\n");
    char folder[APK_NAME_LEN + 32], apk_copy[APK_PATH_LEN];
    uint64_t extracted = 0;
    rc = apk_extract(apkpath, appsdir, "jogo teste", folder, sizeof(folder),
                     apk_copy, sizeof(apk_copy), &extracted, progress_cb, NULL);
    CHECK(rc == APK_OK, "apk_extract retorna OK");
    CHECK(strcmp(folder, "jogo teste") == 0, "pasta criada com nome sanitizado");
    CHECK(g_last_total > 0 && g_last_done >= g_last_total, "progresso chegou a 100%%");

    char p1[600];
    snprintf(p1, sizeof(p1), "%s/%s/AndroidManifest.xml", appsdir, folder);
    CHECK(file_has_content(p1, "jogoteste"), "AndroidManifest.xml extraído com conteúdo correto");
    snprintf(p1, sizeof(p1), "%s/%s/res/values/strings.xml", appsdir, folder);
    CHECK(apk_path_exists(p1), "subpasta res/values criada");
    snprintf(p1, sizeof(p1), "%s/%s/assets/pasta/imagem.png", appsdir, folder);
    CHECK(apk_path_exists(p1), "subpasta assets/pasta criada");
    CHECK(apk_path_exists(apk_copy), "cópia do .apk original guardada");
    uint64_t copy_sz = 0, orig_sz = 0;
    apk_file_size(apk_copy, &copy_sz);
    apk_file_size(apkpath, &orig_sz);
    CHECK(copy_sz == orig_sz && orig_sz == sz, "cópia do apk tem o mesmo tamanho do original");

    printf("== 3. pasta única (extrair de novo) ==\n");
    char folder2[APK_NAME_LEN + 32], apk_copy2[APK_PATH_LEN];
    rc = apk_extract(apkpath, appsdir, "jogo teste", folder2, sizeof(folder2),
                     apk_copy2, sizeof(apk_copy2), &extracted, NULL, NULL);
    CHECK(rc == APK_OK && strcmp(folder2, "jogo teste_2") == 0, "segunda extração cria pasta _2");

    printf("== 4. arquivos inválidos ==\n");
    make_nonzip("/tmp/apkqt_test/basura.apk");
    rc = apk_validate("/tmp/apkqt_test/basura.apk", &sz);
    CHECK(rc == APK_ERR_OPEN, "não-zip rejeitado (APK_ERR_OPEN)");
    make_zip_without_manifest("/tmp/apkqt_test/falso.apk");
    rc = apk_validate("/tmp/apkqt_test/falso.apk", &sz);
    CHECK(rc == APK_ERR_NO_MANIFEST, "zip sem manifest rejeitado (APK_ERR_NO_MANIFEST)");
    rc = apk_validate("/tmp/apkqt_test/nao_existe.apk", &sz);
    CHECK(rc == APK_ERR_OPEN, "arquivo inexistente rejeitado");
    rc = apk_extract("/tmp/apkqt_test/basura.apk", appsdir, "x", folder, sizeof(folder),
                     apk_copy, sizeof(apk_copy), &extracted, NULL, NULL);
    CHECK(rc == APK_ERR_OPEN, "apk_extract rejeita não-zip");

    printf("== 5. persistência (apps.dat) ==\n");
    SavedApp a, b;
    memset(&a, 0, sizeof(a));
    snprintf(a.name, sizeof(a.name), "jogo teste");
    snprintf(a.folder, sizeof(a.folder), "%s", folder);
    snprintf(a.apk_path, sizeof(a.apk_path), "%s", apk_copy);
    a.apk_size = orig_sz;
    a.extracted_bytes = extracted;
    a.extracted_at = 1766400000; /* data fixa */
    CHECK(apk_store_add(dat, &a) == 1, "apk_store_add grava");
    memset(&b, 0, sizeof(b));
    snprintf(b.name, sizeof(b.name), "segundo app");
    snprintf(b.folder, sizeof(b.folder), "%s", folder2);
    snprintf(b.apk_path, sizeof(b.apk_path), "%s", apk_copy2);
    b.apk_size = orig_sz;
    b.extracted_bytes = 1234;
    b.extracted_at = 1766400001;
    CHECK(apk_store_add(dat, &b) == 1, "segundo add grava");

    SavedApp list[APK_MAX_APPS];
    int n = apk_store_load(dat, list, APK_MAX_APPS);
    CHECK(n == 2, "apk_store_load devolve 2 registros");
    CHECK(n >= 1 && strcmp(list[0].name, "jogo teste") == 0, "registro 1: nome correto");
    CHECK(n >= 1 && strcmp(list[0].folder, folder) == 0, "registro 1: pasta correta");
    CHECK(n >= 1 && strcmp(list[0].apk_path, apk_copy) == 0, "registro 1: caminho correto");
    CHECK(n >= 1 && list[0].apk_size == orig_sz, "registro 1: tamanho correto");
    CHECK(n >= 2 && list[1].extracted_bytes == 1234, "registro 2: bytes extraídos corretos");

    char tstr[64];
    apk_format_time(list[0].extracted_at, tstr, sizeof(tstr));
    printf("  (data formatada: %s)\n", tstr);
    apk_format_size(orig_sz, tstr, sizeof(tstr));
    printf("  (tamanho formatado: %s)\n", tstr);

    CHECK(apk_store_remove(dat, folder) == 1, "apk_store_remove remove registro");
    n = apk_store_load(dat, list, APK_MAX_APPS);
    CHECK(n == 1 && strcmp(list[0].folder, folder2) == 0, "após remover restam 1 registro correto");

    printf("== 6. segurança ==\n");
    rc = apk_extract(apkpath, appsdir, "../escapou", folder, sizeof(folder),
                     apk_copy, sizeof(apk_copy), &extracted, NULL, NULL);
    CHECK(rc == APK_ERR_SAFETY, "nome de pasta com '..' rejeitado");
    rc = apk_extract(apkpath, appsdir, "a/b", folder, sizeof(folder),
                     apk_copy, sizeof(apk_copy), &extracted, NULL, NULL);
    CHECK(rc == APK_ERR_SAFETY, "nome com '/' rejeitado");
    CHECK(!apk_name_is_safe("x..y"), "apk_name_is_safe detecta '..'");
    CHECK(!apk_name_is_safe("x/y"), "apk_name_is_safe detecta '/'");
    CHECK(apk_name_is_safe("Jogo legal (v2).ok"), "nomes normais passam");

    printf("== 7. rmtree ==\n");
    snprintf(p1, sizeof(p1), "%s/%s", appsdir, folder);
    CHECK(apk_path_exists(p1), "pasta existe antes do rmtree");
    CHECK(apk_rmtree(p1), "apk_rmtree apaga pasta");
    CHECK(!apk_path_exists(p1), "pasta não existe depois do rmtree");

    printf("\n%s\n", g_fail == 0 ? "TODOS OS TESTES PASSARAM ✔" : ">>> HÁ TESTES QUE FALHARAM <<<");
    return g_fail == 0 ? 0 : 1;
}
