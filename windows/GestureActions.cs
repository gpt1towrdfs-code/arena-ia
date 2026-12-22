using System;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Forms;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Executes configurable system actions triggered by gestures:
    /// volume up/down, mute, play/pause (media keys via SendInput) and
    /// cursor move / click (user32).
    /// </summary>
    public static class GestureActions
    {
        // Virtual key codes
        private const uint VK_VOLUME_DOWN = 0xAE;
        private const uint VK_VOLUME_UP = 0xAF;
        private const uint VK_VOLUME_MUTE = 0xAD;
        private const uint VK_MEDIA_PLAY_PAUSE = 0xB3;

        private const uint KEYEVENTF_KEYUP = 0x0002;

        [DllImport("user32.dll", SetLastError = true)]
        private static extern uint SendInput(uint nInputs, INPUT[] inputs, int cbSize);

        [DllImport("user32.dll")]
        private static extern bool SetCursorPos(int x, int y);

        [DllImport("user32.dll")]
        private static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint cButtons, uint dwExtraInfo);

        private const uint MOUSEEVENTF_LEFTDOWN = 0x0002;
        private const uint MOUSEEVENTF_LEFTUP = 0x0004;

        [StructLayout(LayoutKind.Sequential)]
        private struct INPUT
        {
            public uint Type;
            public KEYBDINPUT Keybd;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct KEYBDINPUT
        {
            public ushort WVk;
            public ushort Scan;
            public uint Flags;
            public uint Time;
            public IntPtr ExtraInfo;
        }

        /// <summary>
        /// Executes an action. For cursor actions, x/y are normalised (0..1)
        /// hand positions; other actions ignore them.
        /// </summary>
        public static void Execute(string action, double x, double y)
        {
            try
            {
                switch (action)
                {
                    case "volume_up":
                        PressKey(VK_VOLUME_UP);
                        break;
                    case "volume_down":
                        PressKey(VK_VOLUME_DOWN);
                        break;
                    case "mute_toggle":
                        PressKey(VK_VOLUME_MUTE);
                        break;
                    case "play_pause":
                        PressKey(VK_MEDIA_PLAY_PAUSE);
                        break;
                    case "cursor_move":
                        int sx = (int) Math.Round(x * System.Windows.Forms.Screen.PrimaryScreen.Bounds.Width);
                        int sy = (int) Math.Round(y * System.Windows.Forms.Screen.PrimaryScreen.Bounds.Height);
                        SetCursorPos(sx, sy);
                        break;
                    case "cursor_click":
                        mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0);
                        mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0);
                        break;
                }
            }
            catch { }
        }

        private static void PressKey(uint vk)
        {
            var inputs = new INPUT[2];
            inputs[0].Type = 1; // INPUT_KEYBOARD
            inputs[0].Keybd = new KEYBDINPUT { WVk = (ushort) vk };
            inputs[1].Type = 1;
            inputs[1].Keybd = new KEYBDINPUT { WVk = (ushort) vk, Flags = KEYEVENTF_KEYUP };
            SendInput(2, inputs, Marshal.SizeOf<INPUT>());
        }
    }
}
