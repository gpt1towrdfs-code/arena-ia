/* =====================================================================
   APK Quick Tester — Parte 2/5
   apk_core.h — núcleo portátil (sem Win32):
     - validação de APK (zip + AndroidManifest.xml)
     - extração com progresso (miniz)
     - persistência dos aplicativos salvos (apps.dat)
     - helpers de FS / formatação
   Compila no Windows (mingw) e no Linux (para testes).
   ===================================================================== */
#ifndef APK_CORE_H
#define APK_CORE_H

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>

#define APK_MAX_APPS      512   /* máximo de aplicativos salvos na lista   */
#define APK_MAX_LISTDIR   512   /* máximo de entradas ao listar uma pasta  */
#define APK_NAME_LEN      256
#define APK_PATH_LEN      1200

typedef struct {
    char     name[APK_NAME_LEN];        /* nome de exibição (sem .apk)      */
    char     folder[APK_NAME_LEN];      /* pasta dentro de apps/            */
    char     apk_path[APK_PATH_LEN];    /* caminho do APK guardado (utf-8)  */
    uint64_t apk_size;                  /* tamanho do arquivo original      */
    uint64_t extracted_bytes;           /* bytes descompactados             */
    int64_t  extracted_at;              /* data/hora (epoch unix)           */
} SavedApp;

/* códigos de resultado */
enum {
    APK_OK              = 0,
    APK_ERR_OPEN        = 1,   /* não abre / não é um zip                       */
    APK_ERR_NO_MANIFEST = 2,   /* é zip mas não tem AndroidManifest.xml (não é APK) */
    APK_ERR_IO          = 3,   /* erro de escrita/disco                         */
    APK_ERR_SAFETY      = 4,   /* nome/caminho inseguro                         */
    APK_ERR_BUSY        = 5
};

/* ---- validação ----
   Retorna APK_OK se o arquivo existe, é um zip e contém AndroidManifest.xml.
   Em caso de APK_OK, *size_out recebe o tamanho do arquivo em bytes. */
int apk_validate(const char *apk_path_utf8, uint64_t *size_out);

/* ---- extração ---- */
typedef void (*apk_progress_cb)(uint64_t done_bytes, uint64_t total_bytes, void *user);

/* Extrai o APK para: apps_dir_utf8/<pasta única baseado em base_name_utf8>.
   - guarda também uma cópia do .apk original dentro dessa pasta
   - folder_out        : nome da pasta criada (dentro de apps_dir)
   - apk_copy_out      : caminho completo da cópia do .apk guardada
   - extracted_out     : bytes descompactados
   - cb                : progresso (pode ser NULL) — chamado da thread chamadora
   Segurança: entradas com "../", caminhos absolutos ou '\' são rejeitadas. */
int apk_extract(const char *apk_path_utf8,
                const char *apps_dir_utf8,
                const char *base_name_utf8,
                char *folder_out, size_t folder_out_sz,
                char *apk_copy_out, size_t apk_copy_out_sz,
                uint64_t *extracted_out,
                apk_progress_cb cb, void *user);

/* ---- persistência (apps.dat, UTF-8, campos separados por TAB) ---- */
int apk_store_load (const char *dat_path_utf8, SavedApp *out, int max_count);
int apk_store_save (const char *dat_path_utf8, const SavedApp *apps, int count);
int apk_store_add  (const char *dat_path_utf8, const SavedApp *app);
int apk_store_remove(const char *dat_path_utf8, const char *folder);

/* ---- helpers ---- */
void apk_format_size(uint64_t bytes, char *out, size_t sz);   /* "%.1f MB" etc. */
void apk_format_time(int64_t epoch,  char *out, size_t sz);   /* "dd/mm/aaaa hh:mm" */
void apk_sanitize_name(const char *in, char *out, size_t sz); /* nome seguro p/ pasta */
int  apk_name_is_safe(const char *s);                         /* sem "..", '/', '\' */

/* ---- FS (caminhos UTF-8) ---- */
FILE *apk_fopen_utf8(const char *path_utf8, const char *mode);  /* fopen com caminho UTF-8 */
int apk_path_exists(const char *path_utf8);
int apk_mkdirs(const char *path_utf8);                       /* cria níveis recursivamente */
int apk_file_size(const char *path_utf8, uint64_t *size_out);
/* lista uma pasta: preenche names[][APK_NAME_LEN] e is_dir[]; retorna a quantidade */
int apk_list_dir(const char *dir_utf8, char names[][APK_NAME_LEN], int *is_dir, int max);
int apk_rmtree(const char *path_utf8);                       /* apaga pasta recursivamente */

#ifdef _WIN32
/* conversões para a UI (resultados com malloc; liberar com free) */
wchar_t *apk_utf8_to_wide(const char *s);
char    *apk_wide_to_utf8(const wchar_t *ws);
#endif

#endif /* APK_CORE_H */
