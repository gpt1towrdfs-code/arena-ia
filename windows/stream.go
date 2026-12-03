//go:build windows

package main

import (
	"bufio"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"log"
	"math/rand"
	"net"
	"sync"
	"sync/atomic"
	"time"
)

// Protocolo (compatível com o app Android):
//
//	celular -> PC : primeira linha "VRMB1 <PIN>\n"  (handshake)
//	               depois, linhas JSON de entrada (pose / gesto / comando)
//	PC -> celular : frames binários [uint32 tamanho BE][JPEG]
//
// O canal é full-duplex no mesmo socket TCP: texto de um lado, binário do outro.

type client struct {
	conn net.Conn
	out  chan []byte
	done chan struct{}
}

type pose struct {
	Yaw   float64 `json:"yaw"`
	Pitch float64 `json:"pitch"`
	Roll  float64 `json:"roll"`
	X     float64 `json:"x"`
	Y     float64 `json:"y"`
	Pinch bool    `json:"pinch"`
}

type command struct {
	Type   string  `json:"type"`   // "pose" | "cmd" | "hello"
	Action string  `json:"action"` // click | down | up | escape | scroll
	Value  float64 `json:"value"`
	Pose   *pose   `json:"pose,omitempty"`
}

type Stats struct {
	mu          sync.Mutex
	FPS         float64
	KBPS        float64
	FramesTotal int64
	FramesDrop  int64
	LastClient  string
	LastSeen    time.Time
}

func (s *Stats) snapshot() map[string]any {
	s.mu.Lock()
	defer s.mu.Unlock()
	return map[string]any{
		"fps":         round1(s.FPS),
		"kbps":        round1(s.KBPS),
		"frames":      s.FramesTotal,
		"dropped":     s.FramesDrop,
		"last_client": s.LastClient,
		"last_seen_s": int(time.Since(s.LastSeen).Seconds()),
	}
}

func round1(f float64) float64 {
	return float64(int(f*10+0.5)) / 10
}

type Server struct {
	// OnEvent permite que a UI mostre conexões/desconexões em tempo real.
	OnEvent func(string)

	pin   atomic.Value // string
	ln    net.Listener
	mu    sync.Mutex
	conns map[*client]struct{}

	fps     atomic.Int32
	quality atomic.Int32
	width   atomic.Int32
	mouse   atomic.Bool

	stats Stats
}

func NewServer(addr, pin string) (*Server, error) {
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		return nil, err
	}
	s := &Server{ln: ln, conns: map[*client]struct{}{}}
	s.pin.Store(pin)
	s.fps.Store(30)
	s.quality.Store(60)
	s.width.Store(1280)
	s.mouse.Store(true)
	return s, nil
}

func (s *Server) Addr() string { return s.ln.Addr().String() }

func (s *Server) emit(msg string) {
	if s.OnEvent != nil {
		s.OnEvent(msg)
	}
}
func (s *Server) PIN() string { return s.pin.Load().(string) }

func (s *Server) NewPIN() string {
	p := fmt.Sprintf("%04d", rand.Intn(10000))
	s.pin.Store(p)
	// derruba clientes antigos: eles terão que reconectar com o PIN novo
	s.mu.Lock()
	for c := range s.conns {
		_ = c.conn.Close()
	}
	s.mu.Unlock()
	return p
}

func (s *Server) Clients() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.conns)
}

func (s *Server) Accept() {
	for {
		conn, err := s.ln.Accept()
		if err != nil {
			return
		}
		go s.handle(conn)
	}
}

func (s *Server) handle(conn net.Conn) {
	_ = conn.SetReadDeadline(time.Now().Add(10 * time.Second))
	r := bufio.NewReader(conn)
	line, err := r.ReadString('\n')
	if err != nil {
		_ = conn.Close()
		return
	}
	// handshake: "VRMB1 1234"
	var proto, pin string
	_, _ = fmt.Sscanf(line, "%s %s", &proto, &pin)
	if proto != "VRMB1" || pin != s.PIN() {
		_, _ = conn.Write([]byte("ERR pin\n"))
		log.Printf("handshake recusado de %s (proto=%q pin=%q)", conn.RemoteAddr(), proto, pin)
		s.emit("Conexão recusada (PIN errado) de " + conn.RemoteAddr().String())
		_ = conn.Close()
		return
	}
	_, _ = conn.Write([]byte("OK\n"))
	_ = conn.SetReadDeadline(time.Time{})

	c := &client{conn: conn, out: make(chan []byte, 2), done: make(chan struct{})}
	s.mu.Lock()
	s.conns[c] = struct{}{}
	s.mu.Unlock()

	s.stats.mu.Lock()
	s.stats.LastClient = conn.RemoteAddr().String()
	s.stats.LastSeen = time.Now()
	s.stats.mu.Unlock()
	log.Printf("celular conectado: %s", conn.RemoteAddr())
	s.emit("Celular conectado: " + conn.RemoteAddr().String())

	go s.writer(c)
	s.reader(c)

	s.mu.Lock()
	delete(s.conns, c)
	s.mu.Unlock()
	_ = conn.Close()
	log.Printf("celular desconectado: %s", conn.RemoteAddr())
	s.emit("Celular desconectado: " + conn.RemoteAddr().String())
}

func (s *Server) writer(c *client) {
	for {
		select {
		case frame := <-c.out:
			_ = c.conn.SetWriteDeadline(time.Now().Add(5 * time.Second))
			var hdr [4]byte
			binary.BigEndian.PutUint32(hdr[:], uint32(len(frame)))
			if _, err := c.conn.Write(hdr[:]); err != nil {
				return
			}
			if _, err := c.conn.Write(frame); err != nil {
				return
			}
		case <-c.done:
			return
		}
	}
}

func (s *Server) reader(c *client) {
	defer close(c.done)
	sc := bufio.NewScanner(c.conn)
	sc.Buffer(make([]byte, 0, 8192), 64*1024)
	lastPose := pose{}
	for sc.Scan() {
		var cmd command
		if err := json.Unmarshal(sc.Bytes(), &cmd); err != nil {
			continue
		}
		s.stats.mu.Lock()
		s.stats.LastSeen = time.Now()
		s.stats.mu.Unlock()

		if cmd.Type == "pose" && cmd.Pose != nil {
			if s.mouse.Load() {
				// converte variação angular em deslocamento de cursor
				dx := int32((cmd.Pose.Yaw - lastPose.Yaw) * 900)
				dy := int32((cmd.Pose.Pitch - lastPose.Pitch) * 900)
				MoveMouse(clamp(dx, -120, 120), clamp(dy, -120, 120))
			}
			lastPose = *cmd.Pose
		}
		switch cmd.Action {
		case "click":
			if s.mouse.Load() {
				ClickLeft()
			}
		case "down":
			if s.mouse.Load() {
				LeftDown()
			}
		case "up":
			if s.mouse.Load() {
				LeftUp()
			}
		case "scroll":
			if s.mouse.Load() {
				Scroll(int32(cmd.Value))
			}
		case "escape":
			PressEscape()
		}
	}
}

func clamp(v, lo, hi int32) int32 {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

// Broadcast envia um frame JPEG para todos os celulares conectados.
func (s *Server) Broadcast(frame []byte) {
	s.mu.Lock()
	targets := make([]*client, 0, len(s.conns))
	for c := range s.conns {
		targets = append(targets, c)
	}
	s.mu.Unlock()

	for _, c := range targets {
		select {
		case c.out <- frame:
		default: // celular lento: descarta o frame (latência baixa > completude)
			s.stats.mu.Lock()
			s.stats.FramesDrop++
			s.stats.mu.Unlock()
		}
	}
	s.stats.mu.Lock()
	s.stats.FramesTotal++
	s.stats.mu.Unlock()
}

func (s *Server) UpdateFPS(fps, kbps float64) {
	s.stats.mu.Lock()
	s.stats.FPS = fps
	s.stats.KBPS = kbps
	s.stats.mu.Unlock()
}

func (s *Server) Stop() {
	_ = s.ln.Close()
	s.mu.Lock()
	for c := range s.conns {
		_ = c.conn.Close()
	}
	s.mu.Unlock()
}
