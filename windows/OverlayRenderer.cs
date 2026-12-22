using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Text.Json;

namespace ArenaIa.PhoneWebcamTracker
{
    /// <summary>
    /// Decodes a received JPEG, draws the hand/face tracking overlay (when
    /// enabled) and re-encodes it for the virtual camera output.
    /// </summary>
    public static class OverlayRenderer
    {
        private static readonly Color HandColor = Color.FromArgb(255, 0, 230, 118);
        private static readonly Color FaceColor = Color.FromArgb(255, 255, 82, 82);

        // Hand skeleton connections (21 landmarks)
        private static readonly int[][] HandConnections =
        {
            new[] { 0, 1 }, new[] { 1, 2 }, new[] { 2, 3 }, new[] { 3, 4 },
            new[] { 0, 5 }, new[] { 5, 6 }, new[] { 6, 7 }, new[] { 7, 8 },
            new[] { 5, 9 }, new[] { 9, 10 }, new[] { 10, 11 }, new[] { 11, 12 },
            new[] { 9, 13 }, new[] { 13, 14 }, new[] { 14, 15 }, new[] { 15, 16 },
            new[] { 13, 17 }, new[] { 17, 18 }, new[] { 18, 19 }, new[] { 19, 20 },
            new[] { 0, 17 }
        };

        // Face contour subsets (MediaPipe face mesh indices)
        private static readonly int[][] FaceContours =
        {
            new[] { 10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
                    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
                    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109 },
            new[] { 70, 63, 105, 66, 107, 55, 50 },
            new[] { 300, 293, 334, 296, 336, 285, 282, 175 },
            new[] { 33, 263, 160, 158, 133, 144, 145, 157 },
            new[] { 362, 398, 384, 385, 386, 400, 373, 390 },
            new[] { 61, 78, 95, 88, 178, 87, 14, 312, 317, 40, 185 }
        };

        public static byte[] Render(byte[] jpeg, JsonElement landmarks, bool drawHands, bool drawFace)
        {
            if (landmarks.ValueKind == JsonValueKind.Undefined || (!drawHands && !drawFace))
            {
                return jpeg;
            }

            using var src = new MemoryStream(jpeg);
            using var image = Image.FromStream(src);
            using var bmp = new Bitmap(image);

            bool hasHands = landmarks.TryGetProperty("hands", out var hands)
                           && hands.ValueKind == JsonValueKind.Array && hands.GetArrayLength() > 0;
            bool hasFace = landmarks.TryGetProperty("face", out var faces)
                           && faces.ValueKind == JsonValueKind.Array && faces.GetArrayLength() > 0;

            if (!hasHands && !hasFace)
            {
                return jpeg;
            }

            using var g = Graphics.FromImage(bmp);
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;

            int width = bmp.Width;
            int height = bmp.Height;

            if (drawHands && hasHands)
            {
                using var handPen = new Pen(HandColor, Math.Max(2f, width / 320f));
                using var dotBrush = new SolidBrush(HandColor);
                foreach (var hand in hands.EnumerateArray())
                {
                    PointF[] pts = ReadLandmarks(hand, width, height);
                    if (pts == null)
                    {
                        continue;
                    }
                    foreach (var conn in HandConnections)
                    {
                        if (conn[0] < pts.Length && conn[1] < pts.Length)
                        {
                            g.DrawLine(handPen, pts[conn[0]], pts[conn[1]]);
                        }
                    }
                    float dot = Math.Max(2f, width / 200f);
                    foreach (var p in pts)
                    {
                        g.FillEllipse(dotBrush, p.X - dot / 2, p.Y - dot / 2, dot, dot);
                    }
                }
            }

            if (drawFace && hasFace)
            {
                using var facePen = new Pen(FaceColor, Math.Max(1.5f, width / 400f));
                using var dotBrush = new SolidBrush(FaceColor);
                foreach (var face in faces.EnumerateArray())
                {
                    PointF[] pts = ReadLandmarks(face, width, height);
                    if (pts == null)
                    {
                        continue;
                    }
                    foreach (var contour in FaceContours)
                    {
                        for (int i = 0; i < contour.Length - 1; i++)
                        {
                            if (contour[i] < pts.Length && contour[i + 1] < pts.Length)
                            {
                                g.DrawLine(facePen, pts[contour[i]], pts[contour[i + 1]]);
                            }
                        }
                    }
                    float dot = Math.Max(1f, width / 500f);
                    foreach (var p in pts)
                    {
                        g.FillEllipse(dotBrush, p.X - dot / 2, p.Y - dot / 2, dot, dot);
                    }
                }
            }

            return EncodeJpeg(bmp, 85);
        }

        private static PointF[] ReadLandmarks(JsonElement handOrFace, int width, int height)
        {
            if (handOrFace.ValueKind != JsonValueKind.Array)
            {
                return null;
            }
            var pts = new PointF[handOrFace.GetArrayLength()];
            int i = 0;
            foreach (var point in handOrFace.EnumerateArray())
            {
                if (point.ValueKind == JsonValueKind.Array && point.GetArrayLength() >= 2)
                {
                    float x = point[0].GetSingle();
                    float y = point[1].GetSingle();
                    pts[i++] = new PointF(x * width, y * height);
                }
            }
            return i == pts.Length ? pts : null;
        }

        private static byte[] EncodeJpeg(Bitmap bmp, int quality)
        {
            ImageCodecInfo[] codecs = ImageCodecInfo.GetImageEncoders();
            ImageCodecInfo jpeg = null;
            foreach (var c in codecs)
            {
                if (c.FormatID == Guid.Parse("{558C8FAE-4F71-4DED-9D25-58D93A07853B}"))
                {
                    jpeg = c;
                    break;
                }
            }
            using var ms = new MemoryStream();
            if (jpeg != null)
            {
                var ep = new EncoderParameters(1);
                ep.Param[0] = new EncoderParameter(Encoder.Quality, (long) quality);
                bmp.Save(ms, jpeg, ep);
            }
            else
            {
                bmp.Save(ms, ImageFormat.Jpeg);
            }
            return ms.ToArray();
        }
    }
}
