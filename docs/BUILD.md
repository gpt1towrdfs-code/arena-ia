# Instruções de Compilação

Os binaários já compilados estão em [`../releases/`](../releases/). Este documento
mostra como reconstruí-los a partir do código-fonte.

- [1. Pré-requisitos](#1-pré-requisitos)
- [2. Android APK (API 21 / armeabi-v7a)](#2-android-apk-api-21--armeabi-v7a)
- [3. Windows EXE](#3-windows-exe)

---

## 1. Pré-requisitos

Os seguintes toolchains foram **baixados e instalados automaticamente** para construir
os artefatos deste projeto:

| Ferramenta | Como obtida | Observação |
|---|---|---|
| **JDK** | já presente no ambiente (Java 21; javap 11) | compilação Gradle/Java |
| **Android SDK** | cmdline-tools oficiais (`commandlinetools-linux-*.zip` do dl.google.com) | já incluídos `platform-tools`, `platforms;android-34`, `build-tools;34.0.0` |
| **Gradle** | distribuição oficial `gradle-8.7-bin.zip` (services.gradle.org) | compilador de build do APK |
| **.NET SDK 8** | canal de instalação oficial (can be installed via `dotnet-install`) | compilador do EXE Windows |

> O APK precisa do **NDK**? Não. O projeto usa apenas **AARs do MediaPipe** (que
> já contêm as bibliotecas nativas `armeabi-v7a`) e Java puro — **sem código C/C++**,
> portanto **nenhum NDK é necessário**.

---

## 2. Android APK (API 21 / armeabi-v7a)

### 2.1. Configuração

1. **JDK** (8 ou superior; o projeto usa `sourceCompatibility`/`targetCompatibility` 1.8).
2. **Android SDK** com:
   - `platforms;android-34`
   - `build-tools;34.0.0`
   - `platform-tools`
3. Crie `android/local.properties` com o caminho do SDK:

   ```properties
   sdk.dir=/caminho/para/android-sdk
   ```

   (o Gradle lê `sdk.dir` de `local.properties`).

### 2.2. Assinatura (keystore)

O build de release usa um **keystore de demonstração** gerado para o projeto:

- local: `android/app/keystore/arena-ia-demo.keystore`
- alias: `arenaia`
- senhas: `arenaia123`

Para gerar um keystore novo (substitua para uma distribuição real):

```bash
keytool -genkeypair -v \
  -keystore app/keystore/arena-ia-demo.keystore \
  -alias arenaia \
  -storepass arenaia123 -keypass arenaia123 \
  -dname "CN=Arena IA, OU=Dev, O=Arena, L=NA, ST=NA, C=BR" \
  -keyalg RSA -keysize 2048 -validity 10000
```

> **Aviso:** este keystore é uma chave de **demonstração**. Para um APK de produção,
> use sua própria chave — a chave de assinatura define quem pode atualizar o app.

### 2.3. Construir o APK

```bash
cd android
./gradlew assembleRelease --no-daemon
# ou, com a distribuição do Gradle instalada:
# gradle assembleRelease --no-daemon
```

Saída: `android/app/build/outputs/apk/release/app-release.apk`

### 2.4. Verificações importantes

- **ABI** — o APK deve conter **apenas** `lib/armeabi-v7a`:

  ```bash
  unzip -l app-release.apk | grep -E "lib/.*\.so"
  # esperado: linhas contendo "lib/armeabi-v7a/..." (nenhum arm64-v8a)
  ```

- **Assinatura**:

  ```bash
  build-tools/34.0.0/apksigner verify --print-certs app-release.apk
  ```

- **minSdk** — confirme `minSdkVersion 21` em `app/build.gradle` (Android 5.0.2).

> **Nota de dependências:** o projeto usa a **API legada MediaPipe Solutions 0.10.20**
> (`hands`, `facemesh`, `solution-core`). A nova API Tasks (`tasks-vision`) tem o
> `ImageGenerator` com libs nativas **apenas para `arm64-v8a`**, que **não** atende
> o requisito de 32 bits. A versão 0.10.20 do `solution-core` inclui
> `jni/armeabi-v7a` e suporta `minSdk 21`, sendo a opção verificada para o
> Galaxy M2.

---

## 3. Windows EXE

### 3.1. Construir

Requer o **.NET SDK 8**. Comando usado:

```bash
cd windows
dotnet publish -c Release -r win-x64 --self-contained \
  -p:PublishSingleFile=true \
  -p:EnableWindowsTargeting=true \
  -p:EnableCompressionInSingleFile=true \
  -o ../releases
```

Saída: `releases/PhoneWebcamTracker.exe` (executável único, autocontido).

### 3.2. Requisito de execução

- **OBS Studio** com o **obs-websocket** ativo (porta padrão `4455`,
  ver **Settings → Server** no OBS). O app cria a fonte *browser* no OBS e
  ativa a **câmera virtual** para aparecer em Zoom/Meet/etc.
- A página de overlay (`releases/assets/overlay.html`) deve estar na mesma pasta
  do `.exe` (o projeto já a coloca em `releases/assets/`).

---

## 4. Reposicionamento dos arquivos de release

Após as duas builds, os dois artefatos ficam em `releases/`:

```
releases/app-release.apk
releases/PhoneWebcamTracker.exe
releases/assets/overlay.html
```

E esses arquivos devem ser publicados na seção **Releases** do repositório GitHub
para que ambos sejam baixáveis/instaláveis.
