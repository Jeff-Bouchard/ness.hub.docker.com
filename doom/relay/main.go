// PrivateNess DOOM relay. GPL-2.0-or-later, like the Chocolate Doom engine and
// AndrewTKent/doom-lobby whose lobby protocol and page it serves. Wire format
// after cloudflare/doom-workers: [to uint32 LE][from uint32 LE] + payload.

package main

import (
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io/fs"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"

	"github.com/gorilla/websocket"
)

const (
	maxPlayers     = 4
	lobbyTTL       = 10 * time.Minute
	reconnectGrace = 10 * time.Second
	maxRooms       = 256 // [ness-hub] bound memory: lobbies are free to create
	idAlphabet     = "abcdefghijkmnpqrstuvwxyz23456789"
)

var roomIDPattern = regexp.MustCompile(`^[a-z0-9]{6}$`)
var playPathPattern = regexp.MustCompile(`^/play/[a-z0-9]{6}$`)
var upgrader = websocket.Upgrader{CheckOrigin: func(*http.Request) bool { return true }, ReadBufferSize: 4096, WriteBufferSize: 4096}

type player struct {
	conn     *websocket.Conn
	writeMu  sync.Mutex
	from     uint32
	name     string
	joinedAt time.Time
	phase    string
}

type disconnected struct {
	player *player
	timer  *time.Timer
}

type room struct {
	mu           sync.Mutex
	id           string
	players      map[*player]struct{}
	disconnected map[string]disconnected
	gameStarted  bool
	expiry       *time.Timer
}

type server struct {
	mu     sync.RWMutex
	rooms  map[string]*room
	root   string
	origin string
}

func newServer(root, origin string) *server {
	return &server{rooms: map[string]*room{}, root: root, origin: strings.TrimRight(origin, "/")}
}

func makeID() string {
	buf := make([]byte, 12)
	if _, err := rand.Read(buf); err != nil {
		panic(err)
	}
	out := make([]byte, 0, 6)
	for _, b := range buf {
		out = append(out, idAlphabet[int(b)%len(idAlphabet)])
		if len(out) == 6 {
			break
		}
	}
	return string(out)
}

// newRoom returns nil when maxRooms lobbies already exist.
// [ness-hub] Every lobby gets an expiry timer when it is created, not only
// when its last player leaves: a lobby created by POST /api/lobby that
// nobody ever joins used to live forever.
func (s *server) newRoom() *room {
	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.rooms) >= maxRooms {
		return nil
	}
	id := makeID()
	for s.rooms[id] != nil {
		id = makeID()
	}
	r := &room{id: id, players: map[*player]struct{}{}, disconnected: map[string]disconnected{}}
	r.expiry = time.AfterFunc(lobbyTTL, func() { s.deleteIfEmpty(r) })
	s.rooms[id] = r
	return r
}

func (s *server) getRoom(id string) *room { s.mu.RLock(); defer s.mu.RUnlock(); return s.rooms[id] }

func (s *server) deleteIfEmpty(r *room) {
	r.mu.Lock()
	empty := len(r.players) == 0 && len(r.disconnected) == 0
	r.mu.Unlock()
	if !empty {
		return
	}
	s.mu.Lock()
	if s.rooms[r.id] == r {
		delete(s.rooms, r.id)
	}
	s.mu.Unlock()
}

func (r *room) state() map[string]any {
	r.mu.Lock()
	defer r.mu.Unlock()
	seen := map[string]bool{}
	players := make([]map[string]any, 0)
	for p := range r.players {
		if !seen[p.name] {
			seen[p.name] = true
			players = append(players, map[string]any{"name": p.name, "joinedAt": p.joinedAt.UnixMilli()})
		}
	}
	return map[string]any{"type": "lobby_state", "players": players, "playerCount": len(players), "maxPlayers": maxPlayers, "gameStarted": r.gameStarted}
}

func (r *room) broadcast(value any) {
	data, _ := json.Marshal(value)
	r.mu.Lock()
	players := make([]*player, 0, len(r.players))
	for p := range r.players {
		players = append(players, p)
	}
	r.mu.Unlock()
	for _, p := range players {
		p.send(websocket.TextMessage, data)
	}
}

func (p *player) send(kind int, data []byte) error {
	p.writeMu.Lock()
	defer p.writeMu.Unlock()
	return p.conn.WriteMessage(kind, data)
}

func (s *server) addPlayer(r *room, conn *websocket.Conn, req *http.Request) *player {
	name := req.URL.Query().Get("name")
	if name == "" {
		name = fmt.Sprintf("Player %d", len(r.players)+1)
	}
	name = strings.TrimSpace(name)
	if len(name) > 16 {
		name = name[:16]
	}
	if name == "" {
		name = "Player"
	}
	phase := "lobby"
	if req.URL.Query().Get("phase") == "game" {
		phase = "game"
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	var p *player
	if old, ok := r.disconnected[name]; ok {
		old.timer.Stop()
		delete(r.disconnected, name)
		p = old.player
		p.conn = conn
		p.phase = phase
	} else {
		seen := map[string]bool{}
		for existing := range r.players {
			seen[existing.name] = true
		}
		if len(seen) >= maxPlayers {
			return nil
		}
		p = &player{conn: conn, name: name, joinedAt: time.Now(), phase: phase}
	}
	r.players[p] = struct{}{}
	return p
}

func (s *server) removePlayer(r *room, p *player) {
	r.mu.Lock()
	if _, ok := r.players[p]; !ok {
		r.mu.Unlock()
		return
	}
	delete(r.players, p)
	if r.gameStarted && p.phase == "game" && p.from != 0 {
		timer := time.AfterFunc(reconnectGrace, func() { r.mu.Lock(); delete(r.disconnected, p.name); r.mu.Unlock(); r.broadcast(r.state()) })
		r.disconnected[p.name] = disconnected{player: p, timer: timer}
	}
	empty := len(r.players) == 0 && len(r.disconnected) == 0
	r.mu.Unlock()
	r.broadcast(r.state())
	if empty {
		r.mu.Lock()
		if r.expiry != nil {
			r.expiry.Stop()
		}
		r.expiry = time.AfterFunc(lobbyTTL, func() { s.deleteIfEmpty(r) })
		r.mu.Unlock()
	}
}

func (s *server) wsHandler(w http.ResponseWriter, req *http.Request) {
	id := strings.TrimPrefix(req.URL.Path, "/api/ws/")
	if !roomIDPattern.MatchString(id) {
		http.Error(w, "Lobby not found", http.StatusNotFound)
		return
	}
	r := s.getRoom(id)
	if r == nil {
		http.Error(w, "Lobby not found", http.StatusNotFound)
		return
	}
	conn, err := upgrader.Upgrade(w, req, nil)
	if err != nil {
		return
	}
	p := s.addPlayer(r, conn, req)
	if p == nil {
		conn.WriteControl(websocket.CloseMessage, websocket.FormatCloseMessage(websocket.ClosePolicyViolation, "Lobby is full"), time.Now().Add(time.Second))
		conn.Close()
		return
	}
	r.broadcast(r.state())
	defer func() { conn.Close(); s.removePlayer(r, p) }()
	for {
		kind, data, err := conn.ReadMessage()
		if err != nil {
			return
		}
		if kind == websocket.TextMessage {
			s.handleControl(r, p, data)
			continue
		}
		if len(data) < 8 {
			continue
		}
		to, from := binary.LittleEndian.Uint32(data[0:4]), binary.LittleEndian.Uint32(data[4:8])
		r.mu.Lock()
		if p.from == 0 {
			p.from = from
		}
		// [ness-hub] A player keeps the node id of its first packet. A packet
		// claiming another id is dropped: without this, any guest could send
		// from=1,to=0 (the host's restart signal) and kick every player.
		if from != p.from {
			r.mu.Unlock()
			continue
		}
		if from == 1 && to == 0 {
			// The host's engine announces its server. Drop players left over
			// from an earlier game: those that already registered a node id.
			// [ness-hub] A guest that connected but has sent nothing yet is a
			// new player racing the host's start, not a leftover; upstream
			// closed it too, which made the guest's game fail at random.
			for other := range r.players {
				if other != p && other.from != 0 {
					other.conn.Close()
					delete(r.players, other)
				}
			}
			r.gameStarted = false
			r.mu.Unlock()
			r.broadcast(r.state())
			continue
		}
		targets := make([]*player, 0)
		for other := range r.players {
			if other != p && (to == 0xffffffff || other.from == to) {
				targets = append(targets, other)
				if to != 0xffffffff {
					break
				}
			}
		}
		r.mu.Unlock()
		for _, target := range targets {
			_ = target.send(websocket.BinaryMessage, data[4:])
		}
	}
}

func (s *server) handleControl(r *room, p *player, data []byte) {
	var msg map[string]any
	if json.Unmarshal(data, &msg) != nil {
		return
	}
	typ, _ := msg["type"].(string)
	r.mu.Lock()
	switch typ {
	case "name":
		if n, ok := msg["name"].(string); ok {
			n = strings.TrimSpace(n)
			if len(n) > 16 {
				n = n[:16]
			}
			if n != "" {
				p.name = n
			}
		}
	case "game_started":
		r.gameStarted = true
	}
	r.mu.Unlock()
	if typ == "chat" {
		text, _ := msg["text"].(string)
		if len(text) > 200 {
			text = text[:200]
		}
		r.broadcast(map[string]any{"type": "chat", "name": p.name, "text": text})
	} else {
		r.broadcast(r.state())
	}
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	data, _ := json.Marshal(value)
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.WriteHeader(status)
	_, _ = w.Write(data)
}

func (s *server) api(w http.ResponseWriter, r *http.Request) {
	if r.Method == "OPTIONS" {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
		w.WriteHeader(http.StatusNoContent)
		return
	}
	path := strings.TrimSuffix(r.URL.Path, "/")
	if (r.Method == "POST" && path == "/api/lobby") || (r.Method == "GET" && path == "/api/newroom") {
		room := s.newRoom()
		if room == nil {
			writeJSON(w, http.StatusServiceUnavailable, map[string]any{"error": "Too many open lobbies"})
			return
		}
		if path == "/api/lobby" {
			writeJSON(w, 200, map[string]any{"id": room.id, "url": s.origin + "/play/" + room.id})
		} else {
			writeJSON(w, 200, map[string]any{"room": room.id, "url": s.origin + "/play/" + room.id})
		}
		return
	}
	var prefix, id string
	if strings.HasPrefix(path, "/api/lobby/") {
		prefix, id = "/api/lobby/", strings.TrimPrefix(path, "/api/lobby/")
	} else if strings.HasPrefix(path, "/api/room/") {
		prefix, id = "/api/room/", strings.TrimPrefix(path, "/api/room/")
	}
	_ = prefix
	if r.Method == "GET" && roomIDPattern.MatchString(id) {
		room := s.getRoom(id)
		if room == nil {
			writeJSON(w, 404, map[string]any{"error": "Lobby not found"})
			return
		}
		state := room.state()
		state["room"] = id
		writeJSON(w, 200, state)
		return
	}
	http.NotFound(w, r)
}

func (s *server) static(w http.ResponseWriter, r *http.Request) {
	path := r.URL.Path
	if path == "/" || path == "/play" || path == "/play/" || playPathPattern.MatchString(path) {
		path = "/index-privateness.html"
	}
	if strings.HasPrefix(path, "/play/") {
		path = strings.TrimPrefix(path, "/play")
	}
	if strings.HasPrefix(path, "/doom/public/") {
		path = strings.TrimPrefix(path, "/doom/public")
	}
	path = filepath.Clean("/" + path)
	file := filepath.Join(s.root, path)
	rel, _ := filepath.Rel(s.root, file)
	if strings.HasPrefix(rel, "..") {
		http.NotFound(w, r)
		return
	}
	info, err := os.Stat(file)
	if err != nil || info.IsDir() {
		http.NotFound(w, r)
		return
	}
	http.ServeFile(w, r, file)
}

func (s *server) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/ws/", s.wsHandler)
	mux.HandleFunc("/api/", s.api)
	mux.HandleFunc("/", s.static)
	return mux
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8787"
	}
	host := os.Getenv("HOST")
	if host == "" {
		host = "127.0.0.1"
	}
	origin := os.Getenv("PUBLIC_ORIGIN")
	if origin == "" {
		origin = "http://localhost:" + port
	}
	root := os.Getenv("PUBLIC_DIR")
	if root == "" {
		root = "./public"
	}
	if _, err := fs.Stat(os.DirFS(root), "index-privateness.html"); err != nil {
		log.Fatalf("public client not found in %s: %v", root, err)
	}
	s := newServer(root, origin)
	log.Printf("PrivateNess DOOM Go relay listening on %s:%s; public origin %s", host, port, origin)
	log.Fatal(http.ListenAndServe(host+":"+port, s.routes()))
}
