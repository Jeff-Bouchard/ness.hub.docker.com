package main

// Tests run the relay's real router on a real loopback socket and talk to it
// with real WebSocket clients. Nothing here stands in for the relay.

import (
	"encoding/binary"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/gorilla/websocket"
)

func startRelay(t *testing.T) (*server, *httptest.Server) {
	t.Helper()
	root := t.TempDir()
	if err := os.WriteFile(filepath.Join(root, "index-privateness.html"), []byte("<!doctype html>lobby"), 0o644); err != nil {
		t.Fatal(err)
	}
	s := newServer(root, "http://relay.test")
	ts := httptest.NewServer(s.routes())
	t.Cleanup(ts.Close)
	return s, ts
}

func newLobby(t *testing.T, ts *httptest.Server) string {
	t.Helper()
	res, err := http.Post(ts.URL+"/api/lobby", "application/json", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		t.Fatalf("POST /api/lobby: %d", res.StatusCode)
	}
	var body struct{ ID string }
	if err := json.NewDecoder(res.Body).Decode(&body); err != nil {
		t.Fatal(err)
	}
	if !roomIDPattern.MatchString(body.ID) {
		t.Fatalf("bad lobby id %q", body.ID)
	}
	return body.ID
}

func join(t *testing.T, ts *httptest.Server, id, name string) *websocket.Conn {
	t.Helper()
	u := "ws" + strings.TrimPrefix(ts.URL, "http") + "/api/ws/" + id + "?phase=game&name=" + name
	c, _, err := websocket.DefaultDialer.Dial(u, nil)
	if err != nil {
		t.Fatalf("join %s: %v", name, err)
	}
	t.Cleanup(func() { c.Close() })
	return c
}

func packet(to, from uint32, payload string) []byte {
	b := make([]byte, 8+len(payload))
	binary.LittleEndian.PutUint32(b[0:4], to)
	binary.LittleEndian.PutUint32(b[4:8], from)
	copy(b[8:], payload)
	return b
}

// nextBinary skips lobby_state text frames and returns the next binary frame.
func nextBinary(t *testing.T, c *websocket.Conn, wait time.Duration) ([]byte, error) {
	t.Helper()
	c.SetReadDeadline(time.Now().Add(wait))
	for {
		kind, data, err := c.ReadMessage()
		if err != nil {
			return nil, err
		}
		if kind == websocket.BinaryMessage {
			return data, nil
		}
	}
}

func TestRoutesUnicastAndBroadcast(t *testing.T) {
	_, ts := startRelay(t)
	id := newLobby(t, ts)
	host, a, b := join(t, ts, id, "host"), join(t, ts, id, "a"), join(t, ts, id, "b")

	// the host registers node id 1 with a broadcast; receiving it proves the
	// relay has registered the host before anyone unicasts to it
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(0xffffffff, 1, "hello-from-host")))
	for _, c := range []*websocket.Conn{a, b} {
		got, err := nextBinary(t, c, 2*time.Second)
		if err != nil || binary.LittleEndian.Uint32(got[0:4]) != 1 || string(got[4:]) != "hello-from-host" {
			t.Fatalf("broadcast: got %q err %v", got, err)
		}
	}
	must(t, a.WriteMessage(websocket.BinaryMessage, packet(1, 2, "reg-a")))
	must(t, b.WriteMessage(websocket.BinaryMessage, packet(1, 3, "reg-b")))
	for i := 0; i < 2; i++ { // host receives both registrations
		if _, err := nextBinary(t, host, 2*time.Second); err != nil {
			t.Fatalf("host did not get registration %d: %v", i, err)
		}
	}

	// unicast host -> node 3 reaches b only, with the destination stripped
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(3, 1, "only-b")))
	got, err := nextBinary(t, b, 2*time.Second)
	if err != nil || binary.LittleEndian.Uint32(got[0:4]) != 1 || string(got[4:]) != "only-b" {
		t.Fatalf("unicast to b: got %q err %v", got, err)
	}
	if got, err := nextBinary(t, a, 300*time.Millisecond); err == nil {
		t.Fatalf("a received a packet meant for b: %q", got)
	}
}

func TestGuestCannotSpoofHostReset(t *testing.T) {
	_, ts := startRelay(t)
	id := newLobby(t, ts)
	host, guest := join(t, ts, id, "host"), join(t, ts, id, "guest")
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(0xffffffff, 1, "reg-host")))
	if _, err := nextBinary(t, guest, 2*time.Second); err != nil {
		t.Fatal(err)
	}
	must(t, guest.WriteMessage(websocket.BinaryMessage, packet(1, 2, "reg-guest")))
	if _, err := nextBinary(t, host, 2*time.Second); err != nil {
		t.Fatal(err)
	}

	// the guest forges the host's restart signal
	must(t, guest.WriteMessage(websocket.BinaryMessage, packet(0, 1, "")))
	time.Sleep(200 * time.Millisecond)

	// host must still be connected and still reachable by the guest
	must(t, guest.WriteMessage(websocket.BinaryMessage, packet(1, 2, "still-here")))
	got, err := nextBinary(t, host, 2*time.Second)
	if err != nil || string(got[4:]) != "still-here" {
		t.Fatalf("host was kicked by a forged reset: got %q err %v", got, err)
	}
}

func TestHostResetStillWorks(t *testing.T) {
	_, ts := startRelay(t)
	id := newLobby(t, ts)
	host, guest := join(t, ts, id, "host"), join(t, ts, id, "guest")
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(0xffffffff, 1, "reg-host")))
	if _, err := nextBinary(t, guest, 2*time.Second); err != nil {
		t.Fatal(err)
	}
	// the guest plays (registers node 2): it is now part of this game, and a
	// leftover once the host restarts its server
	must(t, guest.WriteMessage(websocket.BinaryMessage, packet(1, 2, "in-game")))
	if _, err := nextBinary(t, host, 2*time.Second); err != nil {
		t.Fatal(err)
	}
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(0, 1, "")))
	guest.SetReadDeadline(time.Now().Add(2 * time.Second))
	for {
		if _, _, err := guest.ReadMessage(); err != nil {
			if strings.Contains(err.Error(), "timeout") {
				t.Fatal("guest was not disconnected by the real host's reset")
			}
			return // closed by the relay, as upstream intends
		}
	}
}

func TestLobbyCapAndExpiryTimer(t *testing.T) {
	s, ts := startRelay(t)
	for i := 0; i < maxRooms; i++ {
		newLobby(t, ts)
	}
	res, err := http.Post(ts.URL+"/api/lobby", "application/json", nil)
	if err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	if res.StatusCode != http.StatusServiceUnavailable {
		t.Fatalf("lobby %d: want 503, got %d", maxRooms+1, res.StatusCode)
	}
	s.mu.RLock()
	defer s.mu.RUnlock()
	for id, r := range s.rooms {
		if r.expiry == nil {
			t.Fatalf("lobby %s has no expiry timer", id)
		}
	}
}

func TestStaticServing(t *testing.T) {
	s, ts := startRelay(t)
	// the image links the IWAD in from the distribution package; do the same
	wad := filepath.Join(t.TempDir(), "freedoom2.wad")
	must(t, os.WriteFile(wad, []byte("IWAD"), 0o644))
	must(t, os.Symlink(wad, filepath.Join(s.root, "freedoom2.wad")))

	for path, want := range map[string]int{
		"/":                         200,
		"/play/abc234":              200,
		"/freedoom2.wad":            200,
		"/play/freedoom2.wad":       200,
		"/../../etc/passwd":         404,
		"/%2e%2e/%2e%2e/etc/passwd": 404,
	} {
		res, err := http.Get(ts.URL + path)
		if err != nil {
			t.Fatal(err)
		}
		res.Body.Close()
		if res.StatusCode != want {
			t.Errorf("GET %s: want %d, got %d", path, want, res.StatusCode)
		}
	}
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

// A guest whose game socket connects before the host's engine announces its
// server (to=0, from=1) must survive that announcement: it is a new player,
// not one left over from an earlier game. Real browsers hit this race.
func TestHostStartDoesNotKickFreshGuest(t *testing.T) {
	_, ts := startRelay(t)
	id := newLobby(t, ts)
	guest := join(t, ts, id, "guest") // connected, has sent nothing yet
	host := join(t, ts, id, "host")
	time.Sleep(100 * time.Millisecond)
	must(t, host.WriteMessage(websocket.BinaryMessage, packet(0, 1, ""))) // server start
	time.Sleep(200 * time.Millisecond)

	must(t, guest.WriteMessage(websocket.BinaryMessage, packet(1, 2, "join-me")))
	got, err := nextBinary(t, host, 2*time.Second)
	if err != nil || string(got[4:]) != "join-me" {
		t.Fatalf("fresh guest was kicked by the host's server start: got %q err %v", got, err)
	}
}
