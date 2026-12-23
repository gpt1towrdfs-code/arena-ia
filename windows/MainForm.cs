using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ArenaIa.PhoneWebcamTracker
{
    public class MainForm : Form
    {
        private readonly AppConfig _config;
        private readonly CameraReceiver _receiver = new CameraReceiver();
        private VirtualCameraService _virtualCam;
        private ObsClient _obs;
        private readonly Timer _timer = new Timer { Interval = 30 };

        private byte[] _rawJpeg;              // latest frame from the phone
        private byte[] _servedJpeg;           // latest JPEG served to OBS (with overlay if enabled)
        private JsonElement _landmarks;       // latest landmarks from the phone
        private Dictionary<string, string> _activeGestureMap;

        private PictureBox _picture;
        private Label _statusLabel;
        private Label _fpsLabel;
        private TextBox _ipText;
        private TextBox _portText;
        private TextBox _obsHostText;
        private TextBox _obsPortText;
        private TextBox _obsPassText;
        private RadioButton _rbHands;
        private RadioButton _rbFace;
        private RadioButton _rbBoth;
        private CheckBox _cbHands;
        private CheckBox _cbFace;
        private CheckBox _cbActions;
        private ListView _gestureList;
        private Button _btnConnect;
        private Button _btnDisconnect;
        private Button _btnStartVcam;
        private Button _btnStopVcam;
        private Button _btnSave;

        private int _framesThisSecond;
        private int _lastFpsSecond;

        public MainForm()
        {
            _config = AppConfig.Load();
            Text = "Phone Webcam Tracker — Windows";
            Width = 900;
            Height = 640;
            StartPosition = FormStartPosition.CenterScreen;

            BuildUi();
            LoadConfigIntoUi();
            WireReceiver();
            _timer.Tick += TimerTick;
            _timer.Start();

            // Modo SOMENTE USB: avisa logo de início se o cabo não está ativo.
            SetStatus(UsbLink.LocalUsbAddress() == null
                ? "Aguardando cabo USB (Compartilhamento USB)…"
                : "Pronto — conecte via USB");

            FormClosing += (s, e) =>
            {
                _timer.Stop();
                _receiver.Stop();
                _virtualCam?.Stop();
                _obs?.Dispose();
            };
        }

        // ------------------------------------------------------------------ UI

        private void BuildUi()
        {
            var tabs = new TabControl { Dock = DockStyle.Fill };

            // ---- Tab: Câmera ----
            var camPage = new TabPage("Câmera");
            var camTable = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4 };
            camTable.RowStyles.Add(new RowStyle(SizeType.Percent, 65));
            camTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            camTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            camTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));

            _picture = new PictureBox
            {
                Dock = DockStyle.Fill,
                SizeMode = PictureBoxSizeMode.StretchImage,
                BackColor = Color.Black
            };
            camTable.Controls.Add(_picture, 0, 0);

            var statusRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            _statusLabel = new Label
            {
                Text = "Inativo",
                AutoSize = true,
                Margin = new Padding(4, 6, 4, 0)
            };
            _fpsLabel = new Label
            {
                Text = "",
                AutoSize = true,
                Margin = new Padding(4, 6, 4, 0)
            };
            statusRow.Controls.Add(_statusLabel);
            statusRow.Controls.Add(_fpsLabel);
            camTable.Controls.Add(statusRow, 0, 1);

            var netRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            netRow.Controls.Add(new Label { Text = "IP USB:", AutoSize = true, Margin = new Padding(4, 4, 2, 0) });
            _ipText = new TextBox { Width = 160, Margin = new Padding(0, 4, 8, 0) };
            netRow.Controls.Add(_ipText);
            netRow.Controls.Add(new Label { Text = "Porta:", AutoSize = true, Margin = new Padding(4, 4, 2, 0) });
            _portText = new TextBox { Width = 70, Margin = new Padding(0, 4, 8, 0) };
            _btnConnect = new Button { Text = "Conectar", Margin = new Padding(4, 4, 8, 0), Width = 90 };
            _btnDisconnect = new Button { Text = "Desconectar", Margin = new Padding(4, 4, 0, 0), Width = 100 };
            netRow.Controls.Add(_btnConnect);
            netRow.Controls.Add(_btnDisconnect);
            camTable.Controls.Add(netRow, 0, 2);

            var vcamRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            vcamRow.Controls.Add(new Label
            {
                Text = "OBS (host:porta):",
                AutoSize = true,
                Margin = new Padding(4, 4, 2, 0)
            });
            _obsHostText = new TextBox { Width = 120, Margin = new Padding(0, 4, 4, 0) };
            _obsPortText = new TextBox { Width = 60, Margin = new Padding(0, 4, 4, 0) };
            vcamRow.Controls.Add(_obsHostText);
            vcamRow.Controls.Add(_obsPortText);
            vcamRow.Controls.Add(new Label { Text = "Senha:", AutoSize = true, Margin = new Padding(4, 4, 2, 0) });
            _obsPassText = new TextBox { Width = 120, Margin = new Padding(0, 4, 8, 0) };
            vcamRow.Controls.Add(_obsPassText);
            _btnStartVcam = new Button { Text = "Iniciar Câmera Virtual", Width = 160, Margin = new Padding(4, 4, 8, 0) };
            _btnStopVcam = new Button { Text = "Parar Câmera Virtual", Width = 160, Margin = new Padding(4, 4, 0, 0) };
            vcamRow.Controls.Add(_btnStartVcam);
            vcamRow.Controls.Add(_btnStopVcam);
            camTable.Controls.Add(vcamRow, 0, 3);

            camPage.Controls.Add(camTable);

            // ---- Tab: Configurações ----
            var cfgPage = new TabPage("Configurações");
            var cfgTable = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 8 };
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));
            cfgTable.RowStyles.Add(new RowStyle(SizeType.Absolute, 30));

            _rbHands = new RadioButton { Text = "Apenas Mãos", AutoSize = true, Margin = new Padding(10, 6, 0, 0) };
            _rbFace = new RadioButton { Text = "Apenas Rosto", AutoSize = true, Margin = new Padding(10, 6, 0, 0) };
            _rbBoth = new RadioButton { Text = "Mãos e Rosto", AutoSize = true, Margin = new Padding(10, 6, 0, 0) };
            var modeRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            modeRow.Controls.Add(new Label { Text = "Rastreamento:", AutoSize = true, Margin = new Padding(10, 8, 6, 0) });
            modeRow.Controls.Add(_rbHands);
            modeRow.Controls.Add(_rbFace);
            modeRow.Controls.Add(_rbBoth);
            cfgTable.Controls.Add(modeRow, 0, 0);

            _cbHands = new CheckBox { Text = "Processar rastreamento de mãos", AutoSize = true, Margin = new Padding(10, 6, 0, 0) };
            _cbFace = new CheckBox { Text = "Processar rastreamento de rosto", AutoSize = true, Margin = new Padding(10, 6, 0, 0) };
            var checkRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            checkRow.Controls.Add(_cbHands);
            checkRow.Controls.Add(_cbFace);
            cfgTable.Controls.Add(checkRow, 0, 1);

            _cbActions = new CheckBox
            {
                Text = "Executar ações de gestos no computador",
                AutoSize = true,
                Margin = new Padding(10, 6, 0, 0)
            };
            cfgTable.Controls.Add(_cbActions, 0, 2);

            var obsRow = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false };
            obsRow.Controls.Add(new Label { Text = "OBS host:", AutoSize = true, Margin = new Padding(10, 6, 2, 0) });
            obsRow.Controls.Add(_obsHostText);
            obsRow.Controls.Add(new Label { Text = "porta:", AutoSize = true, Margin = new Padding(4, 6, 2, 0) });
            obsRow.Controls.Add(_obsPortText);
            obsRow.Controls.Add(new Label { Text = "senha:", AutoSize = true, Margin = new Padding(4, 6, 2, 0) });
            obsRow.Controls.Add(_obsPassText);
            cfgTable.Controls.Add(obsRow, 0, 3);

            cfgTable.Controls.Add(new Label
            {
                Text = "Mapeamento de gestos (sincronizado do celular; edite lá e salve):",
                Dock = DockStyle.Fill,
                Margin = new Padding(10, 6, 0, 0)
            }, 0, 4);

            _gestureList = new ListView
            {
                Dock = DockStyle.Fill,
                View = View.Details,
                FullRowSelect = true
            };
            _gestureList.Columns.Add("Gesto", 140);
            _gestureList.Columns.Add("Ação", 200);
            cfgTable.Controls.Add(_gestureList, 0, 5);

            _btnSave = new Button { Text = "Salvar Configuração", Width = 180, Margin = new Padding(10, 0, 0, 6) };
            cfgTable.Controls.Add(_btnSave, 0, 6);

            cfgTable.Controls.Add(new Label
            {
                Text = "OBS: para usar a câmera virtual, tenha o OBS Studio aberto com o obs-websocket ativo.",
                Dock = DockStyle.Fill,
                ForeColor = Color.Gray
            }, 0, 7);

            cfgPage.Controls.Add(cfgTable);

            tabs.TabPages.Add(camPage);
            tabs.TabPages.Add(cfgPage);
            Controls.Add(tabs);

            // ---- Events ----
            _btnConnect.Click += (s, e) => Connect();
            _btnDisconnect.Click += (s, e) =>
            {
                _receiver.Stop();
                SetStatus("Desconectado");
            };
            _btnStartVcam.Click += async (s, e) => await StartVirtualCamera();
            _btnStopVcam.Click += async (s, e) => await StopVirtualCamera();
            _btnSave.Click += (s, e) => SaveConfigFromUi();

            _rbHands.CheckedChanged += (s, e) => SyncChecksFromRadios();
            _rbFace.CheckedChanged += (s, e) => SyncChecksFromRadios();
            _rbBoth.CheckedChanged += (s, e) => SyncChecksFromRadios();
        }

        private void SyncChecksFromRadios()
        {
            if (_rbHands.Checked)
            {
                _cbHands.Checked = true;
                _cbFace.Checked = false;
            }
            else if (_rbFace.Checked)
            {
                _cbHands.Checked = false;
                _cbFace.Checked = true;
            }
            else
            {
                _cbHands.Checked = true;
                _cbFace.Checked = true;
            }
        }

        private void LoadConfigIntoUi()
        {
            // Modo SOMENTE USB: um IP antigo de Wi-Fi (192.168.1.x etc.) é descartado.
            _ipText.Text = UsbLink.IsUsbSubnetAddress(_config.PhoneIp) ? _config.PhoneIp : "";
            _portText.Text = _config.PhonePort.ToString();
            _obsHostText.Text = _config.ObsHost;
            _obsPortText.Text = _config.ObsPort.ToString();
            _obsPassText.Text = _config.ObsPassword;
            _cbActions.Checked = _config.ActionsEnabled;
            _cbHands.Checked = _config.HandsProcessing;
            _cbFace.Checked = _config.FaceProcessing;
            SyncRadiosFromChecks();
            RefreshGestureList();
        }

        private void SyncRadiosFromChecks()
        {
            if (_cbHands.Checked && _cbFace.Checked)
            {
                _rbBoth.Checked = true;
            }
            else if (_cbHands.Checked)
            {
                _rbHands.Checked = true;
            }
            else
            {
                _rbFace.Checked = true;
            }
        }

        private void RefreshGestureList()
        {
            _gestureList.BeginUpdate();
            _gestureList.Items.Clear();
            var map = _activeGestureMap ?? _config.GestureMap;
            foreach (var kv in map)
            {
                _gestureList.Items.Add(kv.Key, kv.Value);
            }
            _gestureList.EndUpdate();
        }

        private void SaveConfigFromUi()
        {
            if (int.TryParse(_portText.Text, out int port))
            {
                _config.PhonePort = port;
            }
            if (int.TryParse(_obsPortText.Text, out int obsPort))
            {
                _config.ObsPort = obsPort;
            }
            _config.PhoneIp = _ipText.Text.Trim();
            _config.ObsHost = _obsHostText.Text.Trim();
            _config.ObsPassword = _obsPassText.Text;
            _config.HandsProcessing = _cbHands.Checked;
            _config.FaceProcessing = _cbFace.Checked;
            _config.ActionsEnabled = _cbActions.Checked;
            _config.Save();
            SetStatus("Configuração salva");
        }

        private void SetStatus(string text)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action(() => _statusLabel.Text = text));
            }
            else
            {
                _statusLabel.Text = text;
            }
        }

        // ------------------------------------------------------------------ receiver wiring

        private void WireReceiver()
        {
            _receiver.ConnectionChanged += connected =>
            {
                SetStatus(connected ? "Conectado via USB" : "Desconectado (USB)");
            };
            _receiver.HelloReceived += hello =>
            {
                // Sync the gesture map from the phone config.
                if (hello.TryGetProperty("config", out var cfg)
                    && cfg.TryGetProperty("gestures", out var gestures)
                    && gestures.ValueKind == JsonValueKind.Object)
                {
                    var map = new Dictionary<string, string>();
                    foreach (var prop in gestures.EnumerateObject())
                    {
                        map[prop.Name] = prop.Value.GetString();
                    }
                    _activeGestureMap = map;
                }
                RefreshGestureList();
            };
            _receiver.FrameReceived += jpeg =>
            {
                _rawJpeg = jpeg;
                RenderOverlayIfNeeded();
            };
            _receiver.LandmarksReceived += landmarks =>
            {
                _landmarks = landmarks;
            };
            _receiver.GestureReceived += (gesture, hand, x, y) =>
            {
                if (!_config.ActionsEnabled)
                {
                    return;
                }
                bool isFaceGesture = gesture == "FaceDetected" || gesture == "MouthOpen";
                bool allowed = isFaceGesture ? _config.FaceProcessing : _config.HandsProcessing;
                if (!allowed)
                {
                    return;
                }
                var map = _activeGestureMap ?? _config.GestureMap;
                if (map.TryGetValue(gesture, out string action) && action != "none")
                {
                    GestureActions.Execute(action, x, y);
                }
            };
        }

        private void RenderOverlayIfNeeded()
        {
            byte[] raw = _rawJpeg;
            if (raw == null)
            {
                return;
            }
            _servedJpeg = OverlayRenderer.Render(raw, _landmarks, _config.HandsProcessing, _config.FaceProcessing);
            _virtualCam?.SetFrame(_servedJpeg);
        }

        private void TimerTick(object sender, EventArgs e)
        {
            byte[] served = _servedJpeg ?? _rawJpeg;
            if (served != null)
            {
                try
                {
                    using var ms = new MemoryStream(served);
                    var img = System.Drawing.Image.FromStream(ms);
                    if (_picture.Image != null)
                    {
                        _picture.Image.Dispose();
                    }
                    _picture.Image = img;
                    _framesThisSecond++;
                }
                catch { }
            }

            int now = Environment.TickCount;
            if (now - _lastFpsSecond >= 1000)
            {
                _fpsLabel.Text = _framesThisSecond + " fps";
                _framesThisSecond = 0;
                _lastFpsSecond = now;
            }
        }

        // ------------------------------------------------------------------ streaming

        private async void Connect()
        {
            // Modo SOMENTE USB (cabo + compartilhamento USB). Wi-Fi e Bluetooth
            // não são utilizados — latência mínima para a imagem e os dados.
            if (UsbLink.LocalUsbAddress() == null)
            {
                SetStatus("Conecte o cabo USB e ative o Compartilhamento USB (tethering) no celular");
                return;
            }

            int port = int.TryParse(_portText.Text, out int p) && p > 0 ? p : 8765;
            string typed = _ipText.Text.Trim();
            if (typed.Length > 0 && !UsbLink.IsUsbSubnetAddress(typed))
            {
                SetStatus("Bloqueado: somente USB é permitido (rede 192.168.42.x do cabo)");
                return;
            }

            _btnConnect.Enabled = false;
            SetStatus("Procurando o celular no cabo USB…");
            IPAddress phone = await UsbLink.DiscoverPhoneAsync(typed, port);
            _btnConnect.Enabled = true;
            if (phone == null)
            {
                SetStatus("Celular não encontrado via USB — confira o cabo e o Compartilhamento USB.");
                return;
            }

            _ipText.Text = phone.ToString();
            _config.PhoneIp = phone.ToString();
            _config.PhonePort = port;
            _config.Save();
            _receiver.Start(phone.ToString(), port);
            SetStatus("Conectando via USB…");
        }

        private async Task StartVirtualCamera()
        {
            if (_virtualCam == null)
            {
                var overlayPath = Path.Combine(AppContext.BaseDirectory, "assets", "overlay.html");
                _virtualCam = new VirtualCameraService(overlayPath);
            }
            if (!_virtualCam.IsRunning)
            {
                int overlayPort = _config.OverlayPort;
                try
                {
                    _virtualCam.Start(overlayPort);
                }
                catch
                {
                    SetStatus("Não foi possível iniciar o servidor local");
                    return;
                }
            }

            if (_obs == null || !_obs.IsConnected)
            {
                _obs?.Dispose();
                _obs = new ObsClient();
                bool ok = await _obs.ConnectAsync(_obsHostText.Text.Trim(),
                    int.Parse(_obsPortText.Text.Trim()), _obsPassText.Text);
                if (!ok)
                {
                    SetStatus("OBS não encontrado. Abra o OBS com o obs-websocket ativo (porta 4455).");
                    return;
                }
            }

            string url = "http://127.0.0.1:" + _config.OverlayPort + "/";
            var ensure = await _obs.EnsureBrowserSourceAsync(url);
            if (!ensure.Ok)
            {
                SetStatus("Falha ao criar a fonte no OBS: " + ensure.Error);
                return;
            }
            var started = await _obs.StartVirtualCam();
            if (!started.Ok)
            {
                SetStatus("Falha ao iniciar a câmera virtual: " + started.Error);
                return;
            }
            SetStatus("Câmera virtual ativa — use o celular como webcam");
        }

        private async Task StopVirtualCamera()
        {
            if (_obs != null && _obs.IsConnected)
            {
                await _obs.StopVirtualCam();
            }
            SetStatus("Câmera virtual desativada");
        }
    }
}
