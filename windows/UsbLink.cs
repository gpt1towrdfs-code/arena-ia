using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Link SOMENTE USB (USB tethering / RNDIS-NCM). Wi-Fi e Bluetooth nunca são
    /// utilizados: todo o tráfego (imagem MJPEG e mensagens JSON) passa pelo cabo
    /// USB para latência mínima. O celular expõe o servidor TCP na sub-rede USB
    /// (192.168.42.0/24 por padrão do Android); este helper localiza essa sub-rede
    /// no PC e encontra o celular dentro dela.
    /// </summary>
    public static class UsbLink
    {
        /// <summary>True para endereços da sub-rede USB padrão do Android (192.168.42.0/24).</summary>
        public static bool IsUsbSubnetAddress(IPAddress address)
        {
            if (address == null || address.AddressFamily != AddressFamily.InterNetwork)
            {
                return false;
            }
            byte[] b = address.GetAddressBytes();
            return b[0] == 192 && b[1] == 168 && b[2] == 42;
        }

        public static bool IsUsbSubnetAddress(string ip)
        {
            return IPAddress.TryParse(ip, out var a) && IsUsbSubnetAddress(a);
        }

        /// <summary>
        /// Endereço IPv4 local pertencente ao link USB-tethering, ou null quando
        /// o cabo / USB tethering não está ativo.
        /// </summary>
        public static IPAddress LocalUsbAddress()
        {
            var namedUsb = new List<IPAddress>();
            var subnetHits = new List<IPAddress>();
            foreach (var ni in SafeInterfaces())
            {
                if (ni.OperationalStatus != OperationalStatus.Up ||
                    ni.NetworkInterfaceType == NetworkInterfaceType.Loopback)
                {
                    continue;
                }
                bool nameSaysUsb = AdapterNameSaysUsb(ni);
                foreach (var ua in ni.GetIPProperties().UnicastAddresses)
                {
                    if (ua.Address.AddressFamily != AddressFamily.InterNetwork)
                    {
                        continue;
                    }
                    if (IsUsbSubnetAddress(ua.Address))
                    {
                        subnetHits.Add(ua.Address);
                    }
                    if (nameSaysUsb)
                    {
                        namedUsb.Add(ua.Address);
                    }
                }
            }
            // Prioridade: adaptador USB pelo nome (RNDIS/…); senão sub-rede 192.168.42.x.
            return namedUsb.FirstOrDefault() ?? subnetHits.FirstOrDefault();
        }

        private static IEnumerable<NetworkInterface> SafeInterfaces()
        {
            try
            {
                return NetworkInterface.GetAllNetworkInterfaces();
            }
            catch
            {
                return Array.Empty<NetworkInterface>();
            }
        }

        private static bool AdapterNameSaysUsb(NetworkInterface ni)
        {
            try
            {
                string s = (ni.Name + " " + ni.Description).ToLowerInvariant();
                if (s.Contains("bluetooth") || s.Contains("wi-fi") ||
                    s.Contains("wireless") || s.Contains("802.11"))
                {
                    return false;
                }
                return s.Contains("rndis") || s.Contains("remote ndis") ||
                       s.Contains("usb") || s.Contains("tether");
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// Encontra o celular através do cabo USB: tenta o IP informado (se válido),
        /// depois o gateway do link USB (no tethering o celular é o gateway) e por
        /// fim varre a sub-rede USB em paralelo procurando a porta do stream.
        /// </summary>
        public static async Task<IPAddress> DiscoverPhoneAsync(string preferredIp, int port,
            CancellationToken token = default)
        {
            var local = LocalUsbAddress();
            if (local == null)
            {
                return null; // sem USB — fora do modo permitido
            }

            if (!string.IsNullOrEmpty(preferredIp) && IsUsbSubnetAddress(preferredIp))
            {
                if (await ProbeAsync(preferredIp, port, 900, token))
                {
                    return IPAddress.Parse(preferredIp);
                }
            }

            // Gateway do adaptador USB = celular (no USB tethering o celular roteia).
            foreach (var ni in SafeInterfaces())
            {
                if (ni.OperationalStatus != OperationalStatus.Up)
                {
                    continue;
                }
                foreach (var gw in ni.GetIPProperties().GatewayAddresses)
                {
                    if (gw.Address.AddressFamily == AddressFamily.InterNetwork &&
                        IsUsbSubnetAddress(gw.Address) &&
                        await ProbeAsync(gw.Address.ToString(), port, 900, token))
                    {
                        return gw.Address;
                    }
                }
            }

            // Varredura paralela da sub-rede USB (máx. 254 hosts, ~350 ms cada).
            return await SweepAsync(local, port, token);
        }

        private static IEnumerable<string> SubnetHosts(IPAddress local)
        {
            byte[] b = local.GetAddressBytes();
            for (int i = 1; i <= 254; i++)
            {
                if (i == b[3])
                {
                    continue; // não testa a própria máquina
                }
                yield return b[0] + "." + b[1] + "." + b[2] + "." + i;
            }
        }

        private static async Task<IPAddress> SweepAsync(IPAddress local, int port, CancellationToken token)
        {
            var hosts = SubnetHosts(local).ToList();
            const int window = 64;
            for (int start = 0; start < hosts.Count && !token.IsCancellationRequested; start += window)
            {
                var chunk = hosts.Skip(start).Take(window).ToList();
                var tasks = chunk.Select(h => ProbeAsync(h, port, 350, token)).ToList();
                await Task.WhenAll(tasks);
                for (int i = 0; i < chunk.Count; i++)
                {
                    if (tasks[i].Result)
                    {
                        return IPAddress.Parse(chunk[i]);
                    }
                }
            }
            return null;
        }

        private static async Task<bool> ProbeAsync(string ip, int port, int timeoutMs, CancellationToken token)
        {
            try
            {
                using var client = new TcpClient();
                var connect = client.ConnectAsync(ip, port);
                var winner = await Task.WhenAny(connect, Task.Delay(timeoutMs, token));
                return winner == connect && client.Connected;
            }
            catch
            {
                return false;
            }
        }
    }
}
