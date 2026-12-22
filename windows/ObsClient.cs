using System;
using System.Collections.Generic;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Minimal obs-websocket v5 client. Drives the OBS Virtual Camera:
    /// creates/reuses a browser source pointing at the local overlay page and
    /// starts/stops the virtual camera so any app (Zoom, Meet, OBS...) sees
    /// the phone as a regular webcam.
    ///
    /// Requires OBS Studio 28+ with "obs-websocket" enabled
    /// (OBS: Settings -> Server -> enable, default port 4455).
    /// </summary>
    public class ObsClient : IDisposable
    {
        private readonly ClientWebSocket _ws = new ClientWebSocket();
        private readonly Dictionary<string, TaskCompletionSource<JsonElement>> _pending =
            new Dictionary<string, TaskCompletionSource<JsonElement>>();
        private int _counter;
        private readonly object _sendLock = new object();
        private TaskCompletionSource<JsonElement> _helloTcs;
        private TaskCompletionSource<JsonElement> _identifiedTcs;

        public bool IsConnected => _ws.State == WebSocketState.Open;

        public async Task<bool> ConnectAsync(string host, int port, string password)
        {
            try
            {
                _helloTcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
                _identifiedTcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);

                var uri = new UriBuilder("ws")
                {
                    Host = host,
                    Port = port,
                    Path = "/"
                }.Uri;
                await _ws.ConnectAsync(uri, CancellationToken.None);
                var receiveTask = Task.Run(ReceiveLoop);

                // 1) Wait for Hello.
                JsonElement hello;
                try
                {
                    hello = await _helloTcs.Task.WaitAsync(TimeSpan.FromSeconds(5));
                }
                catch (TimeoutException)
                {
                    return false;
                }

                // 2) If the server requires authentication, answer Identify.
                if (hello.ValueKind == JsonValueKind.Object
                    && hello.TryGetProperty("authentication", out var auth)
                    && auth.ValueKind == JsonValueKind.Object)
                {
                    string salt = auth.GetProperty("salt").GetString();
                    string challenge = auth.GetProperty("challenge").GetString();
                    string hash = ComputeChallenge(salt, challenge, password ?? "");
                    var identify = JsonSerializer.SerializeToUtf8Bytes(
                        new { authentication = new { rpcVersion = 1, password = hash } });
                    await SendAsync(1, identify);
                    try
                    {
                        await _identifiedTcs.Task.WaitAsync(TimeSpan.FromSeconds(5));
                    }
                    catch (TimeoutException)
                    {
                        return false;
                    }
                }
                return true;
            }
            catch
            {
                return false;
            }
        }

        /// <summary>hash1 = SHA256(salt + password); auth = SHA256(hash1 + challenge).</summary>
        private static string ComputeChallenge(string salt, string challenge, string password)
        {
            string hash1 = Sha256Hex(salt + password);
            return Sha256Hex(hash1 + challenge);
        }

        private static string Sha256Hex(string input)
        {
            byte[] bytes = SHA256.HashData(Encoding.UTF8.GetBytes(input));
            var sb = new StringBuilder(bytes.Length * 2);
            foreach (byte b in bytes)
            {
                sb.Append(b.ToString("x2"));
            }
            return sb.ToString();
        }

        // ---- High level commands ----

        public async Task<(bool Ok, string Error)> TryRequest(string requestType, object payload,
            TimeSpan timeout = default)
        {
            string error = null;
            if (timeout == default)
            {
                timeout = TimeSpan.FromSeconds(4);
            }
            try
            {
                JsonElement resp = await RequestAsync(requestType, payload, timeout);
                if (resp.ValueKind == JsonValueKind.Object
                    && resp.TryGetProperty("requestStatus", out var status)
                    && status.TryGetProperty("result", out var result))
                {
                    bool ok = result.GetBoolean();
                    if (!ok && status.TryGetProperty("errorString", out var err))
                    {
                        error = err.GetString();
                    }
                    return (ok, error);
                }
                error = "resposta inválida";
                return (false, error);
            }
            catch (TimeoutException)
            {
                return (false, "timeout");
            }
            catch
            {
                return (false, "falha de comunicação");
            }
        }

        public async Task<(bool Ok, string Error)> EnsureBrowserSourceAsync(string url)
        {
            // Look for an existing source with our name.
            var (ok, error) = await TryRequest("GetSources", null);
            if (!ok)
            {
                return (false, error);
            }
            JsonElement resp = await RequestAsync("GetSources", null, TimeSpan.FromSeconds(4));
            bool found = false;
            if (resp.ValueKind == JsonValueKind.Object && resp.TryGetProperty("sources", out var sources))
            {
                foreach (var s in sources.EnumerateArray())
                {
                    if (s.TryGetProperty("sourceName", out var name)
                        && name.GetString() == "PhoneWebcamTracker")
                    {
                        found = true;
                        break;
                    }
                }
            }
            if (!found)
            {
                var payload = new Dictionary<string, object>
                {
                    ["sourceName"] = "PhoneWebcamTracker",
                    ["sourceKind"] = "browser",
                    ["sourceSettings"] = new Dictionary<string, object>
                    {
                        ["url"] = url,
                        ["width"] = 1280,
                        ["height"] = 720
                    }
                };
                var created = await TryRequest("CreateSource", payload);
                if (!created.Ok)
                {
                    return (false, created.Error);
                }
            }
            // Make sure it is visible.
            var vis = new Dictionary<string, object>
            {
                ["sourceName"] = "PhoneWebcamTracker",
                ["enabled"] = true
            };
            await TryRequest("SetSourceEnabled", vis);
            return (true, null);
        }

        public Task<(bool Ok, string Error)> StartVirtualCam() => TryRequest("StartVirtualCam", null);

        public Task<(bool Ok, string Error)> StopVirtualCam() => TryRequest("StopVirtualCam", null);

        // ---- WebSocket plumbing ----

        private async Task<JsonElement> RequestAsync(string requestType, object payload, TimeSpan timeout)
        {
            string id = "req-" + Interlocked.Increment(ref _counter);
            var tcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
            _pending[id] = tcs;

            byte[] payloadBytes;
            using (var ms = new System.IO.MemoryStream())
            {
                using var writer = new Utf8JsonWriter(ms);
                writer.WriteStartObject();
                writer.WriteString("requestType", requestType);
                writer.WriteString("requestId", id);
                if (payload != null)
                {
                    JsonSerializer.Serialize(writer, payload);
                }
                writer.WriteEndObject();
                writer.Flush();
                payloadBytes = ms.ToArray();
            }

            await SendAsync(6, payloadBytes);
            try
            {
                return await tcs.Task.WaitAsync(timeout);
            }
            finally
            {
                _pending.Remove(id);
            }
        }

        private async Task SendAsync(int op, byte[] payload)
        {
            var segment = new ArraySegment<byte>(payload);
            await _ws.SendAsync(segment, WebSocketMessageType.Text, true, CancellationToken.None);
        }

        private async Task ReceiveLoop()
        {
            var buffer = new byte[64 * 1024];
            while (_ws.State == WebSocketState.Open)
            {
                try
                {
                    var ms = new System.IO.MemoryStream();
                    WebSocketReceiveResult result;
                    do
                    {
                        result = await _ws.ReceiveAsync(new ArraySegment<byte>(buffer), CancellationToken.None);
                        if (result.MessageType == WebSocketMessageType.Close)
                        {
                            return;
                        }
                        ms.Write(buffer, 0, result.Count);
                    }
                    while (!result.EndOfMessage);

                    if (result.MessageType == WebSocketMessageType.Text)
                    {
                        using var doc = JsonDocument.Parse(ms.ToArray());
                        var root = doc.RootElement.Clone();
                        int op = root.GetProperty("op").GetInt32();
                        if (op == 0 && _helloTcs != null)
                        {
                            _helloTcs.TrySetResult(root.TryGetProperty("d", out var d1) ? d1 : default);
                        }
                        else if (op == 5 && _identifiedTcs != null)
                        {
                            _identifiedTcs.TrySetResult(default);
                        }
                        else if (op == 7 && root.TryGetProperty("d", out var d)
                                 && d.TryGetProperty("requestId", out var rid))
                        {
                            string id = rid.GetString();
                            if (_pending.TryGetValue(id, out var tcs))
                            {
                                tcs.TrySetResult(d);
                            }
                        }
                    }
                }
                catch
                {
                    return;
                }
            }
        }

        public void Dispose()
        {
            try { _ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "bye", CancellationToken.None); }
            catch { }
            _ws.Dispose();
        }
    }
}
