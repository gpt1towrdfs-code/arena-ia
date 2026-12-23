using System;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Text.Json;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// TCP client that receives the MJPEG + JSON stream from the phone.
    /// Framing protocol (docs/PROTOCOL.md): 4-byte big-endian length + payload.
    /// Payloads starting with '{' are JSON; anything else is a JPEG frame.
    /// Reconnects automatically while running.
    /// </summary>
    public class CameraReceiver
    {
        public event Action<byte[]> FrameReceived;
        public event Action<JsonElement> LandmarksReceived;
        public event Action<string, int, double, double> GestureReceived;
        public event Action<JsonElement> HelloReceived;
        public event Action<bool> ConnectionChanged;

        private Thread _thread;
        private CancellationTokenSource _cts;
        private TcpClient _client;

        public bool IsConnected => _client != null && _client.Connected;

        public void Start(string ip, int port)
        {
            Stop();
            // Modo SOMENTE USB (ADB): só se conecta ao túnel em loopback —
            // qualquer IP direto (Wi-Fi etc.) é bloqueado.
            if (!System.Net.IPAddress.TryParse(ip, out var target)
                || !System.Net.IPAddress.IsLoopback(target))
            {
                DebugLog("Conexão bloqueada (fora do túnel ADB): " + ip);
                ConnectionChanged?.Invoke(false);
                return;
            }
            _cts = new CancellationTokenSource();
            _thread = new Thread(() => Loop(ip, port, _cts.Token))
            {
                IsBackground = true,
                Name = "CameraReceiver"
            };
            _thread.Start();
        }

        public void Stop()
        {
            _cts?.Cancel();
            try { _client?.Close(); } catch { }
            _thread?.Join(1000);
            _thread = null;
            _cts = null;
            _client = null;
        }

        private void Loop(string ip, int port, CancellationToken token)
        {
            while (!token.IsCancellationRequested)
            {
                try
                {
                    _client = new TcpClient();
                    var asyncResult = _client.BeginConnect(ip, port, null, null);
                    bool completed = asyncResult.AsyncWaitHandle.WaitOne(5000);
                    if (!completed)
                    {
                        _client.Close();
                        _client = null;
                        Thread.Sleep(2000);
                        continue;
                    }
                    _client.EndConnect(asyncResult);
                    ConnectionChanged?.Invoke(true);
                    ReceiveLoop(_client.GetStream(), token);
                }
                catch (Exception ex)
                {
                    DebugLog("Connection error: " + ex.Message);
                }
                finally
                {
                    try { _client?.Close(); } catch { }
                    _client = null;
                    ConnectionChanged?.Invoke(false);
                }
                if (!token.IsCancellationRequested)
                {
                    Thread.Sleep(3000); // reconnect backoff
                }
            }
        }

        private void ReceiveLoop(NetworkStream stream, CancellationToken token)
        {
            byte[] lengthBuf = new byte[4];
            while (!token.IsCancellationRequested)
            {
                if (!ReadExact(stream, lengthBuf, 4, token))
                {
                    return;
                }
                int len = BitConverter.ToInt32(lengthBuf, 0);
                if (len <= 0 || len > 64 * 1024 * 1024)
                {
                    return;
                }
                byte[] payload = new byte[len];
                if (!ReadExact(stream, payload, len, token))
                {
                    return;
                }
                if (payload.Length > 0 && payload[0] == (byte) '{')
                {
                    try
                    {
                        using var doc = JsonDocument.Parse(payload);
                        var root = doc.RootElement.Clone();
                        string type = root.GetProperty("type").GetString();
                        switch (type)
                        {
                            case "hello":
                                HelloReceived?.Invoke(root);
                                break;
                            case "landmarks":
                                LandmarksReceived?.Invoke(root);
                                break;
                            case "gesture":
                                string gesture = root.GetProperty("gesture").GetString();
                                int hand = root.TryGetProperty("hand", out var h)
                                    ? h.GetInt32() : -1;
                                double x = root.TryGetProperty("x", out var px)
                                    ? px.GetDouble() : 0;
                                double y = root.TryGetProperty("y", out var py)
                                    ? py.GetDouble() : 0;
                                GestureReceived?.Invoke(gesture, hand, x, y);
                                break;
                        }
                    }
                    catch (Exception ex)
                    {
                        DebugLog("Bad JSON message: " + ex.Message);
                    }
                }
                else
                {
                    FrameReceived?.Invoke(payload);
                }
            }
        }

        private static bool ReadExact(NetworkStream stream, byte[] buffer, int count, CancellationToken token)
        {
            int read = 0;
            while (read < count)
            {
                if (token.IsCancellationRequested)
                {
                    return false;
                }
                int n = stream.Read(buffer, read, count - read);
                if (n <= 0)
                {
                    return false;
                }
                read += n;
            }
            return true;
        }

        public static void DebugLog(string message)
        {
            Console.WriteLine("[CameraReceiver] " + message);
        }
    }
}
