using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Application settings, persisted as JSON in %APPDATA%\PhoneWebcamTracker.
    /// </summary>
    public class AppConfig
    {
        public bool HandsProcessing { get; set; } = true;
        public bool FaceProcessing { get; set; } = true;
        public bool ActionsEnabled { get; set; } = true;
        public string PhoneIp { get; set; } = "";
        public int PhonePort { get; set; } = 8765;
        public string ObsHost { get; set; } = "127.0.0.1";
        public int ObsPort { get; set; } = 4455;
        public string ObsPassword { get; set; } = "";
        public int OverlayPort { get; set; } = 8766;
        public Dictionary<string, string> GestureMap { get; set; }
            = new Dictionary<string, string>();

        private static string Path_ =>
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                         "PhoneWebcamTracker", "config.json");

        public void Save()
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path_));
                var json = JsonSerializer.Serialize(this,
                    new JsonSerializerOptions { WriteIndented = true });
                File.WriteAllText(Path_, json);
            }
            catch { }
        }

        public static AppConfig Load()
        {
            try
            {
                if (File.Exists(Path_))
                {
                    return JsonSerializer.Deserialize<AppConfig>(File.ReadAllText(Path_));
                }
            }
            catch { }
            return new AppConfig();
        }
    }
}
