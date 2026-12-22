using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Minimal HTTP server (TcpListener, no admin rights required) that serves:
    ///   GET /           -> overlay.html (OBS browser source page)
    ///   GET /frame.jpg  -> the latest JPEG (video + optional tracking overlay)
    ///   GET /health     -> "ok"
    /// OBS's browser source loads this page and displays the stream, which the
    /// OBS Virtual Camera then exposes to Zoom / Meet / OBS / etc.
    /// </summary>
    public class VirtualCameraService
    {
        private TcpListener _listener;
        private Thread _thread;
        private CancellationTokenSource _cts;
        private volatile byte[] _frame;
        private string _overlayHtml;

        public bool IsRunning => _listener != null;
        public int Port { get; private set; }

        public VirtualCameraService(string overlayHtmlPath)
        {
            try
            {
                _overlayHtml = File.ReadAllText(overlayHtmlPath);
            }
            catch
            {
                _overlayHtml = "<html><body style=\"background:#000;color:#fff\">Phone Webcam Tracker</body></html>";
            }
        }

        public void Start(int port)
        {
            if (_listener != null)
            {
                return;
            }
            _cts = new CancellationTokenSource();
            _listener = new TcpListener(IPAddress.Loopback, port);
            _listener.Start();
            Port = port;
            _thread = new Thread(() => AcceptLoop(_cts.Token))
            {
                IsBackground = true,
                Name = "VirtualCameraHttp"
            };
            _thread.Start();
        }

        public void Stop()
        {
            try { _listener?.Stop(); } catch { }
            _cts?.Cancel();
            _listener = null;
        }

        public void SetFrame(byte[] jpeg)
        {
            _frame = jpeg;
        }

        private void AcceptLoop(CancellationToken token)
        {
            while (!token.IsCancellationRequested)
            {
                TcpClient client;
                try
                {
                    client = _listener.AcceptTcpClient();
                }
                catch
                {
                    return;
                }
                ThreadPool.QueueUserWorkItem(_ => HandleClient(client), token);
            }
        }

        private void HandleClient(TcpClient client)
        {
            try
            {
                using var stream = client.GetStream();
                using var reader = new StreamReader(stream, Encoding.ASCII, false, 4096, leaveOpen: true);
                string requestLine = reader.ReadLine();
                if (requestLine == null)
                {
                    return;
                }
                string[] parts = requestLine.Split(' ');
                string path = parts.Length > 1 ? parts[1] : "/";

                string body;
                string contentType;
                if (path.StartsWith("/frame.jpg"))
                {
                    byte[] frame = _frame;
                    if (frame == null)
                    {
                        WriteResponse(stream, 204, "text/plain", new byte[0]);
                        return;
                    }
                    WriteResponse(stream, 200, "image/jpeg", frame);
                    return;
                }
                else if (path.StartsWith("/health"))
                {
                    body = "ok";
                    contentType = "text/plain";
                }
                else // "/"
                {
                    body = _overlayHtml;
                    contentType = "text/html; charset=utf-8";
                }

                var bytes = Encoding.UTF8.GetBytes(body);
                WriteResponse(stream, 200, contentType, bytes);
            }
            catch
            {
            }
            finally
            {
                try { client.Close(); } catch { }
            }
        }

        private static void WriteResponse(NetworkStream stream, int status, string contentType, byte[] body)
        {
            var header = new StringBuilder();
            header.Append("HTTP/1.1 ").Append(status).Append(" OK\r\n");
            header.Append("Content-Type: ").Append(contentType).Append("\r\n");
            header.Append("Content-Length: ").Append(body.Length).Append("\r\n");
            header.Append("Cache-Control: no-store\r\n");
            header.Append("Connection: close\r\n\r\n");
            var headerBytes = Encoding.ASCII.GetBytes(header.ToString());
            stream.Write(headerBytes, 0, headerBytes.Length);
            stream.Write(body, 0, body.Length);
            stream.Flush();
        }
    }
}
