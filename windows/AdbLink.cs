using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading.Tasks;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Conexão SOMENTE USB via ADB (adb reverse tcp:PORT tcp:PORT).
    /// O PC encaminha localhost:PORT → celular localhost:PORT pelo cabo USB;
    /// o app Android escuta apenas em loopback, então Wi-Fi e Bluetooth não têm
    /// como alcançar o stream. Requer Depuração USB ativa e o PC autorizado
    /// (pop-up "Permitir" na primeira conexão).
    /// </summary>
    public static class AdbLink
    {
        /// <summary>Erro do ADB com mensagem pronta em PT-BR para a UI.</summary>
        public class AdbException : Exception
        {
            public AdbException(string message) : base(message) { }
        }

        /// <summary>
        /// Localiza o adb.exe: pasta platform-tools junto do EXE, PATH ou
        /// SDK padrão do Android (%LOCALAPPDATA%\Android\Sdk).
        /// </summary>
        public static string FindAdb()
        {
            var candidates = new List<string>();
            string baseDir = AppContext.BaseDirectory;
            candidates.Add(Path.Combine(baseDir, "platform-tools", "adb.exe"));
            candidates.Add(Path.Combine(baseDir, "adb.exe"));

            string pathVar = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (var dir in pathVar.Split(Path.PathSeparator))
            {
                if (!string.IsNullOrWhiteSpace(dir))
                {
                    candidates.Add(Path.Combine(dir.Trim(), "adb.exe"));
                }
            }

            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            candidates.Add(Path.Combine(local, "Android", "Sdk", "platform-tools", "adb.exe"));

            foreach (var c in candidates)
            {
                try
                {
                    if (File.Exists(c))
                    {
                        return c;
                    }
                }
                catch { }
            }
            return null;
        }

        /// <summary>
        /// Prepara o túnel USB via ADB: verifica o celular (cabo + Depuração USB +
        /// autorização), cria o reverse e propaga erros claros em PT-BR.
        /// Lança <see cref="AdbException"/> quando algo impede o túnel.
        /// </summary>
        public static async Task SetupReverseAsync(int port)
        {
            string adb = FindAdb();
            if (adb == null)
            {
                throw new AdbException(
                    "adb não encontrado — coloque a pasta platform-tools (com adb.exe) ao lado do EXE.");
            }

            string devices = await RunAdbAsync(adb, "devices", 10000);
            bool anyDevice = false;
            foreach (var line in devices.Split('\n').Select(l => l.Trim()))
            {
                if (line.Length == 0 || line.StartsWith("List of") || line.StartsWith("*"))
                {
                    continue;
                }
                var parts = line.Split('\t');
                if (parts.Length < 2)
                {
                    continue;
                }
                anyDevice = true;
                string state = parts[1].Trim();
                if (state == "unauthorized")
                {
                    throw new AdbException(
                        "Celular não autorizado — toque em \"Permitir\" na tela do celular.");
                }
                if (state == "offline")
                {
                    throw new AdbException("Celular offline — reconecte o cabo e tente de novo.");
                }
                if (state != "device")
                {
                    throw new AdbException("Estado do celular: " + state);
                }
            }
            if (!anyDevice)
            {
                throw new AdbException(
                    "Nenhum celular encontrado — conecte o cabo USB e ative a Depuração USB.");
            }

            await RunAdbAsync(adb, "reverse tcp:" + port + " tcp:" + port, 10000);
        }

        private static Task<string> RunAdbAsync(string adb, string args, int timeoutMs)
        {
            return Task.Run(() =>
            {
                var psi = new ProcessStartInfo
                {
                    FileName = adb,
                    Arguments = args,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };
                using var p = Process.Start(psi);
                if (p == null)
                {
                    throw new AdbException("Não foi possível executar o adb.");
                }
                string stdout = p.StandardOutput.ReadToEnd();
                string stderr = p.StandardError.ReadToEnd();
                if (!p.WaitForExit(timeoutMs))
                {
                    try { p.Kill(); } catch { }
                    throw new AdbException("adb não respondeu (" + args + ").");
                }
                if (p.ExitCode != 0)
                {
                    string msg = (stderr + "\n" + stdout).Trim();
                    throw new AdbException("adb falhou (" + args + "): " + msg);
                }
                return stdout;
            });
        }
    }
}
